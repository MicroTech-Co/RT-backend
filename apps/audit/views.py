import django_filters
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, viewsets

from apps.core.pagination import LongListCursorPagination
from apps.core.permissions import IsAdminRole

from .models import AuditLog
from .serializers import AuditLogSerializer


class AuditLogFilter(django_filters.FilterSet):
    created_after = django_filters.DateFilter(field_name='created_at', lookup_expr='date__gte')
    created_before = django_filters.DateFilter(field_name='created_at', lookup_expr='date__lte')

    class Meta:
        model = AuditLog
        fields = ['user', 'action', 'object_type', 'object_id', 'company']


class AuditLogViewSet(viewsets.ReadOnlyModelViewSet):
    """Audit log (admins only). Filter by user, action, company, object and date range."""

    queryset = AuditLog.objects.select_related('user')
    serializer_class = AuditLogSerializer
    permission_classes = [IsAdminRole]
    pagination_class = LongListCursorPagination  # always newest first
    filter_backends = [DjangoFilterBackend, filters.SearchFilter]
    filterset_class = AuditLogFilter
    search_fields = ['object_repr', 'user__email', 'user__full_name', 'ip']
