from django.contrib.auth.password_validation import validate_password
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from apps.companies.models import CompanyAccess

from .models import User


def permissions_for(user):
    """What the dashboard should show — the API enforces the same rules on every request."""
    return {
        'manage_users': user.is_admin,
        'manage_companies': user.can_manage_content,
        'manage_content': user.can_manage_content,
        'publish': user.can_manage_content,
        'view_files': user.has_files_access,
        'purge_files': user.is_admin,
        'view_audit_log': user.is_admin,
    }


class CompanyAccessBriefSerializer(serializers.ModelSerializer):
    company_name = serializers.CharField(source='company.name', read_only=True)

    class Meta:
        model = CompanyAccess
        fields = ['id', 'company', 'company_name', 'level']


class UserSerializer(serializers.ModelSerializer):
    """The logged-in user (GET/PATCH /auth/me/)."""

    permissions = serializers.SerializerMethodField()
    company_accesses = CompanyAccessBriefSerializer(many=True, read_only=True)

    class Meta:
        model = User
        fields = [
            'id', 'email', 'full_name', 'role', 'can_view_files', 'is_active', 'totp_enabled',
            'last_login', 'last_login_ip', 'date_joined', 'permissions', 'company_accesses',
        ]
        read_only_fields = [f for f in fields if f != 'full_name']

    def get_permissions(self, obj):
        return permissions_for(obj)


class UserAdminSerializer(serializers.ModelSerializer):
    """User management (admins only)."""

    password = serializers.CharField(write_only=True, required=False, style={'input_type': 'password'})
    permissions = serializers.SerializerMethodField()
    company_accesses = CompanyAccessBriefSerializer(many=True, read_only=True)

    class Meta:
        model = User
        fields = [
            'id', 'email', 'full_name', 'role', 'can_view_files', 'is_active', 'password',
            'totp_enabled', 'last_login', 'last_login_ip', 'date_joined', 'permissions', 'company_accesses',
        ]
        read_only_fields = ['totp_enabled', 'last_login', 'last_login_ip', 'date_joined']

    def get_permissions(self, obj):
        return permissions_for(obj)

    def validate_email(self, value):
        value = value.strip().lower()
        queryset = User.objects.filter(email__iexact=value)
        if self.instance:
            queryset = queryset.exclude(pk=self.instance.pk)
        if queryset.exists():
            raise serializers.ValidationError(_('A user with this email already exists.'))
        return value

    def validate(self, attrs):
        request = self.context['request']
        if self.instance is None and not attrs.get('password'):
            raise serializers.ValidationError({'password': _('A password is required for new users.')})
        if attrs.get('password'):
            validate_password(attrs['password'], user=self.instance or User(email=attrs.get('email', '')))
        if self.instance is not None and self.instance.pk == request.user.pk:
            if attrs.get('is_active') is False:
                raise serializers.ValidationError({'is_active': _('You cannot deactivate your own account.')})
            if 'role' in attrs and attrs['role'] != User.Role.ADMIN and not request.user.is_superuser:
                raise serializers.ValidationError({'role': _('You cannot remove your own admin role.')})
        return attrs

    def create(self, validated_data):
        password = validated_data.pop('password')
        return User.objects.create_user(password=password, **validated_data)

    def update(self, instance, validated_data):
        password = validated_data.pop('password', None)
        for field, value in validated_data.items():
            setattr(instance, field, value)
        if password:
            instance.set_password(password)
        instance.save()
        return instance


# --- auth payloads ----------------------------------------------------------

class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(style={'input_type': 'password'}, trim_whitespace=False)


class LoginOTPSerializer(serializers.Serializer):
    otp_token = serializers.CharField()
    code = serializers.RegexField(r'^\d{6,8}$')


class OTPCodeSerializer(serializers.Serializer):
    code = serializers.RegexField(r'^\d{6,8}$')


class LogoutSerializer(serializers.Serializer):
    refresh = serializers.CharField()


class PasswordChangeSerializer(serializers.Serializer):
    old_password = serializers.CharField(trim_whitespace=False)
    new_password = serializers.CharField(trim_whitespace=False)

    def validate_old_password(self, value):
        if not self.context['request'].user.check_password(value):
            raise serializers.ValidationError(_('The current password is incorrect.'))
        return value

    def validate_new_password(self, value):
        validate_password(value, user=self.context['request'].user)
        return value


class PasswordResetRequestSerializer(serializers.Serializer):
    email = serializers.EmailField()


class PasswordResetConfirmSerializer(serializers.Serializer):
    uid = serializers.CharField()
    token = serializers.CharField()
    new_password = serializers.CharField(trim_whitespace=False)
