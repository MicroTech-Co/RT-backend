from django.contrib import admin
from modeltranslation.admin import TranslationAdmin

from .models import Company


@admin.register(Company)
class CompanyAdmin(TranslationAdmin):
    list_display = ['name', 'slug', 'status', 'show_on_site', 'created_at']
    list_filter = ['status', 'show_on_site']
    search_fields = ['name_ar', 'name_en', 'slug']
