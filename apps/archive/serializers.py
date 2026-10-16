import os
import re

from django.conf import settings
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from apps.companies.models import Company
from apps.core import storage

from .filetypes import guess_mime, kind_for_filename
from .models import Asset, AssetVariant, Folder

MAX_TAGS = 30
CONTROL_CHARS = re.compile(r'[\x00-\x1f\x7f]')


def clean_filename(name):
    name = os.path.basename(name.replace('\\', '/'))
    name = CONTROL_CHARS.sub('', name).strip()
    return name[:255]


def normalize_tags(tags):
    seen = []
    for tag in tags or []:
        tag = tag.strip().lower()[:50]
        if tag and tag not in seen:
            seen.append(tag)
    if len(seen) > MAX_TAGS:
        raise serializers.ValidationError(_('A file can have at most %(max)s tags.') % {'max': MAX_TAGS})
    return seen


def thumb_url(asset):
    """15-minute signed URL of the asset's thumbnail (variants must be prefetched)."""
    variants = {v.kind: v for v in asset.variants.all()}
    variant = variants.get(AssetVariant.Kind.THUMB) or variants.get(AssetVariant.Kind.POSTER)
    if variant is None:
        return None
    return storage.presign_download(variant.storage_key, settings.ARCHIVE_DOWNLOAD_URL_EXPIRY)


# --- folders -------------------------------------------------------------------

class FolderSerializer(serializers.ModelSerializer):
    children_count = serializers.IntegerField(read_only=True, default=0)
    assets_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Folder
        fields = ['id', 'company', 'parent', 'name', 'children_count', 'assets_count', 'created_at', 'updated_at']
        read_only_fields = ['created_at', 'updated_at']
        validators = []  # uniqueness is checked in validate() (NULL parent aware, case-insensitive)

    def validate_name(self, value):
        value = CONTROL_CHARS.sub('', value).strip()
        if not value or '/' in value:
            raise serializers.ValidationError(_('Invalid folder name.'))
        return value

    def validate(self, attrs):
        instance = self.instance
        company = attrs.get('company', getattr(instance, 'company', None))
        if instance is not None and 'company' in attrs and attrs['company'] != instance.company:
            raise serializers.ValidationError({'company': _('A folder cannot be moved to another company.')})
        parent = attrs['parent'] if 'parent' in attrs else getattr(instance, 'parent', None)
        if parent is not None:
            if parent.company_id != company.pk:
                raise serializers.ValidationError({'parent': _('The parent folder belongs to another company.')})
            if instance is not None:
                node = parent
                while node is not None:
                    if node.pk == instance.pk:
                        raise serializers.ValidationError({'parent': _('A folder cannot be moved inside itself.')})
                    node = node.parent
        name = attrs.get('name', getattr(instance, 'name', None))
        siblings = Folder.objects.filter(company=company, parent=parent, name__iexact=name)
        if instance is not None:
            siblings = siblings.exclude(pk=instance.pk)
        if siblings.exists():
            raise serializers.ValidationError({'name': _('A folder with this name already exists here.')})
        return attrs


# --- assets --------------------------------------------------------------------

class UserBriefField(serializers.Field):
    def to_representation(self, user):
        return {'id': user.pk, 'full_name': user.full_name} if user else None


class AssetSerializer(serializers.ModelSerializer):
    uploaded_by = UserBriefField(read_only=True)
    company_name = serializers.CharField(source='company.name', read_only=True)
    folder_name = serializers.CharField(source='folder.name', read_only=True, default=None)
    extension = serializers.CharField(read_only=True)
    thumb_url = serializers.SerializerMethodField()
    variants = serializers.SerializerMethodField()

    class Meta:
        model = Asset
        fields = [
            'id', 'company', 'company_name', 'folder', 'folder_name', 'original_name', 'extension', 'size',
            'mime', 'sha256', 'kind', 'status', 'error', 'scan_result', 'version', 'version_group',
            'is_latest', 'tags', 'uploaded_by', 'thumb_url', 'variants', 'created_at', 'updated_at', 'deleted_at',
        ]
        read_only_fields = fields

    def get_thumb_url(self, obj):
        return thumb_url(obj) if obj.status == Asset.Status.READY else None

    def get_variants(self, obj):
        return sorted(v.kind for v in obj.variants.all())


