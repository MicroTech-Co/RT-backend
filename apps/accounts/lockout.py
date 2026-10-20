from django.conf import settings
from django.http import JsonResponse
from django.utils.translation import gettext as _


def lockout_response(request, *args, **kwargs):
    """django-axes lockout response (JSON instead of the default HTML page)."""
    minutes = int(settings.AXES_COOLOFF_TIME.total_seconds() // 60)
    return JsonResponse(
        {
            'detail': _('Too many failed login attempts. The account is locked for %(minutes)s minutes.')
            % {'minutes': minutes},
            'code': 'account_locked',
        },
        status=429,
    )
