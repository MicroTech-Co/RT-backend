"""
Thin wrapper around the S3 API (MinIO locally, any S3 service later).

Two boto3 clients:
  * `client()` talks to MinIO from inside Docker (S3_ENDPOINT_URL).
  * `signing_client()` only *signs* URLs for the browser (S3_PUBLIC_ENDPOINT_URL);
    signing is local computation and never opens a connection.
"""

import hashlib
import logging
from functools import lru_cache
from urllib.parse import quote

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from django.conf import settings
from django.core.cache import cache
from django.utils.translation import gettext_lazy as _
from rest_framework.exceptions import APIException

logger = logging.getLogger(__name__)

STORAGE_ERRORS = (BotoCoreError, ClientError)
PUBLIC_CACHE_CONTROL = 'public, max-age=31536000, immutable'


class StorageUnavailable(APIException):
    status_code = 503
    default_detail = _('File storage is temporarily unavailable. Please try again.')
    default_code = 'storage_unavailable'


def _make_client(endpoint_url):
    return boto3.client(
        's3',
        endpoint_url=endpoint_url,
        aws_access_key_id=settings.S3_ACCESS_KEY,
        aws_secret_access_key=settings.S3_SECRET_KEY,
        region_name=settings.S3_REGION,
        config=Config(
            signature_version='s3v4',
            s3={'addressing_style': 'path'},
            retries={'max_attempts': 3, 'mode': 'standard'},
        ),
    )


@lru_cache(maxsize=1)
def client():
    return _make_client(settings.S3_ENDPOINT_URL)


@lru_cache(maxsize=1)
def signing_client():
    return _make_client(settings.S3_PUBLIC_ENDPOINT_URL)


def _bucket(bucket):
    return bucket or settings.S3_PRIVATE_BUCKET


# --- multipart upload (browser -> MinIO) -----------------------------------

def create_multipart_upload(key, content_type):
    response = client().create_multipart_upload(
        Bucket=settings.S3_PRIVATE_BUCKET,
        Key=key,
        ContentType=content_type or 'application/octet-stream',
    )
    return response['UploadId']


def presign_upload_part(key, upload_id, part_number, expires):
    return signing_client().generate_presigned_url(
        'upload_part',
        Params={
            'Bucket': settings.S3_PRIVATE_BUCKET,
            'Key': key,
            'UploadId': upload_id,
            'PartNumber': part_number,
        },
        ExpiresIn=expires,
    )


def list_parts(key, upload_id):
    parts, marker = [], 0
    while True:
        response = client().list_parts(
            Bucket=settings.S3_PRIVATE_BUCKET, Key=key, UploadId=upload_id,
            PartNumberMarker=marker, MaxParts=1000,
        )
        parts += [
            {'part_number': p['PartNumber'], 'etag': p['ETag'], 'size': p['Size']}
            for p in response.get('Parts', [])
        ]
        if not response.get('IsTruncated'):
            return parts
        marker = response['NextPartNumberMarker']


def complete_multipart_upload(key, upload_id, parts):
    client().complete_multipart_upload(
        Bucket=settings.S3_PRIVATE_BUCKET,
        Key=key,
        UploadId=upload_id,
        MultipartUpload={'Parts': [{'PartNumber': p['part_number'], 'ETag': p['etag']} for p in parts]},
    )


def abort_multipart_upload(key, upload_id):
    try:
        client().abort_multipart_upload(Bucket=settings.S3_PRIVATE_BUCKET, Key=key, UploadId=upload_id)
    except ClientError as exc:
        if exc.response.get('Error', {}).get('Code') != 'NoSuchUpload':
            raise


# --- objects ---------------------------------------------------------------

def head_object(key, bucket=None):
    return client().head_object(Bucket=_bucket(bucket), Key=key)


def content_disposition(filename, inline=False):
    kind = 'inline' if inline else 'attachment'
    fallback = filename.encode('ascii', 'ignore').decode().replace('"', '').replace('\\', '').strip() or 'download'
    return f"{kind}; filename=\"{fallback}\"; filename*=UTF-8''{quote(filename)}"


def presign_download(key, expires, filename=None, inline=False, content_type=None, bucket=None, cache_control=None):
    params = {'Bucket': _bucket(bucket), 'Key': key}
    if filename:
        params['ResponseContentDisposition'] = content_disposition(filename, inline=inline)
    if content_type:
        params['ResponseContentType'] = content_type
    if cache_control:
        params['ResponseCacheControl'] = cache_control
    return signing_client().generate_presigned_url('get_object', Params=params, ExpiresIn=expires)


def presign_preview(key, expires):
    """
    Signed URL for an inline preview (thumbnail, poster...). Every new signature is a new URL,
    so the same URL is reused from Redis for two thirds of its lifetime and tells the browser
    to cache the file: reopening a list no longer downloads every thumbnail again.
    """
    cache_key = f'presign:{expires}:{hashlib.md5(key.encode()).hexdigest()}'
    try:
        url = cache.get(cache_key)
    except Exception:  # Redis down: sign a fresh URL
        url = None
    if url is None:
        url = presign_download(key, expires, cache_control=f'private, max-age={expires}')
        try:
            cache.set(cache_key, url, expires * 2 // 3)
        except Exception:
            logger.warning('Could not cache signed URL', exc_info=True)
    return url


def download_file(key, path, bucket=None):
    client().download_file(_bucket(bucket), key, path)


def upload_file(path, key, content_type, bucket=None, cache_control=None):
    extra = {'ContentType': content_type or 'application/octet-stream'}
    if cache_control:
        extra['CacheControl'] = cache_control
    client().upload_file(path, _bucket(bucket), key, ExtraArgs=extra)


def copy_object(src_key, dest_key, *, src_bucket=None, dest_bucket=None, content_type=None, cache_control=None):
    """Server-side copy (multipart for big files)."""
    extra = {}
    if content_type or cache_control:
        extra['MetadataDirective'] = 'REPLACE'
        extra['ContentType'] = content_type or 'application/octet-stream'
        if cache_control:
            extra['CacheControl'] = cache_control
    client().copy(
        {'Bucket': _bucket(src_bucket), 'Key': src_key},
        _bucket(dest_bucket),
        dest_key,
        ExtraArgs=extra or None,
    )


def delete_object(key, bucket=None):
    if key:
        client().delete_object(Bucket=_bucket(bucket), Key=key)


def public_url(key):
    return f'{settings.PUBLIC_MEDIA_BASE_URL}/{key}'
