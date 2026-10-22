from modeltranslation.translator import TranslationOptions, register

from .models import BlogCategory, BlogPost, Service, SiteSettings, TeamMember, Testimonial


@register(Service)
class ServiceTranslationOptions(TranslationOptions):
    fields = ('title', 'description', 'features_title', 'features_description', 'steps_title', 'steps_subtitle')


@register(TeamMember)
class TeamMemberTranslationOptions(TranslationOptions):
    fields = ('name', 'position', 'bio')


@register(Testimonial)
class TestimonialTranslationOptions(TranslationOptions):
    fields = ('person_name', 'position', 'quote')


@register(BlogCategory)
class BlogCategoryTranslationOptions(TranslationOptions):
    fields = ('name',)


@register(BlogPost)
class BlogPostTranslationOptions(TranslationOptions):
    fields = ('title', 'excerpt', 'body', 'seo_title', 'seo_description')


@register(SiteSettings)
class SiteSettingsTranslationOptions(TranslationOptions):
    fields = (
        'site_name', 'tagline', 'hero_title', 'hero_subtitle', 'hero_cta_label',
        'about_story', 'about_vision', 'about_mission', 'about_values',
        'cta_title', 'cta_text', 'address', 'footer_text',
        'default_seo_title', 'default_seo_description',
    )
