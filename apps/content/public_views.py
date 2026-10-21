"""
Public API for the Next.js website (no authentication). GET responses are cached in
Redis and invalidated automatically whenever the dashboard saves content.
Language: `?lang=ar|en` (or Accept-Language); Arabic is the default and fallback.
"""

from django.db.models import Prefetch
from django.utils.translation import get_language
from django.utils.translation import gettext_lazy as _
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status, viewsets
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.companies.models import Company
from apps.core.cache import cached_public
from apps.core.tasks import send_email_task
from apps.core.turnstile import verify_turnstile
from apps.core.utils import get_client_ip, get_user_agent, parse_bool
from apps.portfolio.models import Work, WorkMedia

from .models import (
    CONTACT_SERVICES,
    BlogCategory,
    BlogPost,
    ContactMessage,
    Service,
    SiteSettings,
    TeamMember,
    Testimonial,
    default_contact_services,
)
from .public_serializers import (
    PublicBlogCategorySerializer,
    PublicBlogPostDetailSerializer,
    PublicBlogPostListSerializer,
    PublicClientSerializer,
    PublicContactSerializer,
    PublicServiceSerializer,
    PublicSiteSettingsSerializer,
    PublicTeamMemberSerializer,
    PublicTestimonialSerializer,
    PublicWorkDetailSerializer,
    PublicWorkListSerializer,
)

LANG_PARAM = OpenApiParameter('lang', str, enum=['ar', 'en'], description='Response language (default ar).')


class PublicMixin:
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = []


def published_works():
    media = (
        WorkMedia.objects.filter(asset__deleted_at__isnull=True)
        .select_related('asset')
        .prefetch_related('asset__variants')
    )
    return (
        Work.objects.filter(is_published=True)
        .select_related('company', 'cover')
        .prefetch_related(Prefetch('media', queryset=media), 'cover__variants', 'services')
    )


def published_testimonials():
    return Testimonial.objects.filter(is_published=True).select_related('company')


def site_clients():
    return Company.objects.filter(show_on_site=True, status=Company.Status.ACTIVE)


# --- pages -------------------------------------------------------------------

@extend_schema(parameters=[LANG_PARAM])
class PublicSiteSettingsView(PublicMixin, APIView):
    @cached_public
    def get(self, request):
        return Response(PublicSiteSettingsSerializer(SiteSettings.load(), context={'request': request}).data)


@extend_schema(parameters=[LANG_PARAM])
class PublicHomeView(PublicMixin, APIView):
    """Everything the home page needs in one call."""

    @cached_public
    def get(self, request):
        context = {'request': request}
        return Response({
            'settings': PublicSiteSettingsSerializer(SiteSettings.load(), context=context).data,
            'services': PublicServiceSerializer(Service.objects.filter(is_active=True), many=True, context=context).data,
            'featured_works': PublicWorkListSerializer(
                published_works().filter(is_featured=True)[:12], many=True, context=context,
            ).data,
            'clients': PublicClientSerializer(site_clients(), many=True, context=context).data,
            'testimonials': PublicTestimonialSerializer(published_testimonials()[:12], many=True, context=context).data,
        })


@extend_schema(parameters=[LANG_PARAM])
class PublicServiceViewSet(PublicMixin, viewsets.ReadOnlyModelViewSet):
    """Services list, and a service page with its published works."""

    queryset = Service.objects.filter(is_active=True)
    serializer_class = PublicServiceSerializer
    lookup_field = 'slug'
    lookup_value_regex = '[^/]+'
    pagination_class = None
    filter_backends = []

    @cached_public
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    @cached_public
    def retrieve(self, request, *args, **kwargs):
        service = self.get_object()
        context = self.get_serializer_context()
        data = dict(PublicServiceSerializer(service, context=context).data)
        data['works'] = PublicWorkListSerializer(published_works().filter(services=service), many=True, context=context).data
        return Response(data)


@extend_schema(parameters=[
    LANG_PARAM,
    OpenApiParameter('service', str, description='Service slug'),
    OpenApiParameter('company', str, description='Company slug'),
    OpenApiParameter('case_study', bool),
    OpenApiParameter('featured', bool),
])
class PublicWorkViewSet(PublicMixin, viewsets.ReadOnlyModelViewSet):
    """Portfolio grid (filter by service / company) and work / case study pages."""

    lookup_field = 'slug'
    lookup_value_regex = '[^/]+'
    filter_backends = []

    def get_queryset(self):
        queryset = published_works()
        params = self.request.query_params
        if params.get('service'):
            queryset = queryset.filter(services__slug=params['service']).distinct()
        if params.get('company'):
            queryset = queryset.filter(company__slug=params['company'])
        if 'case_study' in params:
            queryset = queryset.filter(is_case_study=parse_bool(params['case_study']))
        if 'featured' in params:
            queryset = queryset.filter(is_featured=parse_bool(params['featured']))
        return queryset

    def get_serializer_class(self):
        return PublicWorkDetailSerializer if self.action == 'retrieve' else PublicWorkListSerializer

    @cached_public
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    @cached_public
    def retrieve(self, request, *args, **kwargs):
        return super().retrieve(request, *args, **kwargs)


@extend_schema(parameters=[LANG_PARAM])
class PublicClientsView(PublicMixin, APIView):
    """Client logos (companies with show_on_site) + "Happy Clients" testimonials."""

    @cached_public
    def get(self, request):
        context = {'request': request}
        return Response({
            'clients': PublicClientSerializer(site_clients(), many=True, context=context).data,
            'testimonials': PublicTestimonialSerializer(published_testimonials(), many=True, context=context).data,
        })


@extend_schema(parameters=[LANG_PARAM])
class PublicTestimonialListView(PublicMixin, APIView):
    @cached_public
    def get(self, request):
        return Response(PublicTestimonialSerializer(published_testimonials(), many=True, context={'request': request}).data)


@extend_schema(parameters=[LANG_PARAM])
class PublicTeamView(PublicMixin, APIView):
    @cached_public
    def get(self, request):
        members = TeamMember.objects.filter(is_active=True)
        return Response(PublicTeamMemberSerializer(members, many=True, context={'request': request}).data)


@extend_schema(parameters=[LANG_PARAM])
class PublicBlogCategoryView(PublicMixin, APIView):
    @cached_public
    def get(self, request):
        return Response(PublicBlogCategorySerializer(BlogCategory.objects.all(), many=True).data)


@extend_schema(parameters=[LANG_PARAM, OpenApiParameter('category', str, description='Category slug')])
class PublicBlogPostViewSet(PublicMixin, viewsets.ReadOnlyModelViewSet):
    lookup_field = 'slug'
    lookup_value_regex = '[^/]+'
    filter_backends = []

    def get_queryset(self):
        queryset = BlogPost.objects.filter(is_published=True).select_related('category', 'author')
        category = self.request.query_params.get('category')
        if category:
            queryset = queryset.filter(category__slug=category)
        return queryset

    def get_serializer_class(self):
        return PublicBlogPostDetailSerializer if self.action == 'retrieve' else PublicBlogPostListSerializer

    @cached_public
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    @cached_public
    def retrieve(self, request, *args, **kwargs):
        return super().retrieve(request, *args, **kwargs)


class PublicSitemapView(PublicMixin, APIView):
    """Slugs + last modification dates for sitemap.xml (both languages share slugs)."""

    @cached_public
    def get(self, request):
        def rows(queryset):
            return [{'slug': slug, 'updated_at': updated} for slug, updated in queryset.values_list('slug', 'updated_at')]

        return Response({
            'languages': ['ar', 'en'],
            'services': rows(Service.objects.filter(is_active=True)),
            'works': rows(Work.objects.filter(is_published=True)),
            'blog_posts': rows(BlogPost.objects.filter(is_published=True)),
            'blog_categories': list(BlogCategory.objects.values_list('slug', flat=True)),
        })


class PublicContactView(PublicMixin, APIView):
    """Contact form (Cloudflare Turnstile + honeypot + 5 messages/hour per IP)."""

    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'contact'

    @extend_schema(request=PublicContactSerializer)
    def post(self, request):
        serializer = PublicContactSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        if data.get('website'):  # honeypot filled -> bot; pretend success
            return Response({'detail': _('Your message has been sent.')}, status=status.HTTP_201_CREATED)
        ip = get_client_ip(request)
        if not verify_turnstile(data.get('turnstile_token'), ip):
            return Response({'detail': _('Verification failed. Please try again.'), 'code': 'captcha'},
                            status=status.HTTP_400_BAD_REQUEST)

        message = ContactMessage.objects.create(
            name=data['name'],
            email=data['email'],
            phone=data.get('phone', ''),
            company_name=data.get('company_name', ''),
            message=data['message'],
            services=dict(data.get('services') or default_contact_services()),
            language=(get_language() or '')[:5],
            ip=ip,
            user_agent=get_user_agent(request),
        )
        _notify_new_message(message)
        return Response({'detail': _('Your message has been sent.')}, status=status.HTTP_201_CREATED)


def _notify_new_message(message):
    from django.conf import settings

    from apps.accounts.models import User

    recipients = list(settings.CONTACT_NOTIFY_EMAILS) or list(
        User.objects.filter(is_active=True, role__in=[User.Role.ADMIN, User.Role.CONTENT_MANAGER])
        .values_list('email', flat=True)
    )
    services = ', '.join(str(label) for key, label in CONTACT_SERVICES.items() if message.services.get(key)) or '-'
    body = (
        f'New message from the website contact form\n\n'
        f'Name: {message.name}\nEmail: {message.email}\nPhone: {message.phone}\n'
        f'Company: {message.company_name}\nServices: {services}\n\n{message.message}\n\n'
        f'{settings.DASHBOARD_URL.rstrip("/")}/messages/{message.pk}'
    )
    try:
        send_email_task.delay(f'[RT Marketing] New contact message from {message.name}', body, recipients)
    except Exception:
        pass
