import logging

import requests
from django.conf import settings

logger = logging.getLogger(__name__)

VERIFY_URL = 'https://challenges.cloudflare.com/turnstile/v0/siteverify'


def verify_turnstile(token, ip=None):
    """Validate a Cloudflare Turnstile token. Disabled when no secret is configured."""
    if not settings.TURNSTILE_SECRET_KEY:
        return True
    if not token:
        return False
    try:
        response = requests.post(
            VERIFY_URL,
            data={'secret': settings.TURNSTILE_SECRET_KEY, 'response': token, 'remoteip': ip or ''},
            timeout=5,
        )
        return bool(response.json().get('success'))
    except (requests.RequestException, ValueError):
        logger.warning('Turnstile verification failed', exc_info=True)
        return False
