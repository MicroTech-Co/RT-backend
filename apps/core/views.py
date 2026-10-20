from django.db import connection
from django.db.models import Count, Q, Sum
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.serializers import permissions_for
from apps.archive.models import Asset
from apps.archive.serializers import AssetSerializer
from apps.companies.models import Company
from apps.content.models import BlogPost, ContactMessage
from apps.portfolio.models import Work


class HealthView(APIView):
    """Liveness check for Uptime Kuma / Docker."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = []

    def get(self, request):
        connection.ensure_connection()
        return Response({'status': 'ok'})


class DashboardSummaryView(APIView):
    """Dashboard home: latest uploads, storage used, unread contact messages, counters."""

    def get(self, request):
        user = request.user
        data = {
            'permissions': permissions_for(user),
            'recent_uploads': [],
            'storage': None,
            'unread_messages': None,
            'counts': {
                'companies': Company.objects.filter(status=Company.Status.ACTIVE).count(),
                'works_published': Work.objects.filter(is_published=True).count(),
                'works_drafts': Work.objects.filter(is_published=False).count(),
                'blog_posts_published': BlogPost.objects.filter(is_published=True).count(),
            },
        }

        if user.has_files_access:
            recent = (
                Asset.objects.alive()
                .select_related('company', 'folder', 'uploaded_by')
                .prefetch_related('variants')
                .order_by('-created_at')[:10]
            )
            data['recent_uploads'] = AssetSerializer(recent, many=True, context={'request': request}).data
            totals = Asset.objects.exclude(status=Asset.Status.FAILED).aggregate(
                used_bytes=Sum('size'),
                files=Count('id', filter=Q(deleted_at__isnull=True)),
                trash_bytes=Sum('size', filter=Q(deleted_at__isnull=False)),
            )
            by_kind = (
                Asset.objects.alive().exclude(status=Asset.Status.FAILED)
                .values('kind').annotate(files=Count('id'), bytes=Sum('size')).order_by('kind')
            )
            data['storage'] = {
                'used_bytes': totals['used_bytes'] or 0,
                'files': totals['files'] or 0,
                'trash_bytes': totals['trash_bytes'] or 0,
                'by_kind': list(by_kind),
            }

        if user.can_manage_content:
            data['unread_messages'] = ContactMessage.objects.filter(is_read=False).count()

        return Response(data)
