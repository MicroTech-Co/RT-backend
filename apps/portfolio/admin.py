from django.contrib import admin
from modeltranslation.admin import TranslationAdmin, TranslationTabularInline

from .models import Work, WorkMedia


class WorkMediaInline(TranslationTabularInline):
    model = WorkMedia
    extra = 0
    raw_id_fields = ['asset']


@admin.register(Work)
class WorkAdmin(TranslationAdmin):
    list_display = ['title', 'company', 'service', 'is_published', 'is_featured', 'is_case_study', 'order']
    list_filter = ['is_published', 'is_featured', 'is_case_study', 'service']
    search_fields = ['title_ar', 'title_en', 'slug']
    raw_id_fields = ['cover']
    inlines = [WorkMediaInline]
