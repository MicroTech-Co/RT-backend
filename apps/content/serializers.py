import nh3
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from apps.core.validators import IMAGE_EXTENSIONS, validate_safe_svg

from .models import BlogCategory, BlogPost, ContactMessage, Service, SiteSettings, TeamMember, Testimonial


def required_ar(*fields):
    return {f'{field}_ar': {'required': True, 'allow_blank': False} for field in fields}


class JSONItemSerializer(serializers.Serializer):
    """
    An item of a JSON list field. Validated on its own so a partial (PATCH) parent
    doesn't make the item's required keys optional.
    """

    def run_validation(self, data=serializers.empty):
        if self.parent is not None:
            return self.__class__().run_validation(data)  # standalone copy: its own root, never partial
        return super().run_validation(data)


class ServiceFeatureSerializer(JSONItemSerializer):
    text_ar = serializers.CharField(max_length=255)
    text_en = serializers.CharField(max_length=255, required=False, allow_blank=True)


class ServiceStepSerializer(JSONItemSerializer):
    number = serializers.IntegerField(min_value=1)
    title_ar = serializers.CharField(max_length=255)
    title_en = serializers.CharField(max_length=255, required=False, allow_blank=True)
    description_ar = serializers.CharField(max_length=2000, required=False, allow_blank=True)
    description_en = serializers.CharField(max_length=2000, required=False, allow_blank=True)


class ServiceFaqSerializer(JSONItemSerializer):
    question_ar = serializers.CharField(max_length=500)
    question_en = serializers.CharField(max_length=500, required=False, allow_blank=True)
    answer_ar = serializers.CharField(max_length=5000)
    answer_en = serializers.CharField(max_length=5000, required=False, allow_blank=True)


class ServiceSerializer(serializers.ModelSerializer):
    features = serializers.ListField(child=ServiceFeatureSerializer(), required=False, max_length=50)
    steps = serializers.ListField(child=ServiceStepSerializer(), required=False, max_length=30)
    faqs = serializers.ListField(child=ServiceFaqSerializer(), required=False, max_length=50)
    created_by_name = serializers.CharField(source='created_by.full_name', read_only=True, default=None)

    class Meta:
        model = Service
        fields = [
            'id', 'title_ar', 'title_en', 'slug', 'icon', 'description_ar', 'description_en',
            'features_title_ar', 'features_title_en', 'features_description_ar', 'features_description_en',
            'features', 'steps_title_ar', 'steps_title_en', 'steps_subtitle_ar', 'steps_subtitle_en', 'steps',
            'faqs', 'order', 'is_active', 'created_by', 'created_by_name', 'created_at', 'updated_at',
        ]
        read_only_fields = ['created_by', 'created_at', 'updated_at']
        extra_kwargs = {**required_ar('title'), 'slug': {'required': False}}

    def validate_icon(self, value):
        validate_safe_svg(value)
        return value


class TeamMemberSerializer(serializers.ModelSerializer):
    created_by_name = serializers.CharField(source='created_by.full_name', read_only=True, default=None)

    class Meta:
        model = TeamMember
        fields = [
            'id', 'name_ar', 'name_en', 'position_ar', 'position_en', 'photo', 'bio_ar', 'bio_en',
            'linkedin_url', 'order', 'is_active', 'created_by', 'created_by_name', 'created_at', 'updated_at',
        ]
        read_only_fields = ['created_by', 'created_at', 'updated_at']
        extra_kwargs = required_ar('name')


class TestimonialSerializer(serializers.ModelSerializer):
    company_name = serializers.CharField(source='company.name', read_only=True, default=None)
    created_by_name = serializers.CharField(source='created_by.full_name', read_only=True, default=None)

    class Meta:
        model = Testimonial
        fields = [
            'id', 'company', 'company_name', 'person_name_ar', 'person_name_en', 'position_ar', 'position_en',
            'quote_ar', 'quote_en', 'rating', 'is_published', 'order', 'created_by', 'created_by_name',
            'created_at', 'updated_at',
        ]
        read_only_fields = ['created_by', 'created_at', 'updated_at']
        extra_kwargs = required_ar('person_name', 'quote')


