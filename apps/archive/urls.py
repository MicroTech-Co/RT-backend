from rest_framework.routers import SimpleRouter

from .views import AssetViewSet, FolderViewSet, UploadViewSet

router = SimpleRouter()
router.register('folders', FolderViewSet, basename='folder')
router.register('assets', AssetViewSet, basename='asset')
router.register('uploads', UploadViewSet, basename='upload')

urlpatterns = router.urls
