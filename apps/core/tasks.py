import logging

import requests
from celery import shared_task
from django.conf import settings
from django.core.mail import send_mail

logger = logging.getLogger(__name__)


@shared_task(autoretry_for=(Exception,), retry_backoff=30, max_retries=3)
def send_email_task(subject, body, recipients):
    recipients = [r for r in recipients if r]
    if recipients:
        send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, recipients, fail_silently=False)


@shared_task(autoretry_for=(requests.RequestException,), retry_backoff=10, max_retries=3)
def revalidate_frontend(tags, paths):
    """POST {tags, paths} to the Next.js revalidate route handler."""
    if not settings.FRONTEND_REVALIDATE_URL:
        return
    response = requests.post(
        settings.FRONTEND_REVALIDATE_URL,
        json={'tags': tags, 'paths': paths},
        headers={'x-revalidate-secret': settings.FRONTEND_REVALIDATE_SECRET},
        timeout=10,
    )
    response.raise_for_status()
