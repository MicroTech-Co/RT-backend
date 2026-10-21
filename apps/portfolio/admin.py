from django import forms
from django.contrib import admin
from modeltranslation.admin import TranslationAdmin, TranslationTabularInline

from .models import Work, WorkMedia


class WorkMediaInline(TranslationTabularInline):
    model = WorkMedia
    extra = 0
    raw_id_fields = ['asset']


class WorkAdminForm(forms.ModelForm):
    social_media_platforms = forms.MultipleChoiceField(
        choices=Work.Platform.choices, required=False, widget=forms.CheckboxSelectMultiple,
    )

    class Meta:
        model = Work
        fields = '__all__'


@admin.register(Work)
class WorkAdmin(TranslationAdmin):
    form = WorkAdminForm
    list_display = ['title', 'company', 'is_published', 'is_featured', 'is_case_study', 'order']
    list_filter = ['is_published', 'is_featured', 'is_case_study', 'services']
    search_fields = ['title_ar', 'title_en', 'slug']
    raw_id_fields = ['cover']
    filter_horizontal = ['services']
    inlines = [WorkMediaInline]
