import os
import uuid

from django.conf import settings
from django.utils import timezone
from django.utils.deconstruct import deconstructible
from django.utils.text import slugify

TRUE_VALUES = {'1', 'true', 'yes', 'on'}


def parse_bool(value):
    return str(value).strip().lower() in TRUE_VALUES


def get_client_ip(request):
    """Client IP, honouring Cloudflare / Nginx headers only behind a trusted proxy."""
    if request is None:
        return None
    meta = getattr(request, '_request', request).META
    if settings.TRUST_PROXY_HEADERS:
        for header in ('HTTP_CF_CONNECTING_IP', 'HTTP_X_REAL_IP'):
            if meta.get(header):
                return meta[header].strip()
        forwarded = meta.get('HTTP_X_FORWARDED_FOR')
        if forwarded:
            return forwarded.split(',')[0].strip()
    return meta.get('REMOTE_ADDR') or None


def get_user_agent(request):
    if request is None:
        return ''
    return getattr(request, '_request', request).META.get('HTTP_USER_AGENT', '')[:512]


def unique_slug(model, value, instance_pk=None, field='slug', max_length=200):
    """Slugify `value` (Arabic allowed) and append -2, -3... until unique for `model`."""
    base = slugify(value or '', allow_unicode=True)[: max_length - 10].strip('-') or uuid.uuid4().hex[:8]
    queryset = model._default_manager.all()
    if instance_pk:
        queryset = queryset.exclude(pk=instance_pk)
    slug, counter = base, 2
    while queryset.filter(**{field: slug}).exists():
        slug = f'{base}-{counter}'
        counter += 1
    return slug


@deconstructible
class UploadTo:
    """upload_to callable that stores files under a random, non-guessable name."""

    def __init__(self, prefix):
        self.prefix = prefix

    def __call__(self, instance, filename):
        ext = os.path.splitext(filename)[1].lower()[:10]
        return f'{self.prefix}/{timezone.now():%Y/%m}/{uuid.uuid4().hex}{ext}'

    def __eq__(self, other):
        return isinstance(other, UploadTo) and other.prefix == self.prefix
