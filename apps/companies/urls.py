from rest_framework.routers import SimpleRouter

from .views import CompanyAccessViewSet, CompanyViewSet

router = SimpleRouter()
router.register('companies', CompanyViewSet, basename='company')
router.register('company-access', CompanyAccessViewSet, basename='company-access')

urlpatterns = router.urls
