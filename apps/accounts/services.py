from django.conf import settings
from django.contrib.auth.tokens import default_token_generator
from django.core import signing
from django.utils import timezone
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from django.utils.translation import gettext as _
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken
from rest_framework_simplejwt.tokens import RefreshToken

from apps.audit.models import AuditLog
from apps.audit.services import log_action
from apps.core.tasks import send_email_task
from apps.core.utils import get_client_ip

OTP_TOKEN_SALT = 'rt.accounts.login-otp'


def issue_tokens(user, mfa):
    """JWT pair. The `mfa` claim says whether this session passed the TOTP step."""
    refresh = RefreshToken.for_user(user)
    refresh['mfa'] = bool(mfa)
    refresh['role'] = user.role
    return {'access': str(refresh.access_token), 'refresh': str(refresh)}


def blacklist_all_tokens(user):
    for token in OutstandingToken.objects.filter(user=user):
        BlacklistedToken.objects.get_or_create(token=token)


def make_otp_token(user):
    # Bound to the password hash, so it dies if the password changes meanwhile.
    return signing.dumps({'uid': user.pk, 'pw': user.password[-12:]}, salt=OTP_TOKEN_SALT)


def read_otp_token(token, user_model):
    """Return the user for a valid OTP-step token, or None."""
    try:
        data = signing.loads(token, salt=OTP_TOKEN_SALT, max_age=settings.LOGIN_OTP_TOKEN_MAX_AGE)
    except signing.BadSignature:
        return None
    user = user_model.objects.filter(pk=data.get('uid'), is_active=True).first()
    if user is None or user.password[-12:] != data.get('pw'):
        return None
    return user


def complete_login(request, user, mfa):
    from .serializers import UserSerializer

    user.last_login = timezone.now()
    user.last_login_ip = get_client_ip(request)
    user.save(update_fields=['last_login', 'last_login_ip'])
    log_action(request, AuditLog.Action.LOGIN, user, user=user, changes={'mfa': bool(mfa)})
    return {
        **issue_tokens(user, mfa),
        'otp_required': False,
        'mfa_setup_required': settings.TOTP_REQUIRED and not user.totp_enabled,
        'user': UserSerializer(user).data,
    }


def send_password_reset_email(user):
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    link = f'{settings.DASHBOARD_URL.rstrip("/")}/reset-password?uid={uid}&token={token}'
    body = _(
        'Hello %(name)s,\n\nUse the link below to set a new password for the RT Marketing dashboard:\n'
        '%(link)s\n\nIf you did not request this, you can ignore this email.'
    ) % {'name': user.full_name, 'link': link}
    send_email_task.delay(_('Reset your password'), body, [user.email])
