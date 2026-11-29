from django.urls import path
from rest_framework.routers import SimpleRouter

from .views import AuthorViewSet, BookQuoteDetailView, BookQuotesView, BookViewSet

router = SimpleRouter()
router.register("books", BookViewSet, basename="book")
router.register("authors", AuthorViewSet, basename="author")

urlpatterns = [
    path("books/<int:book_id>/quotes/", BookQuotesView.as_view(), name="book-quotes"),
    path("quotes/<int:pk>/", BookQuoteDetailView.as_view(), name="quote-detail"),
    *router.urls,
]