class AssetBriefSerializer(serializers.ModelSerializer):
    thumb_url = serializers.SerializerMethodField()

    class Meta:
        model = Asset
        fields = ['id', 'original_name', 'kind', 'status', 'mime', 'size', 'thumb_url']
        read_only_fields = fields

    def get_thumb_url(self, obj):
        return thumb_url(obj) if obj.status == Asset.Status.READY else None


class AssetUpdateSerializer(serializers.ModelSerializer):
    """Rename, move to another folder of the same company, edit tags."""

    class Meta:
        model = Asset
        fields = ['original_name', 'folder', 'tags']

    def validate_original_name(self, value):
        value = clean_filename(value)
        if not value:
            raise serializers.ValidationError(_('Invalid file name.'))
        if os.path.splitext(value)[1].lower() != os.path.splitext(self.instance.original_name)[1].lower():
            raise serializers.ValidationError(_('The file extension cannot be changed.'))
        return value

    def validate_folder(self, folder):
        if folder is not None and folder.company_id != self.instance.company_id:
            raise serializers.ValidationError(_('The folder belongs to another company.'))
        return folder

    def validate_tags(self, tags):
        return normalize_tags(tags)


class BulkIdsSerializer(serializers.Serializer):
    ids = serializers.ListField(child=serializers.IntegerField(min_value=1), allow_empty=False, max_length=500)


class BulkMoveSerializer(BulkIdsSerializer):
    folder = serializers.PrimaryKeyRelatedField(queryset=Folder.objects.all(), allow_null=True)


# --- uploads -------------------------------------------------------------------

class UploadInitiateSerializer(serializers.Serializer):
    company = serializers.PrimaryKeyRelatedField(queryset=Company.objects.all())
    folder = serializers.PrimaryKeyRelatedField(queryset=Folder.objects.all(), required=False, allow_null=True)
    filename = serializers.CharField(max_length=255)
    size = serializers.IntegerField(min_value=1)
    mime = serializers.CharField(max_length=150, required=False, allow_blank=True)
    tags = serializers.ListField(child=serializers.CharField(max_length=50), required=False)
    replaces = serializers.PrimaryKeyRelatedField(
        queryset=Asset.objects.alive(), required=False, allow_null=True,
        help_text='Upload a new version of this file.',
    )
    sha256 = serializers.RegexField(
        r'^[a-fA-F0-9]{64}$', required=False,
        help_text='Optional: lets the API reject a duplicate before uploading.',
    )

    def validate_filename(self, value):
        value = clean_filename(value)
        if not value:
            raise serializers.ValidationError(_('Invalid file name.'))
        if kind_for_filename(value) is None:
            raise serializers.ValidationError(_('This file type is not allowed.'))
        return value

    def validate_size(self, value):
        if value > settings.ARCHIVE_MAX_UPLOAD_SIZE:
            raise serializers.ValidationError(
                _('The file is too large (max %(max)s GB).') % {'max': settings.ARCHIVE_MAX_UPLOAD_SIZE // 1024 ** 3}
            )
        return value

    def validate_tags(self, tags):
        return normalize_tags(tags)

    def validate(self, attrs):
        company = attrs['company']
        if company.status != Company.Status.ACTIVE:
            raise serializers.ValidationError({'company': _('The company is archived.')})
        folder = attrs.get('folder')
        if folder is not None and folder.company_id != company.pk:
            raise serializers.ValidationError({'folder': _('The folder belongs to another company.')})
        replaces = attrs.get('replaces')
        if replaces is not None:
            if replaces.company_id != company.pk:
                raise serializers.ValidationError({'replaces': _('The file belongs to another company.')})
            if os.path.splitext(attrs['filename'])[1].lower() != os.path.splitext(replaces.original_name)[1].lower():
                raise serializers.ValidationError({'replaces': _('A new version must have the same file type.')})
        attrs['kind'] = kind_for_filename(attrs['filename'])
        attrs['mime'] = attrs.get('mime') or guess_mime(attrs['filename'])
        if attrs.get('sha256'):
            attrs['sha256'] = attrs['sha256'].lower()
        return attrs


class UploadPartSerializer(serializers.Serializer):
    part_number = serializers.IntegerField(min_value=1, max_value=10000)
    etag = serializers.CharField(max_length=200)


class UploadCompleteSerializer(serializers.Serializer):
    parts = UploadPartSerializer(many=True, allow_empty=False)


class SignPartsSerializer(serializers.Serializer):
    part_numbers = serializers.ListField(
        child=serializers.IntegerField(min_value=1, max_value=10000), allow_empty=False, max_length=1000,
    )
