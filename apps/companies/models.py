from django.conf import settings
from django.core.validators import FileExtensionValidator
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.core.models import TimeStampedModel
from apps.core.utils import UploadTo, unique_slug
from apps.core.validators import LOGO_EXTENSIONS, MaxFileSizeValidator


class Company(TimeStampedModel):
    """The hub of the system: archive folders/files, portfolio works and access all hang off it."""

    class Status(models.TextChoices):
        ACTIVE = 'active', _('Active')
        ARCHIVED = 'archived', _('Archived')

    name = models.CharField(max_length=200)  # translated: name_ar / name_en
    slug = models.SlugField(max_length=220, unique=True, allow_unicode=True, blank=True)
    logo = models.FileField(
        upload_to=UploadTo('companies/logos'),
        blank=True,
        validators=[FileExtensionValidator(LOGO_EXTENSIONS), MaxFileSizeValidator(5)],
    )
    industry = models.CharField(max_length=150, blank=True)  # translated
    website = models.URLField(blank=True)
    contact_person = models.CharField(max_length=150, blank=True)
    phone = models.CharField(max_length=50, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE, db_index=True)
    show_on_site = models.BooleanField(default=False, db_index=True, help_text=_('Show the logo on the clients page.'))
    order = models.PositiveIntegerField(default=0)
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+',
    )

    class Meta:
        ordering = ['order', '-created_at']
        verbose_name_plural = 'companies'

    def __str__(self):
        return self.name or self.slug

    def save(self, *args, **kwargs):
        if not self.slug:
            source = getattr(self, 'name_en', '') or getattr(self, 'name_ar', '') or self.name
            self.slug = unique_slug(Company, source, self.pk)
        super().save(*args, **kwargs)


class CompanyAccess(models.Model):
    """Per-company access level for employees (admins and content managers have full access)."""

    class Level(models.TextChoices):
        VIEW = 'view', _('View')
        UPLOAD = 'upload', _('Upload')
        MANAGE = 'manage', _('Manage')

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='company_accesses')
    company = models.ForeignKey(Company, on_delete=models.CASCADE, related_name='accesses')
    level = models.CharField(max_length=10, choices=Level.choices, default=Level.VIEW)
    granted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['company_id', 'user_id']
        constraints = [models.UniqueConstraint(fields=['user', 'company'], name='uniq_company_access')]
        verbose_name_plural = 'company accesses'

    def __str__(self):
        return f'{self.user} → {self.company} ({self.level})'
