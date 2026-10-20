"""URL configuration for the RT Marketing project."""

from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from apps.core.views import DashboardSummaryView, HealthView

api_v1 = [
    path('auth/', include('apps.accounts.auth_urls')),
    path('public/', include('apps.content.public_urls')),
    path('dashboard/summary/', DashboardSummaryView.as_view(), name='dashboard-summary'),
    path('', include('apps.accounts.urls')),
    path('', include('apps.companies.urls')),
    path('', include('apps.archive.urls')),
    path('', include('apps.portfolio.urls')),
    path('', include('apps.content.urls')),
    path('', include('apps.audit.urls')),
]

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/health/', HealthView.as_view(), name='health'),
    path('api/v1/', include(api_v1)),

    # API docs
    path('api/schema/', SpectacularAPIView.as_view(), name='schema'),
    path('api/docs/', SpectacularSwaggerView.as_view(url_name='schema'), name='swagger-ui'),
]
