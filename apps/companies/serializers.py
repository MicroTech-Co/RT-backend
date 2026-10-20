from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from apps.archive.permissions import FileAction, can_access_files, company_access_level

from .models import Company, CompanyAccess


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

    def get_assets_count(self, obj):
        return getattr(obj, 'assets_count', None)

    def get_works_count(self, obj):
        return getattr(obj, 'works_count', None)

    def get_storage_used(self, obj):
        return getattr(obj, 'storage_used', None)

    def get_my_access(self, obj):
        user = self.context['request'].user
        return {
            'level': 'full' if user.can_manage_content else company_access_level(user, obj.pk),
            'can_view_files': can_access_files(user, obj.pk, FileAction.VIEW),
            'can_upload': can_access_files(user, obj.pk, FileAction.UPLOAD),
            'can_delete': can_access_files(user, obj.pk, FileAction.DELETE),
            'can_purge': can_access_files(user, obj.pk, FileAction.PURGE),
        }


class CompanyAccessSerializer(serializers.ModelSerializer):
    user_email = serializers.CharField(source='user.email', read_only=True)
    user_name = serializers.CharField(source='user.full_name', read_only=True)
    user_role = serializers.CharField(source='user.role', read_only=True)
    user_can_view_files = serializers.BooleanField(source='user.can_view_files', read_only=True)
    company_name = serializers.CharField(source='company.name', read_only=True)
    granted_by_name = serializers.CharField(source='granted_by.full_name', read_only=True, default=None)

    class Meta:
        model = CompanyAccess
        fields = [
            'id', 'user', 'user_email', 'user_name', 'user_role', 'user_can_view_files',
            'company', 'company_name', 'level', 'granted_by', 'granted_by_name', 'created_at', 'updated_at',
        ]
        read_only_fields = ['granted_by', 'created_at', 'updated_at']

    def validate(self, attrs):
        if self.instance is not None:
            for field in ('user', 'company'):
                if field in attrs and attrs[field] != getattr(self.instance, field):
                    raise serializers.ValidationError({field: _('Create a new access entry instead.')})
        return attrs
