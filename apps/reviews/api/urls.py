from django.urls import path
from rest_framework.routers import SimpleRouter

from .views import BookReviewsView, ReviewViewSet

router = SimpleRouter()
router.register("reviews", ReviewViewSet, basename="review")

urlpatterns = [
    path("books/<int:book_id>/reviews/", BookReviewsView.as_view(), name="book-reviews"),
    *router.urls,
]
