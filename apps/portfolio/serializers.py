from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from apps.archive.models import Asset
from apps.archive.serializers import AssetBriefSerializer
from apps.content.models import Service

from .models import Work, WorkMedia

GALLERY_KINDS = {Asset.Kind.IMAGE, Asset.Kind.VIDEO}


class ServiceBriefSerializer(serializers.ModelSerializer):
    class Meta:
        model = Service
        fields = ['id', 'title']


def validate_work_asset(company_id, asset):
    if asset.company_id != company_id:
        raise serializers.ValidationError(_("The file must come from the company's own archive."))
    if asset.deleted_at is not None:
        raise serializers.ValidationError(_('The file is in the trash.'))
    if asset.status != Asset.Status.READY:
        raise serializers.ValidationError(_('The file is still being processed.'))
    if asset.kind not in GALLERY_KINDS:
        raise serializers.ValidationError(_('Only images and videos can be shown in the portfolio.'))
    return asset


class WorkMediaSerializer(serializers.ModelSerializer):
    asset = serializers.PrimaryKeyRelatedField(queryset=Asset.objects.alive())
    asset_detail = AssetBriefSerializer(source='asset', read_only=True)

    class Meta:
        model = WorkMedia
        fields = ['id', 'asset', 'asset_detail', 'order', 'caption_ar', 'caption_en']
        validators = []

    def validate(self, attrs):
        work = self.context['work']
        asset = attrs.get('asset')
        if asset is not None:
            try:
                validate_work_asset(work.company_id, asset)
            except serializers.ValidationError as exc:
                raise serializers.ValidationError({'asset': exc.detail})
            duplicates = WorkMedia.objects.filter(work=work, asset=asset)
            if self.instance is not None:
                duplicates = duplicates.exclude(pk=self.instance.pk)
            if duplicates.exists():
                raise serializers.ValidationError({'asset': _('This file is already in the work.')})
        return attrs


class WorkSerializer(serializers.ModelSerializer):
    """Publishing goes through /publish/ and /unpublish/ (admins & content managers)."""

    company_name = serializers.CharField(source='company.name', read_only=True)
    services_detail = ServiceBriefSerializer(source='services', many=True, read_only=True)
    cover = serializers.PrimaryKeyRelatedField(queryset=Asset.objects.alive(), required=False, allow_null=True)
    cover_detail = AssetBriefSerializer(source='cover', read_only=True)
    media = WorkMediaSerializer(many=True, read_only=True)
    created_by_name = serializers.CharField(source='created_by.full_name', read_only=True, default=None)

    class Meta:
        model = Work
        fields = [
            'id', 'company', 'company_name', 'services', 'services_detail','title_ar', 'title_en', 'slug',
            'summary_ar', 'summary_en', 'cover', 'cover_detail', 'is_case_study',
            'challenge_ar', 'challenge_en', 'solution_ar', 'solution_en', 'results_ar', 'results_en',
            'duration_value', 'duration_unit', 'social_media_platforms', 'is_published', 'is_featured', 'order', 'published_at', 'media',
            'created_by', 'created_by_name', 'created_at', 'updated_at',
        ]
        read_only_fields = ['is_published', 'published_at', 'created_by', 'created_at', 'updated_at']
        extra_kwargs = {
            'title_ar': {'required': True, 'allow_blank': False},
            'slug': {'required': False},
        }

    def validate_social_media_platforms(self, value):
        return list(dict.fromkeys(value))  # drop duplicates, keep the chosen order

    def validate(self, attrs):
        user = self.context['request'].user
        instance = self.instance
        company = attrs.get('company') or getattr(instance, 'company', None)
        if instance is not None and 'company' in attrs and attrs['company'] != instance.company:
            if instance.media.exists():
                raise serializers.ValidationError(
                    {'company': _('Remove the media before moving the work to another company.')}
                )
        duration_value = attrs.get('duration_value', getattr(instance, 'duration_value', None))
        duration_unit = attrs.get('duration_unit', getattr(instance, 'duration_unit', ''))
        if (duration_value is None) != (not duration_unit):
            raise serializers.ValidationError(
                {'duration_value': _('Set both the duration and its unit, or leave both empty.')}
            )
        cover = attrs.get('cover')
        if cover is not None:
            if not (user.can_manage_content or user.has_files_access):
                raise serializers.ValidationError(
                    {'cover': _('You need access to company files to attach media to portfolio works.')}
                )
            try:
                validate_work_asset(company.pk, cover)
            except serializers.ValidationError as exc:
                raise serializers.ValidationError({'cover': exc.detail})
        if not user.can_manage_content:
            # Employees prepare drafts only; featuring and ordering belong to content managers.
            attrs.pop('is_featured', None)
            attrs.pop('order', None)
        return attrs
