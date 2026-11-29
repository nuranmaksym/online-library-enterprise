from django.db.models import Count, ProtectedError
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import generics, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import APIException, NotFound
from rest_framework.response import Response

from ..models import Author, Book, BookQuote
from apps.users.permissions import IsLibrarianOrReadOnly

from .permissions import QuotePermission
from .filters import BookFilter, CaseInsensitiveSearchFilter, NullsLastOrderingFilter
from .serializers import AuthorSerializer, BookQuoteSerializer, BookSerializer


class AuthorHasBooks(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_detail = "Нельзя удалить автора, пока у него есть книги."
    default_code = "conflict"


class BookViewSet(viewsets.ModelViewSet):
    """
    CRUD книг: list, create, retrieve, update, partial_update, destroy.

    Фильтры: author, published_year, year_from, year_to, language, genre, age_rating, pages_from, pages_to.
    Поиск: search. Сортировка: ordering=title|published_year|created_at|pages|avg_rating|reviews_count (минус — по убыванию).
    """

    queryset = Book.objects.select_related("author").with_rating()
    serializer_class = BookSerializer
    permission_classes = [IsLibrarianOrReadOnly]
    filter_backends = [DjangoFilterBackend, CaseInsensitiveSearchFilter, NullsLastOrderingFilter]
    filterset_class = BookFilter
    search_fields = ("title", "description", "publisher", "author__first_name", "author__last_name")
    ordering_fields = ("title", "published_year", "created_at", "pages", "avg_rating", "reviews_count")
    ordering = ("title",)


class AuthorViewSet(viewsets.ModelViewSet):
    """CRUD авторов и маршрут /api/authors/<id>/books/ (книги автора)."""

    queryset = Author.objects.annotate(books_count=Count("books"))
    serializer_class = AuthorSerializer
    permission_classes = [IsLibrarianOrReadOnly]
    filter_backends = [DjangoFilterBackend, CaseInsensitiveSearchFilter, NullsLastOrderingFilter]
    filterset_fields = ("country",)
    search_fields = ("first_name", "last_name", "country")
    ordering_fields = ("last_name", "birth_date", "birth_year", "country", "books_count")
    ordering = ("last_name", "first_name")

    @action(detail=True, methods=["get"], url_path="books")
    def books(self, request, pk=None):
        author = self.get_object()
        books = Book.objects.filter(author=author).select_related("author").with_rating().order_by("title", "pk")
        page = self.paginate_queryset(books)
        context = self.get_serializer_context()
        if page is not None:
            return self.get_paginated_response(BookSerializer(page, many=True, context=context).data)
        return Response(BookSerializer(books, many=True, context=context).data)

    def destroy(self, request, *args, **kwargs):
        author = self.get_object()
        try:
            author.delete()
        except ProtectedError:
            raise AuthorHasBooks()
        return Response(status=status.HTTP_204_NO_CONTENT)


class BookQuotesView(generics.ListCreateAPIView):
    """
    Цитаты книги: GET /api/books/<book_id>/quotes/ (всем), POST (только вошедшим).
    Сортировка: ?ordering=created_at|page (минус — по убыванию). Страница не может быть больше числа страниц книги.
    """

    serializer_class = BookQuoteSerializer
    permission_classes = [QuotePermission]
    filter_backends = [NullsLastOrderingFilter]
    ordering_fields = ("created_at", "page")
    ordering = ("-created_at", "-pk")

    def get_book(self):
        if not hasattr(self, "_book"):
            try:
                self._book = Book.objects.get(pk=self.kwargs["book_id"])
            except Book.DoesNotExist:
                raise NotFound(f"Книга с id={self.kwargs['book_id']} не найдена.")
        return self._book

    def get_queryset(self):
        return BookQuote.objects.filter(book=self.get_book()).select_related("book", "user")

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["book"] = self.get_book()
        return context

    def perform_create(self, serializer):
        serializer.save(book=self.get_book(), user=self.request.user)


class BookQuoteDetailView(generics.RetrieveUpdateDestroyAPIView):
    """GET, PUT, PATCH, DELETE /api/quotes/<id>/: менять может автор, удалять — автор или библиотекарь."""

    queryset = BookQuote.objects.select_related("book", "user")
    serializer_class = BookQuoteSerializer
    permission_classes = [QuotePermission]
