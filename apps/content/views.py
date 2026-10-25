from django.core.files.storage import default_storage
from django.db.models import Count
from django.utils.translation import gettext_lazy as _
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.models import AuditLog
from apps.audit.services import log_action
from apps.core.mixins import AuditMixin, ReorderMixin
from apps.core.permissions import IsContentManager, IsStaffMember
from apps.core.revalidate import notify_public_change
from apps.core.utils import UploadTo

from .models import BlogCategory, BlogPost, ContactMessage, Service, SiteSettings, TeamMember, Testimonial
from .serializers import (
    BlogCategorySerializer,
    BlogPostSerializer,
    ContactMessageSerializer,
    ContentImageSerializer,
    ServiceSerializer,
    SiteSettingsSerializer,
    TeamMemberSerializer,
    TestimonialSerializer,
)


class ContentViewSet(AuditMixin, viewsets.ModelViewSet):
    """Website content: every employee can read, admins & content managers can write."""

    lookup_value_regex = r'\d+'
    public_tags = ()

    def get_permissions(self):
        if self.action in ('list', 'retrieve'):
            return [IsStaffMember()]
        return [IsContentManager()]

    def after_reorder(self, objects):
        notify_public_change(*self.public_tags)


class DraftContentViewSet(ContentViewSet):
    """
    Employees add drafts (hidden from the website) and edit/delete their own drafts;
    admins & content managers publish (`publish_field`), order and edit everything.
    """

    publish_field = 'is_published'

    def get_permissions(self):
        if self.action == 'reorder':
            return [IsContentManager()]
        return [IsStaffMember()]

    def _ensure_can_edit(self, obj):
        user = self.request.user
        if not user.can_manage_content and (getattr(obj, self.publish_field) or obj.created_by_id != user.pk):
            raise PermissionDenied(_('Employees can only edit their own unpublished drafts.'))

    def _strip_manager_fields(self, serializer):
        if not self.request.user.can_manage_content:
            serializer.validated_data.pop(self.publish_field, None)
            serializer.validated_data.pop('order', None)

    def get_create_kwargs(self):
        kwargs = {'created_by': self.request.user}
        if not self.request.user.can_manage_content:
            kwargs[self.publish_field] = False
        return kwargs

    def perform_create(self, serializer):
        self._strip_manager_fields(serializer)
        super().perform_create(serializer)

    def perform_update(self, serializer):
        self._ensure_can_edit(serializer.instance)
        self._strip_manager_fields(serializer)
        super().perform_update(serializer)

    def perform_destroy(self, instance):
        self._ensure_can_edit(instance)
        super().perform_destroy(instance)


class ServiceViewSet(ReorderMixin, DraftContentViewSet):
    queryset = Service.objects.select_related('created_by')
    serializer_class = ServiceSerializer
    filterset_fields = ['is_active', 'created_by']
    search_fields = ['title_ar', 'title_en', 'slug']
    ordering_fields = ['order', 'created_at']
    public_tags = ('services', 'home')
    publish_field = 'is_active'


class TeamMemberViewSet(ReorderMixin, DraftContentViewSet):
    queryset = TeamMember.objects.select_related('created_by')
    serializer_class = TeamMemberSerializer
    filterset_fields = ['is_active', 'created_by']
    search_fields = ['name_ar', 'name_en', 'position_ar', 'position_en']
    ordering_fields = ['order', 'created_at']
    public_tags = ('team',)
    publish_field = 'is_active'


class TestimonialViewSet(ReorderMixin, DraftContentViewSet):
    queryset = Testimonial.objects.select_related('company', 'created_by')
    serializer_class = TestimonialSerializer
    filterset_fields = ['company', 'is_published', 'rating', 'created_by']
    search_fields = ['person_name_ar', 'person_name_en', 'quote_ar', 'quote_en']
    ordering_fields = ['order', 'created_at', 'rating']
    public_tags = ('testimonials', 'clients', 'home')


class BlogCategoryViewSet(ReorderMixin, ContentViewSet):
    queryset = BlogCategory.objects.annotate(posts_count=Count('posts'))
    serializer_class = BlogCategorySerializer
    search_fields = ['name_ar', 'name_en', 'slug']
    pagination_class = None
    public_tags = ('blog',)


