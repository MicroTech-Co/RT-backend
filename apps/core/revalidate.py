"""Instant publishing: clear the API cache and ask Next.js to revalidate."""

import logging

from django.conf import settings
from django.db import transaction

from .cache import bump_public_cache

logger = logging.getLogger(__name__)


def localized_paths(path):
    """'/work/x' -> ['/ar/work/x', '/en/work/x']"""
    return [f'/{code}{path}' for code, _ in settings.LANGUAGES]


def notify_public_change(*tags, paths=()):
    bump_public_cache()
    tags, paths = sorted(set(tags)), sorted(set(paths))

    def send():
        from .tasks import revalidate_frontend

        try:
            revalidate_frontend.delay(tags, paths)
        except Exception:
            logger.warning('Could not queue frontend revalidation', exc_info=True)

    if settings.FRONTEND_REVALIDATE_URL:
        transaction.on_commit(send)
