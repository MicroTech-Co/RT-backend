from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.contrib.auth.models import PermissionsMixin
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class UserManager(BaseUserManager):
    use_in_migrations = True

    def _create_user(self, email, password, **extra_fields):
        if not email:
            raise ValueError('The email must be set')
        user = self.model(email=self.normalize_email(email).lower(), **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', False)
        extra_fields.setdefault('is_superuser', False)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.update(is_staff=True, is_superuser=True)
        extra_fields.setdefault('role', self.model.Role.ADMIN)
        extra_fields.setdefault('can_manage_files', True)
        return self._create_user(email, password, **extra_fields)

    def get_by_natural_key(self, username):
        return self.get(**{f'{self.model.USERNAME_FIELD}__iexact': username})


class User(AbstractBaseUser, PermissionsMixin):
    """Dashboard employee — logs in with email. There are no client accounts in phase 1."""

    class Role(models.TextChoices):
        ADMIN = 'admin', _('Admin')
        CONTENT_MANAGER = 'content_manager', _('Content manager')
        EMPLOYEE = 'employee', _('Employee')

    email = models.EmailField(_('email'), unique=True)
    full_name = models.CharField(_('full name'), max_length=150)
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.EMPLOYEE, db_index=True)
    can_manage_files = models.BooleanField(
        _('can manage company files'),
        default=False,
        help_text=_(
            'Yes/No switch for every company: view, upload and move files to the trash. Admins always can.'
        ),
    )
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False, help_text=_('Can log into the Django admin site.'))
    totp_enabled = models.BooleanField(default=False)
    last_login_ip = models.GenericIPAddressField(null=True, blank=True)
    date_joined = models.DateTimeField(default=timezone.now)

    objects = UserManager()

    EMAIL_FIELD = 'email'
    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['full_name']

    class Meta:
        ordering = ['full_name', 'id']

    def __str__(self):
        return self.full_name or self.email

    def save(self, *args, **kwargs):
        self.email = (self.email or '').strip().lower()
        super().save(*args, **kwargs)

    def get_full_name(self):
        return self.full_name

    def get_short_name(self):
        return self.full_name.split(' ')[0] if self.full_name else self.email

    # --- role helpers ---------------------------------------------------

    @property
    def is_admin(self):
        return self.is_superuser or self.role == self.Role.ADMIN

    @property
    def is_content_manager(self):
        return self.role == self.Role.CONTENT_MANAGER

    @property
    def can_manage_content(self):
        """Admins and content managers: companies, website content, publishing."""
        return self.is_admin or self.is_content_manager

    @property
    def has_files_access(self):
        """The "manage company files" permission (yes / no, all companies)."""
        return self.is_admin or self.can_manage_files
