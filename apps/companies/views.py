from django.db.models import BigIntegerField, Count, IntegerField, OuterRef, Subquery, Sum
from django.db.models.functions import Coalesce
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.archive.models import Asset
from apps.audit.models import AuditLog
from apps.audit.services import log_action
from apps.core.mixins import AuditMixin, ReorderMixin
from apps.core.permissions import IsAdminRole, IsContentManager, IsStaffMember
from apps.core.revalidate import notify_public_change
from apps.portfolio.models import Work

from .models import Company
from .serializers import CompanySerializer
from .services import purge_company


def _count_subquery(queryset, output_field):
    return Coalesce(
        Subquery(queryset.order_by().values('company').annotate(total=Count('id')).values('total')[:1]),
        0,
        output_field=output_field,
    )


class CompanyViewSet(AuditMixin, ReorderMixin, viewsets.ModelViewSet):
    """
    Companies. Tabs of a company page map to:
      files        -> GET /assets/?company=<id>&folder=root   (and /folders/tree/?company=<id>)
      works        -> GET /works/?company=<id>
      testimonials -> GET /testimonials/?company=<id>
      log          -> GET /audit-logs/?company=<id>
    """

    serializer_class = CompanySerializer
    filterset_fields = ['status', 'show_on_site']
    search_fields = ['name_ar', 'name_en', 'slug', 'industry_ar', 'industry_en', 'contact_person']
    ordering_fields = ['order', 'created_at', 'name_ar', 'name_en']
    lookup_value_regex = r'\d+'

    def get_permissions(self):
        if self.action in ('list', 'retrieve'):
            return [IsStaffMember()]
        if self.action in ('destroy', 'purge'):
            return [IsAdminRole()]
        return [IsContentManager()]

    def get_queryset(self):
        alive_assets = Asset.objects.filter(company=OuterRef('pk'), deleted_at__isnull=True)
        queryset = Company.objects.annotate(
            assets_count=_count_subquery(alive_assets, IntegerField()),
            storage_used=Coalesce(
                Subquery(
                    Asset.objects.filter(company=OuterRef('pk')).order_by().values('company')
                    .annotate(total=Sum('size')).values('total')[:1]
                ),
                0,
                output_field=BigIntegerField(),
            ),
            works_count=_count_subquery(Work.objects.filter(company=OuterRef('pk')), IntegerField()),
        )
        user = self.request.user
        if user.can_manage_content or user.has_files_access:
            return queryset
        # Employees without file access have nothing to do with companies.
        return queryset.none()

    def get_create_kwargs(self):
        return {'created_by': self.request.user}

    def after_reorder(self, objects):
        notify_public_change('clients', 'home')

    @action(detail=True, methods=['delete'])
    def purge(self, request, pk=None):
        """
        Permanent delete of the company with all its works, testimonials, folders and files
        (admins only). Cannot be undone. Returns {"works": n, "testimonials": n, "assets": n}.
        """
        company = self.get_object()
        snapshot = {'object_type': 'company', 'object_id': company.pk, 'object_repr': str(company)}
        deleted = purge_company(company)
        log_action(request, AuditLog.Action.PURGE, changes=deleted, **snapshot)
        return Response(deleted)
