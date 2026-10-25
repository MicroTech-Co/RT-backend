import logging
from datetime import timedelta

from botocore.exceptions import BotoCoreError, ClientError
from celery import Task, shared_task
from django.conf import settings
from django.utils import timezone

from apps.audit.models import AuditLog
from apps.audit.services import log_action
from apps.core import storage
from apps.core.clamav import ScanUnavailable

from .models import Asset
from .processing import process_asset
from .public import sync_public_media
from .services import purge_asset

logger = logging.getLogger(__name__)


class AssetTask(Task):
    def on_failure(self, exc, task_id, args, kwargs, einfo):
        asset_id = args[0] if args else kwargs.get('asset_id')
        Asset.objects.filter(pk=asset_id, status=Asset.Status.PROCESSING).update(
            status=Asset.Status.FAILED, error=f'Processing failed: {exc}'[:500],
        )


@shared_task(
    base=AssetTask,
    autoretry_for=(ScanUnavailable, BotoCoreError, ClientError),
    retry_backoff=60,
    retry_backoff_max=1800,
    max_retries=8,
)
def process_asset_task(asset_id):
    process_asset(asset_id)


@shared_task(autoretry_for=(BotoCoreError, ClientError), retry_backoff=30, max_retries=5)
def sync_public_media_task(asset_ids):
    sync_public_media(asset_ids)


@shared_task
def purge_expired_trash():
    """Trash keeps files for 30 days, then they are deleted permanently."""
    cutoff = timezone.now() - timedelta(days=settings.ARCHIVE_TRASH_RETENTION_DAYS)
    for asset in Asset.objects.trashed().filter(deleted_at__lt=cutoff).iterator(chunk_size=200):
        snapshot = {'object_type': 'asset', 'object_id': asset.pk, 'object_repr': asset.original_name,
                    'company_id': asset.company_id}
        purge_asset(asset)
        log_action(None, AuditLog.Action.PURGE, changes={'reason': 'trash retention'}, **snapshot)


@shared_task
def delete_stored_files_task(objects, uploads=()):
    """Remove storage left behind by rows that are already deleted (e.g. a purged company)."""
    for key, upload_id in uploads:
        try:
            storage.abort_multipart_upload(key, upload_id)
        except storage.STORAGE_ERRORS:
            logger.warning('Could not abort multipart upload %s', key, exc_info=True)
    for key, bucket in objects:
        try:
            storage.delete_object(key, bucket=bucket)
        except storage.STORAGE_ERRORS:
            logger.warning('Could not delete %s', key, exc_info=True)


@shared_task
def cleanup_stale_uploads():
    """Abort uploads that were never completed and drop old rejected rows."""
    stale_before = timezone.now() - timedelta(hours=settings.ARCHIVE_STALE_UPLOAD_HOURS)
    for asset in Asset.objects.filter(status=Asset.Status.UPLOADING, created_at__lt=stale_before).iterator():
        if asset.upload_id:
            try:
                storage.abort_multipart_upload(asset.storage_key, asset.upload_id)
            except storage.STORAGE_ERRORS:
                logger.warning('Could not abort upload %s', asset.pk, exc_info=True)
        asset.delete()
    Asset.objects.filter(status=Asset.Status.FAILED, updated_at__lt=timezone.now() - timedelta(days=7)).delete()
