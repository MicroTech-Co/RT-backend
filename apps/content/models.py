from django.conf import settings
from django.core.validators import FileExtensionValidator, MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.core.models import TimeStampedModel
from apps.core.utils import UploadTo, unique_slug
from apps.core.validators import IMAGE_EXTENSIONS, LOGO_EXTENSIONS, MaxFileSizeValidator

# Every text visible to visitors is translated (field_ar / field_en) — see translation.py.


def _slug_source(instance, field):
    return getattr(instance, f'{field}_en', '') or getattr(instance, f'{field}_ar', '') or getattr(instance, field, '')


class Service(TimeStampedModel):
    title = models.CharField(max_length=200)
    slug = models.SlugField(max_length=220, unique=True, allow_unicode=True, blank=True)
    icon = models.FileField(
        upload_to=UploadTo('services/icons'), blank=True,
        validators=[FileExtensionValidator(LOGO_EXTENSIONS), MaxFileSizeValidator(2)],
    )
    description = models.TextField(blank=True)
    features_title = models.CharField(max_length=255, blank=True)
    features_description = models.TextField(blank=True)
    # [{"text_ar": "...", "text_en": "..."}] — any number, in display order
    features = models.JSONField(default=list, blank=True)
    steps_title = models.CharField(max_length=255, blank=True)
    steps_subtitle = models.TextField(blank=True)
    # [{"number": 1, "title_ar": "...", "title_en": "...", "description_ar": "...", "description_en": "..."}]
    steps = models.JSONField(default=list, blank=True)
    # [{"question_ar": "...", "question_en": "...", "answer_ar": "...", "answer_en": "..."}]
    faqs = models.JSONField(default=list, blank=True)
    order = models.PositiveIntegerField(default=0, db_index=True)
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+',
    )

    class Meta:
        ordering = ['order', 'id']

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = unique_slug(Service, _slug_source(self, 'title'), self.pk)
        super().save(*args, **kwargs)


class TeamMember(TimeStampedModel):
    name = models.CharField(max_length=150)
    position = models.CharField(max_length=150, blank=True)
    photo = models.ImageField(
        upload_to=UploadTo('team'), blank=True,
        validators=[FileExtensionValidator(IMAGE_EXTENSIONS), MaxFileSizeValidator(5)],
    )
    bio = models.TextField(blank=True)
    linkedin_url = models.URLField(blank=True)
    order = models.PositiveIntegerField(default=0, db_index=True)
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+',
    )

    class Meta:
        ordering = ['order', 'id']

    def __str__(self):
        return self.name


class Testimonial(TimeStampedModel):
    company = models.ForeignKey(
        'companies.Company', on_delete=models.SET_NULL, null=True, blank=True, related_name='testimonials',
    )
    person_name = models.CharField(max_length=150)
    position = models.CharField(max_length=150, blank=True)
    quote = models.TextField()
    rating = models.PositiveSmallIntegerField(default=5, validators=[MinValueValidator(1), MaxValueValidator(5)])
    is_published = models.BooleanField(default=False, db_index=True)
    order = models.PositiveIntegerField(default=0, db_index=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+',
    )

    class Meta:
        ordering = ['order', '-created_at']

    def __str__(self):
        return self.person_name


class BlogCategory(models.Model):
    name = models.CharField(max_length=100)
    slug = models.SlugField(max_length=120, unique=True, allow_unicode=True, blank=True)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['order', 'id']
        verbose_name_plural = 'blog categories'

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = unique_slug(BlogCategory, _slug_source(self, 'name'), self.pk, max_length=120)
        super().save(*args, **kwargs)


