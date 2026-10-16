from django.urls import path
from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter()
router.register('services', views.ServiceViewSet, basename='service')
router.register('team', views.TeamMemberViewSet, basename='team-member')
router.register('testimonials', views.TestimonialViewSet, basename='testimonial')
router.register('blog/categories', views.BlogCategoryViewSet, basename='blog-category')
router.register('blog/posts', views.BlogPostViewSet, basename='blog-post')
router.register('messages', views.ContactMessageViewSet, basename='contact-message')

urlpatterns = [
    path('site-settings/', views.SiteSettingsView.as_view(), name='site-settings'),
    path('content/images/', views.ContentImageUploadView.as_view(), name='content-image-upload'),
    *router.urls,
]
