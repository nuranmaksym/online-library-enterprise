from rest_framework.routers import SimpleRouter

from .views import BookshelfViewSet

router = SimpleRouter()
router.register("bookshelf", BookshelfViewSet, basename="bookshelf")

urlpatterns = router.urls
