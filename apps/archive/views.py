import math

import django_filters
from django.conf import settings
from django.db import transaction
from django.db.models import Count, Q
from django.utils.translation import gettext_lazy as _
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from apps.audit.models import AuditLog
from apps.audit.services import log_action
from apps.core import storage
from apps.core.exceptions import Conflict
from apps.core.mixins import AuditMixin
from apps.core.pagination import LongListCursorPagination
from apps.core.utils import parse_bool

from .models import Asset, Folder
from .permissions import FileAction, HasFilesAccess, deletable_company_ids, ensure_file_access
from .public import variant_urls
from .serializers import (
    AssetSerializer,
    AssetUpdateSerializer,
    BulkIdsSerializer,
    BulkMoveSerializer,
    FolderSerializer,
    SignPartsSerializer,
    UploadCompleteSerializer,
    UploadInitiateSerializer,
)
from .services import build_storage_key, purge_asset, restore_asset, trash_asset


def _storage_call(func, *args, **kwargs):
    try:
        return func(*args, **kwargs)
    except storage.STORAGE_ERRORS as exc:
        raise storage.StorageUnavailable() from exc


def _filter_parent(queryset, field, value):
    if value in ('root', 'null', 'none', ''):
        return queryset.filter(**{f'{field}__isnull': True})
    if str(value).isdigit():
        return queryset.filter(**{f'{field}_id': int(value)})
    return queryset.none()


# --- folders -------------------------------------------------------------------

class FolderFilter(django_filters.FilterSet):
    company = django_filters.NumberFilter()
    parent = django_filters.CharFilter(method='filter_parent', help_text='Folder id, or "root".')

    class Meta:
        model = Folder
        fields = ['company', 'parent']

    def filter_parent(self, queryset, name, value):
        return _filter_parent(queryset, 'parent', value)


class FolderViewSet(AuditMixin, viewsets.ModelViewSet):
    """
    Folder tree per company. Create/rename/move needs upload rights, delete needs
    delete rights and an empty folder.
    """

    serializer_class = FolderSerializer
    permission_classes = [HasFilesAccess]
    filterset_class = FolderFilter
    search_fields = ['name']
    ordering_fields = ['name', 'created_at']
    pagination_class = None
    lookup_value_regex = r'\d+'

    def get_queryset(self):
        return Folder.objects.annotate(
            children_count=Count('children', distinct=True),
            assets_count=Count('assets', filter=Q(assets__deleted_at__isnull=True), distinct=True),
        )

    def perform_create(self, serializer):
        ensure_file_access(self.request.user, serializer.validated_data['company'].pk, FileAction.UPLOAD)
        folder = serializer.save(created_by=self.request.user)
        log_action(self.request, AuditLog.Action.CREATE, folder)

    def perform_update(self, serializer):
        ensure_file_access(self.request.user, serializer.instance.company_id, FileAction.UPLOAD)
        super().perform_update(serializer)

    def perform_destroy(self, instance):
        ensure_file_access(self.request.user, instance.company_id, FileAction.DELETE)
        if instance.children.exists() or instance.assets.alive().exists():
            raise Conflict(_('The folder is not empty.'))
        super().perform_destroy(instance)

    @action(detail=False, methods=['get'])
    def tree(self, request):
        """GET /folders/tree/?company=<id> — the whole folder tree, nested."""
        company_id = request.query_params.get('company')
        if not str(company_id or '').isdigit():
            raise ValidationError({'company': _('This query parameter is required.')})
        folders = list(self.get_queryset().filter(company_id=int(company_id)).order_by('name'))
        nodes = {
            f.pk: {
                'id': f.pk, 'name': f.name, 'parent': f.parent_id,
                'assets_count': f.assets_count, 'children': [],
            }
            for f in folders
        }
        roots = []
        for folder in folders:
            node = nodes[folder.pk]
            if folder.parent_id in nodes:
                nodes[folder.parent_id]['children'].append(node)
            else:
                roots.append(node)
        return Response(roots)

    @action(detail=True, methods=['get'])
    def path(self, request, pk=None):
        """Breadcrumbs from the root to this folder."""
        folder = self.get_object()
        return Response([{'id': f.pk, 'name': f.name} for f in folder.ancestors()])


# --- assets --------------------------------------------------------------------

