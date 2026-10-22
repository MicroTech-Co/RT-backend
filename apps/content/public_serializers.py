"""
Website (public) serializers. Text fields return the active language
(`?lang=ar|en` or Accept-Language) with Arabic as fallback.
"""

from django.utils.translation import get_language
from rest_framework import serializers

from apps.archive.models import Asset
from apps.archive.public import variant_urls
from apps.companies.models import Company
from apps.portfolio.models import Work

from .models import BlogCategory, BlogPost, Service, SiteSettings, TeamMember, Testimonial
from .serializers import ContactServicesSerializer


def _media(asset, context):
    """Public CDN copies — or short-lived signed URLs when previewing an unpublished work."""
    if asset is None or asset.deleted_at is not None or asset.status != Asset.Status.READY:
        return None
    return variant_urls(asset, public=not context.get('preview', False))


class PublicServiceBriefSerializer(serializers.ModelSerializer):
    class Meta:
        model = Service
        fields = ['title', 'slug']


class PublicServiceSerializer(serializers.ModelSerializer):
    features = serializers.SerializerMethodField()
    steps = serializers.SerializerMethodField()
    faqs = serializers.SerializerMethodField()

    class Meta:
        model = Service
        fields = [
            'title', 'slug', 'icon', 'description', 'features_title', 'features_description', 'features',
            'steps_title', 'steps_subtitle', 'steps', 'faqs', 'order',
        ]

    def get_features(self, obj):
        lang = (get_language() or 'ar')[:2]
        return [
            feature.get(f'text_{lang}') or feature.get('text_ar')
            for feature in (obj.features or [])
            if isinstance(feature, dict)
        ]

    def get_steps(self, obj):
        lang = (get_language() or 'ar')[:2]
        steps = [step for step in (obj.steps or []) if isinstance(step, dict)]
        return [
            {
                'number': step.get('number'),
                'title': step.get(f'title_{lang}') or step.get('title_ar'),
                'description': step.get(f'description_{lang}') or step.get('description_ar'),
            }
            for step in sorted(steps, key=lambda step: step.get('number') or 0)
        ]

    def get_faqs(self, obj):
        lang = (get_language() or 'ar')[:2]
        return [
            {
                'question': faq.get(f'question_{lang}') or faq.get('question_ar'),
                'answer': faq.get(f'answer_{lang}') or faq.get('answer_ar'),
            }
            for faq in (obj.faqs or [])
            if isinstance(faq, dict)
        ]


class PublicCompanyBriefSerializer(serializers.ModelSerializer):
    class Meta:
        model = Company
        fields = ['name', 'slug', 'logo']


class PublicClientSerializer(serializers.ModelSerializer):
    class Meta:
        model = Company
        fields = ['name', 'slug', 'logo', 'industry', 'website']


class PublicTestimonialSerializer(serializers.ModelSerializer):
    company = PublicCompanyBriefSerializer(read_only=True)

    class Meta:
        model = Testimonial
        fields = ['person_name', 'position', 'quote', 'rating', 'company']


class PublicTeamMemberSerializer(serializers.ModelSerializer):
    class Meta:
        model = TeamMember
        fields = ['name', 'position', 'photo', 'bio', 'linkedin_url']


class PublicWorkListSerializer(serializers.ModelSerializer):
    company = PublicCompanyBriefSerializer(read_only=True)
    services = PublicServiceBriefSerializer(many=True, read_only=True)
    cover = serializers.SerializerMethodField()

    class Meta:
        model = Work
        fields = [
            'title', 'slug', 'summary', 'company', 'services', 'cover', 'is_case_study',
            'duration_value', 'duration_unit', 'social_media_platforms', 'is_featured', 'published_at',
        ]

    def get_cover(self, obj):
        cover = _media(obj.cover, self.context)
        if cover:
            return cover
        for item in obj.media.all():  # fall back to the first gallery item
            urls = _media(item.asset, self.context)
            if urls:
                return urls
        return None


class PublicWorkDetailSerializer(PublicWorkListSerializer):
    media = serializers.SerializerMethodField()
    case_study = serializers.SerializerMethodField()

    class Meta(PublicWorkListSerializer.Meta):
        fields = PublicWorkListSerializer.Meta.fields + ['media', 'case_study']

    def get_media(self, obj):
        items = []
        for item in obj.media.all():
            urls = _media(item.asset, self.context)
            if urls:
                items.append({'kind': item.asset.kind, 'caption': item.caption, 'variants': urls})
        return items

    def get_case_study(self, obj):
        if not obj.is_case_study:
            return None
        return {'challenge': obj.challenge, 'solution': obj.solution, 'results': obj.results}


class PublicBlogCategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = BlogCategory
        fields = ['name', 'slug']


class PublicBlogPostListSerializer(serializers.ModelSerializer):
    category = PublicBlogCategorySerializer(read_only=True)
    author = serializers.CharField(source='author.full_name', read_only=True, default=None)

    class Meta:
        model = BlogPost
        fields = ['title', 'slug', 'excerpt', 'cover', 'category', 'author', 'published_at']


class PublicBlogPostDetailSerializer(PublicBlogPostListSerializer):
    class Meta(PublicBlogPostListSerializer.Meta):
        fields = PublicBlogPostListSerializer.Meta.fields + ['body', 'seo_title', 'seo_description', 'updated_at']


class PublicSiteSettingsSerializer(serializers.ModelSerializer):
    stats = serializers.SerializerMethodField()

    class Meta:
        model = SiteSettings
        fields = [
            'site_name', 'tagline', 'hero_title', 'hero_subtitle', 'hero_cta_label', 'hero_cta_url',
            'about_story', 'about_vision', 'about_mission', 'about_values', 'cta_title', 'cta_text', 'stats',
            'email', 'phone', 'whatsapp', 'address', 'map_embed_url',
            'facebook_url', 'instagram_url', 'linkedin_url', 'x_url', 'tiktok_url', 'youtube_url', 'behance_url',
            'footer_text', 'default_seo_title', 'default_seo_description', 'og_image',
            'ga4_id', 'plausible_domain', 'meta_pixel_id', 'updated_at',
        ]

    def get_stats(self, obj):
        lang = (get_language() or 'ar')[:2]
        return [
            {'value': stat.get('value'), 'label': stat.get(f'label_{lang}') or stat.get('label_ar')}
            for stat in (obj.stats or [])
            if isinstance(stat, dict)
        ]


class PublicContactSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=150)
    email = serializers.EmailField()
    phone = serializers.CharField(max_length=50, required=False, allow_blank=True)
    company_name = serializers.CharField(max_length=200, required=False, allow_blank=True)
    message = serializers.CharField(max_length=5000)
    services = ContactServicesSerializer(required=False, help_text='Checked services; omitted keys are false.')
    turnstile_token = serializers.CharField(required=False, allow_blank=True, write_only=True)
    website = serializers.CharField(required=False, allow_blank=True, write_only=True,
                                    help_text='Honeypot — must stay empty.')
