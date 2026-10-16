from django.contrib import admin
from modeltranslation.admin import TranslationAdmin

from .models import BlogCategory, BlogPost, ContactMessage, Service, SiteSettings, TeamMember, Testimonial


@admin.register(Service)
class ServiceAdmin(TranslationAdmin):
    list_display = ['title', 'slug', 'order', 'is_active']
    list_editable = ['order', 'is_active']


@admin.register(TeamMember)
class TeamMemberAdmin(TranslationAdmin):
    list_display = ['name', 'position', 'order', 'is_active']
    list_editable = ['order', 'is_active']


@admin.register(Testimonial)
class TestimonialAdmin(TranslationAdmin):
    list_display = ['person_name', 'company', 'rating', 'is_published', 'order']
    list_filter = ['is_published']


@admin.register(BlogCategory)
class BlogCategoryAdmin(TranslationAdmin):
    list_display = ['name', 'slug', 'order']


@admin.register(BlogPost)
class BlogPostAdmin(TranslationAdmin):
    list_display = ['title', 'category', 'author', 'is_published', 'published_at']
    list_filter = ['is_published', 'category']
    search_fields = ['title_ar', 'title_en', 'slug']


@admin.register(ContactMessage)
class ContactMessageAdmin(admin.ModelAdmin):
    list_display = ['name', 'email', 'company_name', 'is_read', 'created_at']
    list_filter = ['is_read']
    search_fields = ['name', 'email', 'company_name', 'message']


@admin.register(SiteSettings)
class SiteSettingsAdmin(TranslationAdmin):
    def has_add_permission(self, request):
        return not SiteSettings.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False
