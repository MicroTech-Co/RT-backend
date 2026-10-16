from base64 import b32encode

import qrcode
from axes.utils import reset as axes_reset
from django.conf import settings
from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils.encoding import force_str
from django.utils.http import urlsafe_base64_decode
from django.utils.translation import gettext_lazy as _
from django_otp.plugins.otp_totp.models import TOTPDevice
from drf_spectacular.utils import extend_schema
from qrcode.image.svg import SvgPathImage
from rest_framework import generics, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from apps.audit.models import AuditLog
from apps.audit.services import log_action
from apps.core.permissions import IsAdminRole, IsStaffMember

from .models import User
from .serializers import (
    LoginOTPSerializer,
    LoginSerializer,
    LogoutSerializer,
    OTPCodeSerializer,
    PasswordChangeSerializer,
    PasswordResetConfirmSerializer,
    PasswordResetRequestSerializer,
    UserAdminSerializer,
    UserSerializer,
)
from .services import (
    blacklist_all_tokens,
    complete_login,
    issue_tokens,
    make_otp_token,
    read_otp_token,
    send_password_reset_email,
)


# --- login ----------------------------------------------------------------

class LoginView(APIView):
    """
    Step 1: email + password.
    - 2FA enabled  -> {"otp_required": true, "otp_token": "..."} then call /auth/login/otp/.
    - 2FA not set  -> JWT pair with mfa=false; when TOTP_REQUIRED the user must set up
      2FA (/auth/totp/setup/ + /auth/totp/confirm/) before using the dashboard.
    Locked for 30 minutes after 5 failed attempts (django-axes).
    """

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'login'

    @extend_schema(request=LoginSerializer)
    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data['email'].strip().lower()
        user = authenticate(request._request, username=email, password=serializer.validated_data['password'])

        if user is None:
            if getattr(request._request, 'axes_locked_out', False):
                return Response(
                    {'detail': _('Too many failed login attempts. Try again later.'), 'code': 'account_locked'},
                    status=status.HTTP_429_TOO_MANY_REQUESTS,
                )
            log_action(request, AuditLog.Action.LOGIN_FAILED, object_type='user', object_repr=email)
            return Response(
                {'detail': _('Invalid email or password.'), 'code': 'invalid_credentials'},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        if user.totp_enabled:
            return Response({'otp_required': True, 'otp_token': make_otp_token(user)})
        return Response(complete_login(request, user, mfa=False))


class LoginOTPView(APIView):
    """Step 2: the 6-digit code from the authenticator app -> JWT pair with mfa=true."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'otp'

    @extend_schema(request=LoginOTPSerializer)
    def post(self, request):
        serializer = LoginOTPSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = read_otp_token(serializer.validated_data['otp_token'], User)
        if user is None:
            return Response(
                {'detail': _('The login session expired. Please sign in again.'), 'code': 'otp_token_invalid'},
                status=status.HTTP_401_UNAUTHORIZED,
            )
        device = TOTPDevice.objects.filter(user=user, confirmed=True).first()
        if device is None or not device.verify_token(serializer.validated_data['code']):
            log_action(request, AuditLog.Action.LOGIN_FAILED, user, user=user, changes={'step': 'otp'})
            return Response(
                {'detail': _('Invalid verification code.'), 'code': 'invalid_otp'},
                status=status.HTTP_401_UNAUTHORIZED,
            )
        return Response(complete_login(request, user, mfa=True))


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(request=LogoutSerializer)
    def post(self, request):
        serializer = LogoutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            RefreshToken(serializer.validated_data['refresh']).blacklist()
        except TokenError:
            return Response({'detail': _('Invalid refresh token.')}, status=status.HTTP_400_BAD_REQUEST)
        log_action(request, AuditLog.Action.LOGOUT, request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)


# --- two-factor (TOTP) ------------------------------------------------------

class TOTPSetupView(APIView):
    """Start 2FA enrollment: returns the otpauth:// URL, the secret and a QR code (SVG)."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        user = request.user
        if TOTPDevice.objects.filter(user=user, confirmed=True).exists():
            return Response(
                {'detail': _('Two-factor authentication is already enabled. Ask an admin to reset it.')},
                status=status.HTTP_400_BAD_REQUEST,
            )
        TOTPDevice.objects.filter(user=user, confirmed=False).delete()
        device = TOTPDevice.objects.create(user=user, name='default', confirmed=False)
        qr_svg = qrcode.make(device.config_url, image_factory=SvgPathImage).to_string(encoding='unicode')
        return Response({
            'otpauth_url': device.config_url,
            'secret': b32encode(device.bin_key).decode().rstrip('='),
            'qr_svg': qr_svg,
        })


class TOTPConfirmView(APIView):
    """Finish enrollment with the first code. Returns a new JWT pair with mfa=true."""

    permission_classes = [IsAuthenticated]

    @extend_schema(request=OTPCodeSerializer)
    def post(self, request):
        serializer = OTPCodeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = request.user
        device = TOTPDevice.objects.filter(user=user, confirmed=False).order_by('-id').first()
        if device is None:
            return Response({'detail': _('Start the setup first.')}, status=status.HTTP_400_BAD_REQUEST)
        if not device.verify_token(serializer.validated_data['code']):
            return Response(
                {'detail': _('Invalid verification code.'), 'code': 'invalid_otp'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        device.confirmed = True
        device.save(update_fields=['confirmed'])
        user.totp_enabled = True
        user.save(update_fields=['totp_enabled'])
        log_action(request, AuditLog.Action.TOTP_ENABLED, user)
        return Response({**issue_tokens(user, mfa=True), 'user': UserSerializer(user).data})


# --- current user -----------------------------------------------------------

class MeView(generics.RetrieveUpdateAPIView):
    """The logged-in user, role and effective permissions. Only `full_name` is editable."""

    serializer_class = UserSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ['get', 'patch', 'head', 'options']

    def get_object(self):
        return self.request.user


class PasswordChangeView(APIView):
    permission_classes = [IsStaffMember]

    @extend_schema(request=PasswordChangeSerializer)
    def post(self, request):
        serializer = PasswordChangeSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        user = request.user
        user.set_password(serializer.validated_data['new_password'])
        user.save(update_fields=['password'])
        blacklist_all_tokens(user)
        log_action(request, AuditLog.Action.PASSWORD_CHANGE, user)
        mfa = bool(request.auth.get('mfa', False)) if request.auth is not None else False
        return Response(issue_tokens(user, mfa=mfa))


class PasswordResetRequestView(APIView):
    """Always answers 200 so it can't be used to discover which emails exist."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'password_reset'

    @extend_schema(request=PasswordResetRequestSerializer)
    def post(self, request):
        serializer = PasswordResetRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = User.objects.filter(email__iexact=serializer.validated_data['email'], is_active=True).first()
        if user is not None:
            send_password_reset_email(user)
        return Response({'detail': _('If the email exists, a reset link has been sent.')})


class PasswordResetConfirmView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'password_reset'

    @extend_schema(request=PasswordResetConfirmSerializer)
    def post(self, request):
        serializer = PasswordResetConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            user = User.objects.get(pk=force_str(urlsafe_base64_decode(data['uid'])), is_active=True)
        except (User.DoesNotExist, ValueError, TypeError, OverflowError):
            user = None
        if user is None or not default_token_generator.check_token(user, data['token']):
            return Response({'detail': _('The reset link is invalid or has expired.')}, status=status.HTTP_400_BAD_REQUEST)
        try:
            validate_password(data['new_password'], user=user)
        except DjangoValidationError as exc:
            return Response({'new_password': list(exc.messages)}, status=status.HTTP_400_BAD_REQUEST)
        user.set_password(data['new_password'])
        user.save(update_fields=['password'])
        blacklist_all_tokens(user)
        axes_reset(username=user.email)
        log_action(request, AuditLog.Action.PASSWORD_RESET, user, user=user)
        return Response({'detail': _('Your password has been reset. You can sign in now.')})


# --- user management (admins) -------------------------------------------------

class UserViewSet(viewsets.ModelViewSet):
    """
    Manage employees, their role and the "view company files" yes/no switch.
    DELETE deactivates the account (history and audit log are kept).
    """

    queryset = User.objects.prefetch_related('company_accesses__company')
    serializer_class = UserAdminSerializer
    permission_classes = [IsAdminRole]
    filterset_fields = ['role', 'is_active', 'can_view_files', 'totp_enabled']
    search_fields = ['email', 'full_name']
    ordering_fields = ['full_name', 'email', 'date_joined', 'last_login']
    lookup_value_regex = r'\d+'

    PERMISSION_FIELDS = ('role', 'can_view_files', 'is_active')

    def perform_create(self, serializer):
        user = serializer.save()
        log_action(
            self.request, AuditLog.Action.CREATE, user,
            changes={'role': user.role, 'can_view_files': user.can_view_files},
        )

    def perform_update(self, serializer):
        before = {field: getattr(serializer.instance, field) for field in self.PERMISSION_FIELDS}
        user = serializer.save()
        changed = {
            field: {'from': before[field], 'to': getattr(user, field)}
            for field in self.PERMISSION_FIELDS if before[field] != getattr(user, field)
        }
        if 'password' in serializer.validated_data or changed.get('is_active', {}).get('to') is False:
            blacklist_all_tokens(user)
        if changed:
            log_action(self.request, AuditLog.Action.PERMISSION_CHANGE, user, changes=changed)
        else:
            log_action(
                self.request, AuditLog.Action.UPDATE, user,
                changes={'fields': sorted(k for k in serializer.validated_data if k != 'password')},
            )

    def destroy(self, request, *args, **kwargs):
        user = self.get_object()
        if user.pk == request.user.pk:
            return Response({'detail': _('You cannot deactivate your own account.')}, status=status.HTTP_400_BAD_REQUEST)
        user.is_active = False
        user.save(update_fields=['is_active'])
        blacklist_all_tokens(user)
        log_action(request, AuditLog.Action.PERMISSION_CHANGE, user, changes={'is_active': {'from': True, 'to': False}})
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=['post'], url_path='reset-totp')
    def reset_totp(self, request, pk=None):
        """Remove the user's authenticator (lost phone). They enroll again at next login."""
        user = self.get_object()
        TOTPDevice.objects.filter(user=user).delete()
        user.totp_enabled = False
        user.save(update_fields=['totp_enabled'])
        blacklist_all_tokens(user)
        log_action(request, AuditLog.Action.TOTP_RESET, user)
        return Response(UserAdminSerializer(user, context=self.get_serializer_context()).data)

    @action(detail=True, methods=['post'])
    def unlock(self, request, pk=None):
        """Clear the brute-force lockout for this user."""
        user = self.get_object()
        axes_reset(username=user.email)
        log_action(request, AuditLog.Action.UPDATE, user, changes={'unlock': True})
        return Response({'detail': _('The account has been unlocked.')})
