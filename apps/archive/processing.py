"""
Post-upload pipeline (runs in Celery):
  download -> sha256 -> real type check (magic bytes) -> ClamAV -> duplicate check
  -> status=ready -> variants -> public sync.
Infected files are moved to `quarantine/` and admins are notified.
"""

import hashlib
import logging
import os
import tempfile

import magic
from django.conf import settings
from django.db import IntegrityError, transaction

from apps.accounts.models import User
from apps.audit.models import AuditLog
from apps.audit.services import log_action
from apps.core import clamav, storage
from apps.core.tasks import send_email_task

from .filetypes import content_problem
from .models import Asset
from .public import sync_public_media
from .services import recompute_latest
from .variants import generate_variants

logger = logging.getLogger(__name__)


def sha256_of(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as fh:
        while chunk := fh.read(8 * 1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def _reject(asset, message):
    try:
        storage.delete_object(asset.storage_key)
    except storage.STORAGE_ERRORS:
        logger.warning('Could not delete rejected object %s', asset.storage_key, exc_info=True)
    asset.status = Asset.Status.FAILED
    asset.error = message[:500]
    asset.save(update_fields=['status', 'error', 'sha256', 'mime', 'size', 'scan_result', 'updated_at'])


def _duplicate_of(asset):
    return (
        Asset.objects.alive()
        .filter(company_id=asset.company_id, sha256=asset.sha256, status=Asset.Status.READY)
        .exclude(pk=asset.pk)
        .first()
    )


def _quarantine(asset, signature):
    quarantine_key = f'quarantine/{asset.storage_key}'
    storage.copy_object(asset.storage_key, quarantine_key)
    storage.delete_object(asset.storage_key)
    asset.storage_key = quarantine_key
    asset.status = Asset.Status.INFECTED
    asset.scan_result = f'infected: {signature}'[:255]
    asset.error = 'The file was quarantined by the virus scanner.'
    asset.save()
    log_action(None, AuditLog.Action.INFECTED, asset, changes={'signature': signature})

    recipients = list(
        User.objects.filter(is_active=True, role=User.Role.ADMIN).values_list('email', flat=True)
    ) + list(User.objects.filter(is_active=True, is_superuser=True).values_list('email', flat=True))
    send_email_task.delay(
        f'[RT Marketing] Infected file quarantined: {asset.original_name}',
        f'File #{asset.pk} "{asset.original_name}" (company #{asset.company_id}) '
        f'was flagged by ClamAV ({signature}) and moved to quarantine.\n'
        f'Uploaded by: {asset.uploaded_by or "-"}',
        sorted(set(recipients)),
    )


def process_asset(asset_id):
    asset = Asset.objects.filter(pk=asset_id).select_related('uploaded_by').first()
    if asset is None or asset.status != Asset.Status.PROCESSING:
        return

    os.makedirs(settings.FILE_PROCESSING_TMP, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='rt-asset-', dir=settings.FILE_PROCESSING_TMP) as workdir:
        src = os.path.join(workdir, f'source.{asset.extension or "bin"}')
        storage.download_file(asset.storage_key, src)

        asset.size = os.path.getsize(src)
        asset.sha256 = sha256_of(src)
        detected = magic.from_file(src, mime=True) or ''
        asset.mime = detected or asset.mime

        problem = content_problem(asset.kind, asset.extension, detected)
        if problem:
            _reject(asset, problem)
            return

        if not settings.CLAMAV_ENABLED:
            asset.scan_result = 'skipped: scanning disabled'
        elif asset.size > settings.CLAMAV_MAX_SCAN_SIZE:
            asset.scan_result = 'skipped: file too large to scan'
        else:
            try:
                clean, signature = clamav.scan_file(src)  # ScanUnavailable -> task retry
            except clamav.ScanTooLarge:
                clean, signature = True, None
                asset.scan_result = 'skipped: file too large to scan'
            else:
                asset.scan_result = 'clean' if clean else ''
            if not clean:
                _quarantine(asset, signature)
                return

        duplicate = _duplicate_of(asset)
        if duplicate is not None:
            _reject(asset, f'Duplicate: the same file already exists in this company (#{duplicate.pk} "{duplicate.original_name}").')
            return

        asset.status = Asset.Status.READY
        asset.error = ''
        try:
            with transaction.atomic():
                asset.save()
        except IntegrityError:
            _reject(asset, 'Duplicate: the same file already exists in this company.')
            return
        recompute_latest(asset.version_group)

        try:
            generate_variants(asset, src, workdir)
        except Exception:  # previews are best effort — the file itself is ready
            logger.exception('Variant generation failed for asset %s', asset.pk)

    sync_public_media([asset.pk])
