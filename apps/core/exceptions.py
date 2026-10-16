from django.db.models import ProtectedError, RestrictedError
from django.utils.translation import gettext_lazy as _
from rest_framework.exceptions import APIException
from rest_framework.views import exception_handler as drf_exception_handler


class Conflict(APIException):
    status_code = 409
    default_detail = _('The request conflicts with the current state of the resource.')
    default_code = 'conflict'


def exception_handler(exc, context):
    if isinstance(exc, (ProtectedError, RestrictedError)):
        exc = Conflict(_('This item is used by other records and cannot be deleted.'))
    return drf_exception_handler(exc, context)
