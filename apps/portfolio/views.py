from django.db import transaction
from django.db.models import Prefetch
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from drf_spectacular.utils import extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from apps.archive.services import queue_public_sync
from apps.audit.models import AuditLog
from apps.audit.services import log_action
from apps.content.public_serializers import PublicWorkDetailSerializer
from apps.core.mixins import ReorderMixin, ReorderSerializer
from apps.core.permissions import IsContentManager, IsStaffMember

from .models import Work, WorkMedia
from .serializers import WorkMediaSerializer, WorkSerializer


class WorkViewSet(ReorderMixin, viewsets.ModelViewSet):
    """
    Portfolio works. Flow: create work -> pick the company -> attach files from its
    archive (/media/) -> write texts in both languages -> /preview/ -> /publish/.
    Employees can create and edit their own drafts; publishing, featuring and
    ordering are for admins and content managers.
    """

    serializer_class = WorkSerializer
    filterset_fields = ['company', 'services','is_published', 'is_case_study', 'is_featured', 'created_by']
    search_fields = ['title_ar', 'title_en', 'slug']
    ordering_fields = ['order', 'published_at', 'created_at']
    lookup_value_regex = r'\d+'

    def get_permissions(self):
        if self.action in ('publish', 'unpublish', 'reorder'):
            return [IsContentManager()]
        return [IsStaffMember()]

    def get_queryset(self):
        media = WorkMedia.objects.select_related('asset').prefetch_related('asset__variants')
        return Work.objects.select_related('company', 'cover', 'created_by').prefetch_related(
            Prefetch('media', queryset=media), 'cover__variants', 'services',
        )

    # --- edit rights ---------------------------------------------------------

    def _ensure_can_edit(self, work, needs_files=False):
        user = self.request.user
        if user.can_manage_content:
            return
        if needs_files and not user.has_files_access:
            raise PermissionDenied(_('You need access to company files to attach media to portfolio works.'))
        if work.is_published or work.created_by_id != user.pk:
            raise PermissionDenied(_('Employees can only edit their own unpublished drafts.'))

    def _sync(self, *asset_id_sets):
        ids = set()
        for id_set in asset_id_sets:
            ids |= set(id_set)
        queue_public_sync(ids)

    def perform_create(self, serializer):
        work = serializer.save(created_by=self.request.user)
        log_action(self.request, AuditLog.Action.CREATE, work)

    def perform_update(self, serializer):
        self._ensure_can_edit(serializer.instance)
        before = serializer.instance.asset_ids()
        work = serializer.save()
        log_action(self.request, AuditLog.Action.UPDATE, work, changes={'fields': sorted(serializer.validated_data)})
        if work.is_published:
            self._sync(before, work.asset_ids())

    def perform_destroy(self, instance):
        self._ensure_can_edit(instance)
        asset_ids = instance.asset_ids()
        snapshot = {'object_type': 'work', 'object_id': instance.pk, 'object_repr': str(instance),
                    'company_id': instance.company_id}
        instance.delete()
        log_action(self.request, AuditLog.Action.DELETE, **snapshot)
        self._sync(asset_ids)

    def after_reorder(self, objects):
        from apps.core.revalidate import notify_public_change

        notify_public_change('works', 'home')

    # --- publishing ------------------------------------------------------------

    @action(detail=True, methods=['post'])
    def publish(self, request, pk=None):
        work = self.get_object()
        work.is_published = True
        work.published_at = work.published_at or timezone.now()
        work.save(update_fields=['is_published', 'published_at', 'updated_at'])
        self._sync(work.asset_ids())
        log_action(request, AuditLog.Action.PUBLISH, work)
        return Response(self.get_serializer(work).data)

    @action(detail=True, methods=['post'])
    def unpublish(self, request, pk=None):
        work = self.get_object()
        work.is_published = False
        work.save(update_fields=['is_published', 'updated_at'])
        self._sync(work.asset_ids())
        log_action(request, AuditLog.Action.UNPUBLISH, work)
        return Response(self.get_serializer(work).data)

    @action(detail=True, methods=['get'])
    def preview(self, request, pk=None):
        """The work exactly as the website will show it (signed URLs, works for drafts too)."""
        work = self.get_object()
        return Response(PublicWorkDetailSerializer(work, context={'request': request, 'preview': True}).data)

    # --- media (files from the company archive) --------------------------------

    @extend_schema(request=WorkMediaSerializer, responses=WorkMediaSerializer)
    @action(detail=True, methods=['get', 'post'], url_path='media')
    def media(self, request, pk=None):
        work = self.get_object()
        if request.method == 'GET':
            return Response(WorkMediaSerializer(work.media.all(), many=True, context={'work': work}).data)
        self._ensure_can_edit(work, needs_files=True)
        serializer = WorkMediaSerializer(data=request.data, context={'work': work, 'request': request})
        serializer.is_valid(raise_exception=True)
        if 'order' not in serializer.validated_data:
            serializer.validated_data['order'] = work.media.count()
        item = serializer.save(work=work)
        log_action(request, AuditLog.Action.UPDATE, work, changes={'media_added': item.asset_id})
        if work.is_published:
            self._sync([item.asset_id])
        return Response(WorkMediaSerializer(item, context={'work': work}).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=WorkMediaSerializer, responses=WorkMediaSerializer)
    @action(detail=True, methods=['patch', 'delete'], url_path=r'media/(?P<media_id>[0-9]+)')
    def media_detail(self, request, pk=None, media_id=None):
        work = self.get_object()
        self._ensure_can_edit(work, needs_files=True)
        item = work.media.filter(pk=media_id).first()
        if item is None:
            return Response({'detail': _('Not found.')}, status=status.HTTP_404_NOT_FOUND)
        if request.method == 'DELETE':
            asset_id = item.asset_id
            item.delete()
            log_action(request, AuditLog.Action.UPDATE, work, changes={'media_removed': asset_id})
            if work.is_published:
                self._sync([asset_id])
            return Response(status=status.HTTP_204_NO_CONTENT)
        old_asset = item.asset_id
        serializer = WorkMediaSerializer(item, data=request.data, partial=True, context={'work': work, 'request': request})
        serializer.is_valid(raise_exception=True)
        item = serializer.save()
        if work.is_published and item.asset_id != old_asset:
            self._sync([old_asset, item.asset_id])
        return Response(WorkMediaSerializer(item, context={'work': work}).data)

    @extend_schema(request=ReorderSerializer)
    @action(detail=True, methods=['post'], url_path='media/reorder')
    def media_reorder(self, request, pk=None):
        """{"ids": [<work media ids in display order>]}"""
        work = self.get_object()
        self._ensure_can_edit(work)
        serializer = ReorderSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        positions = {pk: index for index, pk in enumerate(serializer.validated_data['ids'])}
        items = list(work.media.filter(pk__in=positions))
        for item in items:
            item.order = positions[item.pk]
        with transaction.atomic():
            WorkMedia.objects.bulk_update(items, ['order'])
        if work.is_published:
            from apps.core.revalidate import notify_public_change

            notify_public_change('works', paths=[f'/{lang}/work/{work.slug}' for lang in ('ar', 'en')])
        media = WorkMedia.objects.filter(work=work).select_related('asset').prefetch_related('asset__variants')  # not the stale prefetch
        return Response(WorkMediaSerializer(media, many=True, context={'work': work}).data)
