from django.conf import settings
from django.contrib.postgres.fields import ArrayField
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.core.models import TimeStampedModel
from apps.core.utils import unique_slug


class Work(TimeStampedModel):
    """A portfolio item / case study. Its media are picked from the company's archive (no copies)."""

    class DurationUnit(models.TextChoices):
        DAY = 'day', _('Day')
        MONTH = 'month', _('Month')
        YEAR = 'year', _('Year')

    class Platform(models.TextChoices):
        FACEBOOK = 'facebook', 'Facebook'
        INSTAGRAM = 'instagram', 'Instagram'
        X = 'x', 'X (Twitter)'
        TIKTOK = 'tiktok', 'TikTok'
        SNAPCHAT = 'snapchat', 'Snapchat'
        YOUTUBE = 'youtube', 'YouTube'
        LINKEDIN = 'linkedin', 'LinkedIn'
        THREADS = 'threads', 'Threads'
        PINTEREST = 'pinterest', 'Pinterest'
        WHATSAPP = 'whatsapp', 'WhatsApp'
        TELEGRAM = 'telegram', 'Telegram'

    company = models.ForeignKey('companies.Company', on_delete=models.PROTECT, related_name='works')
    services = models.ManyToManyField('content.Service', blank=True, related_name='works')
    title = models.CharField(max_length=255)  # translated
    slug = models.SlugField(max_length=270, unique=True, allow_unicode=True, blank=True)
    summary = models.TextField(blank=True)  # translated
    cover = models.ForeignKey(
        'archive.Asset', on_delete=models.SET_NULL, null=True, blank=True, related_name='+',
    )
    is_case_study = models.BooleanField(default=False, db_index=True)
    challenge = models.TextField(blank=True)  # translated
    solution = models.TextField(blank=True)  # translated
    results = models.TextField(blank=True)  # translated
    duration_value = models.PositiveIntegerField(null=True, blank=True)
    duration_unit = models.CharField(max_length=10, choices=DurationUnit.choices, blank=True)
    social_media_platforms = ArrayField(
        models.CharField(max_length=20, choices=Platform.choices), default=list, blank=True,
    )
    is_published = models.BooleanField(default=False, db_index=True)
    is_featured = models.BooleanField(default=False, db_index=True)
    order = models.PositiveIntegerField(default=0, db_index=True)
    published_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+',
    )

    class Meta:
        ordering = ['order', '-published_at', '-id']

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        if not self.slug:
            source = getattr(self, 'title_en', '') or getattr(self, 'title_ar', '') or self.title
            self.slug = unique_slug(Work, source, self.pk, max_length=270)
        if self.is_published and self.published_at is None:
            self.published_at = timezone.now()
        super().save(*args, **kwargs)

    def asset_ids(self):
        ids = set(self.media.values_list('asset_id', flat=True))
        if self.cover_id:
            ids.add(self.cover_id)
        return ids


class WorkMedia(models.Model):
    """Links a work to archive files, in display order."""

    work = models.ForeignKey(Work, on_delete=models.CASCADE, related_name='media')
    asset = models.ForeignKey('archive.Asset', on_delete=models.CASCADE, related_name='work_media')
    order = models.PositiveIntegerField(default=0)
    caption = models.CharField(max_length=255, blank=True)  # translated

    class Meta:
        ordering = ['order', 'id']
        constraints = [models.UniqueConstraint(fields=['work', 'asset'], name='uniq_work_asset')]

    def __str__(self):
        return f'{self.work_id}:{self.asset_id}'
