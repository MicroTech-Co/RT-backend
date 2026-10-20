from django.conf import settings
from django.core.serializers.json import DjangoJSONEncoder
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class AuditLog(models.Model):
    """Who did what and when: every upload, download, delete and permission change."""

    class Action(models.TextChoices):
        LOGIN = 'login', _('Login')
        LOGIN_FAILED = 'login_failed', _('Failed login')
        LOGOUT = 'logout', _('Logout')
        PASSWORD_CHANGE = 'password_change', _('Password change')
        PASSWORD_RESET = 'password_reset', _('Password reset')
        TOTP_ENABLED = 'totp_enabled', _('2FA enabled')
        TOTP_RESET = 'totp_reset', _('2FA reset')
        CREATE = 'create', _('Create')
        UPDATE = 'update', _('Update')
        DELETE = 'delete', _('Delete')
        RESTORE = 'restore', _('Restore')
        PURGE = 'purge', _('Permanent delete')
        UPLOAD = 'upload', _('Upload')
        DOWNLOAD = 'download', _('Download')
        MOVE = 'move', _('Move')
        INFECTED = 'infected', _('Infected file')
        PUBLISH = 'publish', _('Publish')
        UNPUBLISH = 'unpublish', _('Unpublish')
        PERMISSION_CHANGE = 'permission_change', _('Permission change')

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='audit_logs',
    )
    action = models.CharField(max_length=32, choices=Action.choices, db_index=True)
    object_type = models.CharField(max_length=64, blank=True, db_index=True)
    object_id = models.CharField(max_length=64, blank=True, db_index=True)
    object_repr = models.CharField(max_length=255, blank=True)
    company = models.ForeignKey(
        'companies.Company', on_delete=models.SET_NULL, null=True, blank=True, related_name='audit_logs',
    )
    changes = models.JSONField(default=dict, blank=True, encoder=DjangoJSONEncoder)
    ip = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=512, blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ['-created_at', '-id']
        indexes = [models.Index(fields=['company', '-created_at'], name='audit_company_created_idx')]

    def __str__(self):
        return f'{self.user or "system"} · {self.action} · {self.object_type}#{self.object_id}'
