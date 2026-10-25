import logging
import os
import uuid

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.core import storage
from apps.core.exceptions import Conflict

from .models import Asset

logger = logging.getLogger(__name__)


def build_storage_key(company_id, filename):
    ext = os.path.splitext(filename)[1].lower()[:12]
    return f'archive/{company_id}/{timezone.now():%Y/%m}/{uuid.uuid4().hex}{ext}'


def variant_key(asset, kind, ext):
    return f'variants/{asset.company_id}/{asset.pk}/{kind}.{ext}'


def recompute_latest(version_group):
    """The highest ready, non-deleted version of a file is the latest one."""
    latest = (
        Asset.objects.alive()
        .filter(version_group=version_group, status=Asset.Status.READY)
        .order_by('-version')
        .first()
    )
    if latest is None:
        return
    Asset.objects.filter(version_group=version_group).exclude(pk=latest.pk).update(is_latest=False)
    if not latest.is_latest:
        Asset.objects.filter(pk=latest.pk).update(is_latest=True)


def queue_public_sync(asset_ids):
    """Publish / unpublish the gallery copies of these assets after the transaction commits."""
    asset_ids = [pk for pk in set(asset_ids) if pk]
    if not asset_ids:
        return

    def send():
        from .tasks import sync_public_media_task

        try:
            sync_public_media_task.delay(asset_ids)
        except Exception:
            logger.warning('Could not queue public media sync', exc_info=True)

    transaction.on_commit(send)


def trash_asset(asset, user):
    asset.deleted_at = timezone.now()
    asset.deleted_by = user
    asset.save(update_fields=['deleted_at', 'deleted_by', 'updated_at'])
    recompute_latest(asset.version_group)
    queue_public_sync([asset.pk])


def restore_asset(asset):
    asset.deleted_at = None
    asset.deleted_by = None
    try:
        with transaction.atomic():
            asset.save(update_fields=['deleted_at', 'deleted_by', 'updated_at'])
    except IntegrityError:
        raise Conflict(_('An identical file already exists in this company.'))
    recompute_latest(asset.version_group)
    queue_public_sync([asset.pk])


def stored_objects(asset):
    """[(key, bucket)] of everything the asset keeps in storage: original, variants, public copies."""
    keys = [(asset.storage_key, None)]
    for variant in asset.variants.all():
        keys.append((variant.storage_key, None))
        if variant.public_key:
            keys.append((variant.public_key, settings.S3_PUBLIC_BUCKET))
    return keys


def queue_storage_cleanup(objects, uploads=()):
    """Delete these storage objects / abort these uploads after the transaction commits."""
    if not (objects or uploads):
        return

    def send():
        from .tasks import delete_stored_files_task

        try:
            delete_stored_files_task.delay(list(objects), list(uploads))
        except Exception:
            logger.warning('Could not queue storage cleanup', exc_info=True)

    transaction.on_commit(send)


def purge_asset(asset):
    """Permanent delete: original, variants and public copies, then the database row."""
    keys = stored_objects(asset)
    if asset.upload_id:
        try:
            storage.abort_multipart_upload(asset.storage_key, asset.upload_id)
        except storage.STORAGE_ERRORS:
            logger.warning('Could not abort multipart upload for asset %s', asset.pk, exc_info=True)
    for key, bucket in keys:
        try:
            storage.delete_object(key, bucket=bucket)
        except storage.STORAGE_ERRORS:
            logger.warning('Could not delete %s', key, exc_info=True)
    group = asset.version_group
    asset.delete()
    recompute_latest(group)
