from django.contrib import admin

from .models import Asset, AssetVariant, Folder


@admin.register(Folder)
class FolderAdmin(admin.ModelAdmin):
    list_display = ['name', 'company', 'parent', 'created_at']
    list_filter = ['company']
    search_fields = ['name']


class AssetVariantInline(admin.TabularInline):
    model = AssetVariant
    extra = 0
    readonly_fields = ['kind', 'storage_key', 'public_key', 'mime', 'width', 'height', 'size']
    can_delete = False


@admin.register(Asset)
class AssetAdmin(admin.ModelAdmin):
    list_display = ['original_name', 'company', 'kind', 'status', 'size', 'version', 'is_latest', 'created_at', 'deleted_at']
    list_filter = ['kind', 'status', 'is_latest']
    search_fields = ['original_name', 'sha256']
    readonly_fields = ['storage_key', 'upload_id', 'sha256', 'size', 'mime', 'version_group', 'scan_result']
    inlines = [AssetVariantInline]
