from django.contrib import admin
from modeltranslation.admin import TranslationAdmin

from .models import Company, CompanyAccess


class CompanyAccessInline(admin.TabularInline):
    model = CompanyAccess
    fk_name = 'company'
    extra = 0
    autocomplete_fields = ['user']
    readonly_fields = ['granted_by']


@admin.register(Company)
class CompanyAdmin(TranslationAdmin):
    list_display = ['name', 'slug', 'status', 'show_on_site', 'created_at']
    list_filter = ['status', 'show_on_site']
    search_fields = ['name_ar', 'name_en', 'slug']
    inlines = [CompanyAccessInline]


@admin.register(CompanyAccess)
class CompanyAccessAdmin(admin.ModelAdmin):
    list_display = ['user', 'company', 'level', 'granted_by', 'created_at']
    list_filter = ['level']
    autocomplete_fields = ['user', 'company']