class BlogCategorySerializer(serializers.ModelSerializer):
    posts_count = serializers.IntegerField(read_only=True, default=None)

    class Meta:
        model = BlogCategory
        fields = ['id', 'name_ar', 'name_en', 'slug', 'order', 'posts_count']
        extra_kwargs = {**required_ar('name'), 'slug': {'required': False}}


class BlogPostSerializer(serializers.ModelSerializer):
    """Publishing goes through /publish/ and /unpublish/ (admins & content managers)."""

    category_name = serializers.CharField(source='category.name', read_only=True, default=None)
    author_name = serializers.CharField(source='author.full_name', read_only=True, default=None)

    class Meta:
        model = BlogPost
        fields = [
            'id', 'title_ar', 'title_en', 'slug', 'excerpt_ar', 'excerpt_en', 'cover', 'body_ar', 'body_en',
            'category', 'category_name', 'author', 'author_name', 'seo_title_ar', 'seo_title_en',
            'seo_description_ar', 'seo_description_en', 'is_published', 'published_at', 'created_at', 'updated_at',
        ]
        read_only_fields = ['author', 'is_published', 'published_at', 'created_at', 'updated_at']
        extra_kwargs = {**required_ar('title'), 'slug': {'required': False}}

    # Rich text from the editor is sanitized server-side (no scripts / event handlers).
    def validate_body_ar(self, value):
        return nh3.clean(value) if value else value

    def validate_body_en(self, value):
        return nh3.clean(value) if value else value


class ContactServicesSerializer(serializers.Serializer):
    """One checkbox per key of `CONTACT_SERVICES`; unchecked (or omitted) ones are false."""

    account_management = serializers.BooleanField(default=False)
    content_creation = serializers.BooleanField(default=False)
    paid_ads = serializers.BooleanField(default=False)
    visual_identity = serializers.BooleanField(default=False)
    not_sure = serializers.BooleanField(default=False)


class ContactMessageSerializer(serializers.ModelSerializer):
    services = ContactServicesSerializer(read_only=True)

    class Meta:
        model = ContactMessage
        fields = [
            'id', 'name', 'email', 'phone', 'company_name', 'message', 'services', 'language',
            'is_read', 'ip', 'created_at',
        ]
        read_only_fields = [f for f in fields if f != 'is_read']


class StatSerializer(JSONItemSerializer):
    value = serializers.CharField(max_length=30)
    label_ar = serializers.CharField(max_length=100)
    label_en = serializers.CharField(max_length=100, required=False, allow_blank=True)


class SiteSettingsSerializer(serializers.ModelSerializer):
    stats = serializers.ListField(child=StatSerializer(), required=False, max_length=12)

    class Meta:
        model = SiteSettings
        exclude = [
            # the base (language-switched) fields — the dashboard edits *_ar / *_en
            'site_name', 'tagline', 'hero_title', 'hero_subtitle', 'hero_cta_label', 'about_story',
            'about_vision', 'about_mission', 'about_values', 'cta_title', 'cta_text', 'address',
            'footer_text', 'default_seo_title', 'default_seo_description',
        ]
        read_only_fields = ['id', 'updated_at']


class ContentImageSerializer(serializers.Serializer):
    """Inline images for the blog editor."""

    image = serializers.ImageField()

    def validate_image(self, image):
        ext = image.name.rsplit('.', 1)[-1].lower() if '.' in image.name else ''
        if ext not in IMAGE_EXTENSIONS:
            raise serializers.ValidationError(_('Unsupported image type.'))
        if image.size > 10 * 1024 * 1024:
            raise serializers.ValidationError(_('The image is too large (max 10 MB).'))
        return image