class BlogPostViewSet(AuditMixin, viewsets.ModelViewSet):
    """
    Blog posts. Employees write drafts (and edit/delete their own drafts);
    admins & content managers publish.
    """

    queryset = BlogPost.objects.select_related('category', 'author')
    serializer_class = BlogPostSerializer
    filterset_fields = ['category', 'is_published', 'author']
    search_fields = ['title_ar', 'title_en', 'slug']
    ordering_fields = ['published_at', 'created_at', 'updated_at']
    lookup_value_regex = r'\d+'

    def get_permissions(self):
        if self.action in ('publish', 'unpublish'):
            return [IsContentManager()]
        return [IsStaffMember()]

    def _ensure_can_edit(self, post):
        user = self.request.user
        if not user.can_manage_content and (post.is_published or post.author_id != user.pk):
            raise PermissionDenied(_('Employees can only edit their own unpublished drafts.'))

    def get_create_kwargs(self):
        return {'author': self.request.user}

    def perform_update(self, serializer):
        self._ensure_can_edit(serializer.instance)
        super().perform_update(serializer)

    def perform_destroy(self, instance):
        self._ensure_can_edit(instance)
        super().perform_destroy(instance)

    @action(detail=True, methods=['post'])
    def publish(self, request, pk=None):
        post = self.get_object()
        post.is_published = True
        post.save()
        log_action(request, AuditLog.Action.PUBLISH, post)
        return Response(self.get_serializer(post).data)

    @action(detail=True, methods=['post'])
    def unpublish(self, request, pk=None):
        post = self.get_object()
        post.is_published = False
        post.save(update_fields=['is_published', 'updated_at'])
        log_action(request, AuditLog.Action.UNPUBLISH, post)
        return Response(self.get_serializer(post).data)


class ContentImageUploadView(APIView):
    """Upload an inline image for the blog editor; returns its public URL."""

    parser_classes = [MultiPartParser]

    @extend_schema(request={'multipart/form-data': ContentImageSerializer})
    def post(self, request):
        serializer = ContentImageSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        image = serializer.validated_data['image']
        name = default_storage.save(UploadTo('content/images')(None, image.name), image)
        return Response({'url': default_storage.url(name), 'path': name}, status=status.HTTP_201_CREATED)


class ContactMessageViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    """Contact form messages. PATCH {"is_read": true} to mark as read."""

    queryset = ContactMessage.objects.all()
    serializer_class = ContactMessageSerializer
    permission_classes = [IsContentManager]
    filterset_fields = ['is_read']
    search_fields = ['name', 'email', 'company_name', 'message']
    ordering_fields = ['created_at']
    http_method_names = ['get', 'patch', 'post', 'delete', 'head', 'options']
    lookup_value_regex = r'\d+'

    def perform_destroy(self, instance):
        log_action(self.request, AuditLog.Action.DELETE, instance)
        instance.delete()

    @action(detail=False, methods=['post'], url_path='mark-all-read')
    def mark_all_read(self, request):
        updated = ContactMessage.objects.filter(is_read=False).update(is_read=True)
        return Response({'updated': updated})


class SiteSettingsView(APIView):
    """Home page texts, numbers, contact info and social links (single record)."""

    def get_permissions(self):
        if self.request.method in ('GET', 'HEAD', 'OPTIONS'):
            return [IsStaffMember()]
        return [IsContentManager()]

    @extend_schema(responses=SiteSettingsSerializer)
    def get(self, request):
        return Response(SiteSettingsSerializer(SiteSettings.load(), context={'request': request}).data)

    @extend_schema(request=SiteSettingsSerializer, responses=SiteSettingsSerializer)
    def patch(self, request):
        settings_obj = SiteSettings.load()
        serializer = SiteSettingsSerializer(settings_obj, data=request.data, partial=True, context={'request': request})
        serializer.is_valid(raise_exception=True)
        serializer.save()
        log_action(request, AuditLog.Action.UPDATE, settings_obj, changes={'fields': sorted(serializer.validated_data)})
        return Response(serializer.data)