class BlogPost(TimeStampedModel):
    title = models.CharField(max_length=255)
    slug = models.SlugField(max_length=270, unique=True, allow_unicode=True, blank=True)
    excerpt = models.TextField(blank=True)
    cover = models.ImageField(
        upload_to=UploadTo('blog/covers'), blank=True,
        validators=[FileExtensionValidator(IMAGE_EXTENSIONS), MaxFileSizeValidator(10)],
    )
    body = models.TextField(blank=True)  # sanitized HTML from the rich text editor (TipTap)
    category = models.ForeignKey(BlogCategory, on_delete=models.SET_NULL, null=True, blank=True, related_name='posts')
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='blog_posts',
    )
    seo_title = models.CharField(max_length=255, blank=True)
    seo_description = models.CharField(max_length=500, blank=True)
    is_published = models.BooleanField(default=False, db_index=True)
    published_at = models.DateTimeField(null=True, blank=True, db_index=True)

    class Meta:
        ordering = ['-published_at', '-created_at']

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = unique_slug(BlogPost, _slug_source(self, 'title'), self.pk, max_length=270)
        if self.is_published and self.published_at is None:
            self.published_at = timezone.now()
        super().save(*args, **kwargs)


# The "Which service interests you?" checkboxes of the contact form (fixed, not the Service model).
CONTACT_SERVICES = {
    'account_management': _('Account management'),
    'content_creation': _('Content creation'),
    'paid_ads': _('Paid ads'),
    'visual_identity': _('Visual identity'),
    'not_sure': _('Not sure'),
}


def default_contact_services():
    return dict.fromkeys(CONTACT_SERVICES, False)


class ContactMessage(models.Model):
    name = models.CharField(max_length=150)
    email = models.EmailField()
    phone = models.CharField(max_length=50, blank=True)
    company_name = models.CharField(max_length=200, blank=True)
    message = models.TextField()
    services = models.JSONField(default=default_contact_services, blank=True)  # {key: bool} per CONTACT_SERVICES
    language = models.CharField(max_length=5, blank=True)
    is_read = models.BooleanField(default=False, db_index=True)
    ip = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=512, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.name} <{self.email}>'


class SiteSettings(models.Model):
    """Single row (pk=1): home page texts, numbers, contact info and social links."""

    site_name = models.CharField(max_length=150, default='RT Marketing')
    tagline = models.CharField(max_length=255, blank=True, default='Reach Target Marketing')
    hero_title = models.CharField(max_length=255, blank=True)
    hero_subtitle = models.TextField(blank=True)
    hero_cta_label = models.CharField(max_length=100, blank=True)
    hero_cta_url = models.CharField(max_length=255, blank=True)
    about_story = models.TextField(blank=True)
    about_vision = models.TextField(blank=True)
    about_mission = models.TextField(blank=True)
    about_values = models.TextField(blank=True)
    cta_title = models.CharField(max_length=255, blank=True)
    cta_text = models.TextField(blank=True)
    # [{"value": "120+", "label_ar": "...", "label_en": "..."}]
    stats = models.JSONField(default=list, blank=True)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=50, blank=True)
    whatsapp = models.CharField(max_length=50, blank=True)
    address = models.CharField(max_length=255, blank=True)
    map_embed_url = models.URLField(max_length=1000, blank=True)
    facebook_url = models.URLField(blank=True)
    instagram_url = models.URLField(blank=True)
    linkedin_url = models.URLField(blank=True)
    x_url = models.URLField(blank=True)
    tiktok_url = models.URLField(blank=True)
    youtube_url = models.URLField(blank=True)
    behance_url = models.URLField(blank=True)
    footer_text = models.TextField(blank=True)
    default_seo_title = models.CharField(max_length=255, blank=True)
    default_seo_description = models.CharField(max_length=500, blank=True)
    og_image = models.ImageField(
        upload_to=UploadTo('site'), blank=True,
        validators=[FileExtensionValidator(IMAGE_EXTENSIONS), MaxFileSizeValidator(5)],
    )
    ga4_id = models.CharField(max_length=30, blank=True)
    plausible_domain = models.CharField(max_length=255, blank=True)
    meta_pixel_id = models.CharField(max_length=50, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = 'site settings'

    def __str__(self):
        return 'Site settings'

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        return 0, {}

    @classmethod
    def load(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj
