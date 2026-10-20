from django.urls import path
from rest_framework.routers import SimpleRouter

from . import public_views as views

router = SimpleRouter()
router.register('services', views.PublicServiceViewSet, basename='public-service')
router.register('works', views.PublicWorkViewSet, basename='public-work')
router.register('blog/posts', views.PublicBlogPostViewSet, basename='public-blog-post')

urlpatterns = [
    path('site-settings/', views.PublicSiteSettingsView.as_view(), name='public-site-settings'),
    path('home/', views.PublicHomeView.as_view(), name='public-home'),
    path('clients/', views.PublicClientsView.as_view(), name='public-clients'),
    path('testimonials/', views.PublicTestimonialListView.as_view(), name='public-testimonials'),
    path('team/', views.PublicTeamView.as_view(), name='public-team'),
    path('blog/categories/', views.PublicBlogCategoryView.as_view(), name='public-blog-categories'),
    path('sitemap/', views.PublicSitemapView.as_view(), name='public-sitemap'),
    path('contact/', views.PublicContactView.as_view(), name='public-contact'),
    *router.urls,
]
