from rest_framework import serializers

from apps.archive.permissions import FileAction, can_access_files
from apps.core.validators import validate_safe_svg

from .models import Company


class CompanySerializer(serializers.ModelSerializer):
    assets_count = serializers.SerializerMethodField()
    works_count = serializers.SerializerMethodField()
    storage_used = serializers.SerializerMethodField()
    my_access = serializers.SerializerMethodField()

    class Meta:
        model = Company
        fields = [
            'id', 'name_ar', 'name_en', 'slug', 'logo', 'industry_ar', 'industry_en', 'website',
            'contact_person', 'phone', 'status', 'show_on_site', 'order', 'notes',
            'assets_count', 'works_count', 'storage_used', 'my_access', 'created_at', 'updated_at',
        ]
        read_only_fields = ['created_at', 'updated_at']
        extra_kwargs = {
            'name_ar': {'required': True, 'allow_blank': False},
            'slug': {'required': False},
        }

    def validate_logo(self, value):
        validate_safe_svg(value)
        return value

    def get_assets_count(self, obj):
        return getattr(obj, 'assets_count', None)

    def get_works_count(self, obj):
        return getattr(obj, 'works_count', None)

    def get_storage_used(self, obj):
        return getattr(obj, 'storage_used', None)

    def get_my_access(self, obj):
        user = self.context['request'].user
        return {
            'can_view_files': can_access_files(user, FileAction.VIEW),
            'can_upload': can_access_files(user, FileAction.UPLOAD),
            'can_delete': can_access_files(user, FileAction.DELETE),
            'can_purge': can_access_files(user, FileAction.PURGE),
        }