class AssetFilter(django_filters.FilterSet):
    company = django_filters.NumberFilter()
    folder = django_filters.CharFilter(method='filter_folder', help_text='Folder id, or "root". Omit to search the whole company.')
    kind = django_filters.ChoiceFilter(choices=Asset.Kind.choices)
    status = django_filters.ChoiceFilter(choices=Asset.Status.choices)
    uploaded_by = django_filters.NumberFilter()
    tags = django_filters.CharFilter(method='filter_tags', help_text='Comma separated; matches any.')
    q = django_filters.CharFilter(method='filter_q', help_text='Search by file name or tag.')
    created_after = django_filters.DateFilter(field_name='created_at', lookup_expr='date__gte')
    created_before = django_filters.DateFilter(field_name='created_at', lookup_expr='date__lte')
    version_group = django_filters.UUIDFilter()

    class Meta:
        model = Asset
        fields = ['company', 'folder', 'kind', 'status', 'uploaded_by', 'version_group']

    def filter_folder(self, queryset, name, value):
        return _filter_parent(queryset, 'folder', value)

    def filter_tags(self, queryset, name, value):
        tags = [t.strip().lower() for t in value.split(',') if t.strip()]
        return queryset.filter(tags__overlap=tags) if tags else queryset

    def filter_q(self, queryset, name, value):
        value = value.strip()
        if not value:
            return queryset
        return queryset.filter(Q(original_name__icontains=value) | Q(tags__contains=[value.lower()]))


ASSET_ACTION_RIGHTS = {
    'retrieve': FileAction.VIEW,
    'download': FileAction.VIEW,
    'preview': FileAction.VIEW,
    'versions': FileAction.VIEW,
    'update': FileAction.UPLOAD,
    'partial_update': FileAction.UPLOAD,
    'destroy': FileAction.DELETE,
    'restore': FileAction.DELETE,
    'purge': FileAction.PURGE,
}


class AssetViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    """
    Archive browser (Google-Drive-like). Files are created through /uploads/.
    List: ?company=&folder=root|<id>&q=&kind=&tags=&created_after=&created_before=&all_versions=true
    DELETE moves the file to the trash (30 days); /purge/ deletes permanently (admins).
    """

    permission_classes = [HasFilesAccess]
    filterset_class = AssetFilter
    ordering_fields = ['created_at', 'original_name', 'size']
    ordering = ['-created_at']  # required by cursor pagination when ?ordering= is absent
    pagination_class = LongListCursorPagination
    lookup_value_regex = r'\d+'
    http_method_names = ['get', 'patch', 'post', 'delete', 'head', 'options']

    def get_queryset(self):
        queryset = Asset.objects.select_related('company', 'folder', 'uploaded_by').prefetch_related('variants')
        if self.action in ('restore', 'purge', 'trash'):
            return queryset.trashed()
        queryset = queryset.alive()
        if self.action == 'list' and not parse_bool(self.request.query_params.get('all_versions', '')):
            queryset = queryset.filter(is_latest=True)
        return queryset

    def get_serializer_class(self):
        if self.action in ('update', 'partial_update'):
            return AssetUpdateSerializer
        return AssetSerializer

    def get_object(self):
        asset = super().get_object()
        ensure_file_access(self.request.user, asset.company_id, ASSET_ACTION_RIGHTS.get(self.action, FileAction.VIEW))
        return asset

    def _out(self, asset):
        return AssetSerializer(asset, context=self.get_serializer_context()).data

    @extend_schema(request=AssetUpdateSerializer, responses=AssetSerializer)
    def update(self, request, *args, **kwargs):
        partial = kwargs.pop('partial', False)
        asset = self.get_object()
        old_folder = asset.folder_id
        serializer = AssetUpdateSerializer(asset, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        moved = 'folder' in serializer.validated_data and asset.folder_id != old_folder
        log_action(
            request, AuditLog.Action.MOVE if moved else AuditLog.Action.UPDATE, asset,
            changes={'fields': sorted(serializer.validated_data.keys()), 'from_folder': old_folder} if moved
            else {'fields': sorted(serializer.validated_data.keys())},
        )
        asset.refresh_from_db()
        return Response(self._out(asset))

    def perform_destroy(self, instance):
        trash_asset(instance, self.request.user)
        log_action(self.request, AuditLog.Action.DELETE, instance, changes={'trash': True})

    @action(detail=True, methods=['get'])
    def download(self, request, pk=None):
        """15-minute signed download URL of the original file (logged in the audit log)."""
        asset = self.get_object()
        if asset.status != Asset.Status.READY:
            raise Conflict(_('The file is not available for download (status: %(status)s).') % {'status': asset.status})
        expires = settings.ARCHIVE_DOWNLOAD_URL_EXPIRY
        url = storage.presign_download(asset.storage_key, expires, filename=asset.original_name)
        log_action(request, AuditLog.Action.DOWNLOAD, asset)
        return Response({'url': url, 'expires_in': expires, 'filename': asset.original_name})

    @action(detail=True, methods=['get'])
    def preview(self, request, pk=None):
        """Signed URLs of the generated previews (thumb, webp, avif, mp4_preview, poster, preview)."""
        asset = self.get_object()
        return Response({
            'id': asset.pk,
            'kind': asset.kind,
            'status': asset.status,
            'variants': variant_urls(asset, public=False) or {},
            'expires_in': settings.ARCHIVE_DOWNLOAD_URL_EXPIRY,
        })

    @action(detail=True, methods=['get'])
    def versions(self, request, pk=None):
        asset = self.get_object()
        queryset = self.get_queryset().filter(version_group=asset.version_group).order_by('-version')
        return Response(AssetSerializer(queryset, many=True, context=self.get_serializer_context()).data)

    @action(detail=False, methods=['get'])
    def trash(self, request):
        """Files in the trash (deleted less than 30 days ago) for companies you can delete in."""
        queryset = self.filter_queryset(self.get_queryset())
        allowed = deletable_company_ids(request.user)
        if allowed is not None:
            queryset = queryset.filter(company_id__in=allowed)
        page = self.paginate_queryset(queryset)
        return self.get_paginated_response(AssetSerializer(page, many=True, context=self.get_serializer_context()).data)

    @action(detail=True, methods=['post'])
    def restore(self, request, pk=None):
        asset = self.get_object()
        restore_asset(asset)
        log_action(request, AuditLog.Action.RESTORE, asset)
        return Response(self._out(asset))

    @action(detail=True, methods=['delete'])
    def purge(self, request, pk=None):
        """Permanent delete of a trashed file (admins only)."""
        asset = self.get_object()
        snapshot = {'object_type': 'asset', 'object_id': asset.pk, 'object_repr': asset.original_name,
                    'company_id': asset.company_id}
        purge_asset(asset)
        log_action(request, AuditLog.Action.PURGE, **snapshot)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(request=BulkIdsSerializer)
    @action(detail=False, methods=['post'], url_path='bulk-delete')
    def bulk_delete(self, request):
        serializer = BulkIdsSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        assets = list(Asset.objects.alive().filter(pk__in=serializer.validated_data['ids']))
        for asset in assets:
            ensure_file_access(request.user, asset.company_id, FileAction.DELETE)
        with transaction.atomic():
            for asset in assets:
                trash_asset(asset, request.user)
                log_action(request, AuditLog.Action.DELETE, asset, changes={'trash': True, 'bulk': True})
        return Response({'deleted': len(assets)})

    @extend_schema(request=BulkMoveSerializer)
    @action(detail=False, methods=['post'], url_path='bulk-move')
    def bulk_move(self, request):
        serializer = BulkMoveSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        folder = serializer.validated_data['folder']
        assets = list(Asset.objects.alive().filter(pk__in=serializer.validated_data['ids']))
        for asset in assets:
            ensure_file_access(request.user, asset.company_id, FileAction.UPLOAD)
            if folder is not None and folder.company_id != asset.company_id:
                raise ValidationError({'folder': _('The folder belongs to another company.')})
        with transaction.atomic():
            for asset in assets:
                old_folder = asset.folder_id
                asset.folder = folder
                asset.save(update_fields=['folder', 'updated_at'])
                log_action(request, AuditLog.Action.MOVE, asset, changes={'from_folder': old_folder, 'bulk': True})
        return Response({'moved': len(assets)})


# --- uploads -------------------------------------------------------------------

class UploadViewSet(viewsets.GenericViewSet):
    """
    Direct-to-MinIO multipart upload (files never pass through Django):
      1. POST   /uploads/                    -> asset_id + signed URL per 50MB part
      2. PUT    each part to its URL from the browser, keep the ETag response header
      3. POST   /uploads/<id>/complete/      {"parts": [{"part_number": 1, "etag": "..."}]}
    Resume after a network drop: GET /uploads/<id>/ (parts already stored) and
    POST /uploads/<id>/sign-parts/ for fresh URLs. DELETE /uploads/<id>/ aborts.
    """

    permission_classes = [HasFilesAccess]
    serializer_class = UploadInitiateSerializer
    lookup_value_regex = r'\d+'
    pagination_class = None
    filter_backends = []

    def get_queryset(self):
        queryset = Asset.objects.filter(status=Asset.Status.UPLOADING)
        if not self.request.user.is_admin:
            queryset = queryset.filter(uploaded_by=self.request.user)
        return queryset

    @staticmethod
    def _part_count(size):
        return max(1, math.ceil(size / settings.ARCHIVE_UPLOAD_PART_SIZE))

    def _signed_parts(self, asset, part_numbers):
        expires = settings.ARCHIVE_UPLOAD_URL_EXPIRY
        return [
            {'part_number': n, 'url': storage.presign_upload_part(asset.storage_key, asset.upload_id, n, expires)}
            for n in part_numbers
        ]

    def create(self, request):
        serializer = UploadInitiateSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        company = data['company']
        ensure_file_access(request.user, company.pk, FileAction.UPLOAD)

        if data.get('sha256'):
            duplicate = Asset.objects.alive().filter(
                company=company, sha256=data['sha256'], status=Asset.Status.READY,
            ).first()
            if duplicate is not None:
                return Response(
                    {'detail': _('This file already exists in the company archive.'), 'code': 'duplicate',
                     'asset': duplicate.pk},
                    status=status.HTTP_409_CONFLICT,
                )

        asset = Asset(
            company=company,
            folder=data.get('folder'),
            original_name=data['filename'],
            storage_key=build_storage_key(company.pk, data['filename']),
            size=data['size'],
            mime=data['mime'],
            kind=data['kind'],
            tags=data.get('tags', []),
            status=Asset.Status.UPLOADING,
            uploaded_by=request.user,
        )
        replaces = data.get('replaces')
        if replaces is not None:
            asset.folder = replaces.folder
            asset.version_group = replaces.version_group
            asset.version = (
                Asset.objects.filter(version_group=replaces.version_group).order_by('-version')
                .values_list('version', flat=True).first() or 1
            ) + 1
            asset.is_latest = False  # becomes latest once processed

        asset.upload_id = _storage_call(storage.create_multipart_upload, asset.storage_key, asset.mime)
        asset.save()

        part_count = self._part_count(asset.size)
        return Response(
            {
                'asset_id': asset.pk,
                'part_size': settings.ARCHIVE_UPLOAD_PART_SIZE,
                'part_count': part_count,
                'expires_in': settings.ARCHIVE_UPLOAD_URL_EXPIRY,
                'parts': self._signed_parts(asset, range(1, part_count + 1)),
            },
            status=status.HTTP_201_CREATED,
        )

    def retrieve(self, request, pk=None):
        """Upload state for resuming: which parts MinIO already has."""
        asset = self.get_object()
        uploaded = _storage_call(storage.list_parts, asset.storage_key, asset.upload_id)
        return Response({
            'asset_id': asset.pk,
            'filename': asset.original_name,
            'size': asset.size,
            'part_size': settings.ARCHIVE_UPLOAD_PART_SIZE,
            'part_count': self._part_count(asset.size),
            'uploaded_parts': uploaded,
        })

    @extend_schema(request=SignPartsSerializer)
    @action(detail=True, methods=['post'], url_path='sign-parts')
    def sign_parts(self, request, pk=None):
        asset = self.get_object()
        serializer = SignPartsSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        part_count = self._part_count(asset.size)
        numbers = sorted({n for n in serializer.validated_data['part_numbers'] if n <= part_count})
        return Response({'expires_in': settings.ARCHIVE_UPLOAD_URL_EXPIRY, 'parts': self._signed_parts(asset, numbers)})

    @extend_schema(request=UploadCompleteSerializer, responses=AssetSerializer)
    @action(detail=True, methods=['post'])
    def complete(self, request, pk=None):
        asset = self.get_object()
        serializer = UploadCompleteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        parts = sorted(serializer.validated_data['parts'], key=lambda p: p['part_number'])
        try:
            storage.complete_multipart_upload(asset.storage_key, asset.upload_id, parts)
            head = storage.head_object(asset.storage_key)
        except storage.STORAGE_ERRORS as exc:
            raise ValidationError({'parts': _('Could not complete the upload: %(error)s') % {'error': exc}})

        actual_size = int(head.get('ContentLength', 0))
        if actual_size > settings.ARCHIVE_MAX_UPLOAD_SIZE:
            _storage_call(storage.delete_object, asset.storage_key)
            asset.delete()
            raise ValidationError({'size': _('The uploaded file is larger than allowed.')})

        asset.size = actual_size
        asset.upload_id = ''
        asset.status = Asset.Status.PROCESSING
        asset.save(update_fields=['size', 'upload_id', 'status', 'updated_at'])
        log_action(request, AuditLog.Action.UPLOAD, asset, changes={'size': actual_size, 'version': asset.version})

        from .tasks import process_asset_task

        transaction.on_commit(lambda: process_asset_task.delay(asset.pk))
        asset = Asset.objects.select_related('company', 'folder', 'uploaded_by').prefetch_related('variants').get(pk=asset.pk)
        return Response(AssetSerializer(asset, context=self.get_serializer_context()).data)

    def destroy(self, request, pk=None):
        """Abort an unfinished upload."""
        asset = self.get_object()
        _storage_call(storage.abort_multipart_upload, asset.storage_key, asset.upload_id)
        asset.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
