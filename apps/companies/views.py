from django.db.models import BigIntegerField, Count, IntegerField, OuterRef, Subquery, Sum
from django.db.models.functions import Coalesce
from rest_framework import viewsets

from apps.archive.models import Asset
from apps.audit.models import AuditLog
from apps.audit.services import log_action
from apps.core.mixins import AuditMixin, ReorderMixin
from apps.core.permissions import IsAdminRole, IsContentManager, IsStaffMember
from apps.core.revalidate import notify_public_change
from apps.portfolio.models import Work

from .models import Company, CompanyAccess
from .serializers import CompanyAccessSerializer, CompanySerializer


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
      access       -> GET /company-access/?company=<id>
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
        if self.action == 'destroy':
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
        # Employees without file access only see the companies assigned to them.
        return queryset.filter(accesses__user=user).distinct()

    def get_create_kwargs(self):
        return {'created_by': self.request.user}

    def after_reorder(self, objects):
        notify_public_change('clients', 'home')


class CompanyAccessViewSet(viewsets.ModelViewSet):
    """Grant / change / revoke an employee's access level on a company (admins only)."""

    queryset = CompanyAccess.objects.select_related('user', 'company', 'granted_by')
    serializer_class = CompanyAccessSerializer
    permission_classes = [IsAdminRole]
    filterset_fields = ['company', 'user', 'level']
    search_fields = ['user__email', 'user__full_name', 'company__name_ar', 'company__name_en']
    lookup_value_regex = r'\d+'

    def _log(self, access, op, extra=None):
        log_action(
            self.request, AuditLog.Action.PERMISSION_CHANGE,
            object_type='companyaccess', object_id=access.pk, object_repr=str(access)[:255],
            company_id=access.company_id,
            changes={'op': op, 'user': access.user_id, 'level': access.level, **(extra or {})},
        )

    def perform_create(self, serializer):
        access = serializer.save(granted_by=self.request.user)
        self._log(access, 'grant')

    def perform_update(self, serializer):
        before = serializer.instance.level
        access = serializer.save(granted_by=self.request.user)
        self._log(access, 'change', {'from': before})

    def perform_destroy(self, instance):
        self._log(instance, 'revoke')
        instance.delete()
