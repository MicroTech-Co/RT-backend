from modeltranslation.translator import TranslationOptions, register

from .models import Work, WorkMedia


@register(Work)
class WorkTranslationOptions(TranslationOptions):
    fields = ('title', 'summary', 'challenge', 'solution', 'results')


@register(WorkMedia)
class WorkMediaTranslationOptions(TranslationOptions):
    fields = ('caption',)
