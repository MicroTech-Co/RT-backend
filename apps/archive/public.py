"""
Public gallery copies.

Originals never leave the private bucket. While an asset is used by a *published*
portfolio work, its resized variants are copied to the public bucket (served by
Cloudflare CDN); when it stops being used they are removed again.
"""

import logging
import os
import uuid

from django.conf import settings

from apps.core import storage
from apps.core.revalidate import notify_public_change

from .models import Asset, AssetVariant

logger = logging.getLogger(__name__)

PUBLIC_VARIANT_KINDS = {
    AssetVariant.Kind.THUMB,
    AssetVariant.Kind.WEBP,
    AssetVariant.Kind.AVIF,
    AssetVariant.Kind.MP4_PREVIEW,
    AssetVariant.Kind.POSTER,
}


def is_used_publicly(asset):
    from apps.portfolio.models import Work, WorkMedia

    return (
        WorkMedia.objects.filter(asset=asset, work__is_published=True).exists()
        or Work.objects.filter(cover=asset, is_published=True).exists()
    )


def sync_public_media(asset_ids):
    changed = False
    for asset in Asset.objects.filter(pk__in=asset_ids).prefetch_related('variants'):
        should_publish = (
            asset.deleted_at is None and asset.status == Asset.Status.READY and is_used_publicly(asset)
        )
        for variant in asset.variants.all():
            if variant.kind not in PUBLIC_VARIANT_KINDS:
                continue
            try:
                if should_publish and not variant.public_key:
                    ext = os.path.splitext(variant.storage_key)[1]
                    key = f'media/{uuid.uuid4().hex}/{variant.kind}{ext}'
                    storage.copy_object(
                        variant.storage_key, key,
                        dest_bucket=settings.S3_PUBLIC_BUCKET,
                        content_type=variant.mime,
                        cache_control=storage.PUBLIC_CACHE_CONTROL,
                    )
                    variant.public_key = key
                    variant.save(update_fields=['public_key'])
                    changed = True
                elif not should_publish and variant.public_key:
                    storage.delete_object(variant.public_key, bucket=settings.S3_PUBLIC_BUCKET)
                    variant.public_key = ''
                    variant.save(update_fields=['public_key'])
                    changed = True
            except storage.STORAGE_ERRORS:
                logger.exception('Public media sync failed for variant %s', variant.pk)
                raise
    if changed:
        notify_public_change('works', 'home', 'services')


def variant_urls(asset, *, public=True):
    """{kind: {url, width, height, mime}} for an asset (public copies or 15-min signed URLs)."""
    if asset is None:
        return None
    urls = {}
    for variant in asset.variants.all():
        if public:
            if not variant.public_key:
                continue
            url = storage.public_url(variant.public_key)
        else:
            url = storage.presign_download(variant.storage_key, settings.ARCHIVE_DOWNLOAD_URL_EXPIRY)
        urls[variant.kind] = {'url': url, 'width': variant.width, 'height': variant.height, 'mime': variant.mime}
    return urls or None
