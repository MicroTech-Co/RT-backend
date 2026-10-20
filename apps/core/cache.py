"""
Redis cache for the public API.

Every key embeds a global version number; any content change bumps the version
(see `revalidate.notify_public_change`), so stale entries are never served.
"""

import hashlib
import logging
from functools import wraps

from django.conf import settings
from django.core.cache import cache
from django.utils.translation import get_language
from rest_framework.response import Response

logger = logging.getLogger(__name__)

VERSION_KEY = 'public:version'
CDN_CACHE_CONTROL = 'public, max-age=60, s-maxage=300, stale-while-revalidate=600'


def public_cache_version():
    try:
        version = cache.get(VERSION_KEY)
        if version is None:
            cache.add(VERSION_KEY, 1, None)
            version = cache.get(VERSION_KEY) or 1
        return version
    except Exception:  # Redis down: serve uncached
        logger.warning('Public cache unavailable', exc_info=True)
        return None


def bump_public_cache():
    try:
        cache.incr(VERSION_KEY)
    except ValueError:
        cache.set(VERSION_KEY, 2, None)
    except Exception:
        logger.warning('Could not bump the public cache version', exc_info=True)


def cached_public(view_method):
    """Cache a public GET view's response data per language + full path."""

    @wraps(view_method)
    def wrapper(self, request, *args, **kwargs):
        version = public_cache_version()
        if version is None or settings.PUBLIC_CACHE_TIMEOUT <= 0:
            response = view_method(self, request, *args, **kwargs)
        else:
            path_hash = hashlib.md5(request.get_full_path().encode()).hexdigest()
            key = f'public:{version}:{get_language()}:{path_hash}'
            try:
                data = cache.get(key)
            except Exception:
                data = None
            if data is not None:
                response = Response(data)
            else:
                response = view_method(self, request, *args, **kwargs)
                if response.status_code == 200:
                    try:
                        cache.set(key, response.data, settings.PUBLIC_CACHE_TIMEOUT)
                    except Exception:
                        logger.warning('Could not cache public response', exc_info=True)
        if response.status_code == 200:
            response['Cache-Control'] = CDN_CACHE_CONTROL
        return response

    return wrapper
