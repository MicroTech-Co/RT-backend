import logging

from django.core.files.storage import default_storage
from django.db import transaction

from apps.archive.models import Asset
from apps.archive.services import queue_storage_cleanup, stored_objects
from apps.content.models import Testimonial
from apps.portfolio.models import Work

logger = logging.getLogger(__name__)


def purge_company(company):
    """
    Permanent delete of a company with its works, testimonials, folders and every archive
    file (trashed ones too). Rows go now; storage objects are removed by Celery after commit.
    Audit log entries stay, unlinked from the company.
    """
    objects, uploads = [], []
    for asset in Asset.objects.filter(company=company).prefetch_related('variants').iterator(chunk_size=200):
        objects += stored_objects(asset)
        if asset.upload_id:
            uploads.append((asset.storage_key, asset.upload_id))
    logo = company.logo.name

    with transaction.atomic():
        _, works = Work.objects.filter(company=company).delete()
        _, testimonials = Testimonial.objects.filter(company=company).delete()
        _, assets = Asset.objects.filter(company=company).delete()
        company.delete()  # folders cascade
        queue_storage_cleanup(objects, uploads)
        if logo:
            transaction.on_commit(lambda: _delete_logo(logo))

    return {
        'works': works.get('portfolio.Work', 0),
        'testimonials': testimonials.get('content.Testimonial', 0),
        'assets': assets.get('archive.Asset', 0),
    }


def _delete_logo(name):
    try:
        default_storage.delete(name)
    except Exception:
        logger.warning('Could not delete company logo %s', name, exc_info=True)
