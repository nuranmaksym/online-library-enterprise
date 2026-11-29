import logging

from django.db import IntegrityError, transaction
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import generics, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.books.api.filters import NullsLastOrderingFilter
from apps.books.models import Book

from ..models import Review
from .permissions import ReviewPermission
from .serializers import ReviewSerializer


logger = logging.getLogger(__name__)

class ReviewViewSet(viewsets.ModelViewSet):
    """
    CRUD отзывов.

    Сортировка: ordering=created_at|rating|likes_count (минус — по убыванию).
    POST /api/reviews/<id>/like/ — поставить или снять лайк («полезная рецензия»).
    """

    queryset = Review.objects.select_related("book", "user")
    serializer_class = ReviewSerializer
    permission_classes = [ReviewPermission]
    filter_backends = [DjangoFilterBackend, NullsLastOrderingFilter]
    filterset_fields = ("book", "rating")
    ordering_fields = ("created_at", "rating", "likes_count")
    ordering = ("-created_at", "-pk")  # агрегат в запросе отключает Meta.ordering, порядок задаём явно

    def get_queryset(self):
        return super().get_queryset().with_likes(self.request.user)

    def perform_create(self, serializer):
        # Вторая линия защиты: если два запроса пришли одновременно, UniqueConstraint в БД не даст создать дубликат
        try:
            with transaction.atomic():
                review = serializer.save(user=self.request.user)
            logger.info("Новая рецензия id=%s книга=%s пользователь=%s оценка=%s", review.pk, review.book_id, self.request.user.pk, review.rating)
        except IntegrityError:
            logger.warning("Повторная рецензия отклонена: книга=%s пользователь=%s", serializer.validated_data.get("book"), self.request.user.pk)
            raise ValidationError("Вы уже оставили отзыв на эту книгу.")

    @action(detail=True, methods=["post"], url_path="like", permission_classes=[IsAuthenticated])
    def like(self, request, pk=None):
        """
        Переключатель: первый запрос ставит лайк, повторный снимает.
        Свою рецензию лайкать нельзя (403). Ответ: {"liked": true|false, "likes_count": N}.
        """
        review = self.get_object()
        if review.user_id == request.user.id:
            raise PermissionDenied("Нельзя ставить лайк собственной рецензии.")
        with transaction.atomic():
            liked = not review.likes.filter(pk=request.user.pk).exists()
            if liked:
                review.likes.add(request.user)
            else:
                review.likes.remove(request.user)
        return Response({"liked": liked, "likes_count": review.likes.count()})


class BookReviewsView(generics.ListAPIView):
    """Отзывы одной книги: GET /api/books/<book_id>/reviews/. Сортировка: ?ordering=-likes_count (самые полезные первыми)."""

    serializer_class = ReviewSerializer
    filter_backends = [NullsLastOrderingFilter]
    ordering_fields = ("created_at", "rating", "likes_count")
    ordering = ("-created_at", "-pk")

    def get_queryset(self):
        book_id = self.kwargs["book_id"]
        if not Book.objects.filter(pk=book_id).exists():
            raise NotFound(f"Книга с id={book_id} не найдена.")
        return (
            Review.objects.filter(book_id=book_id)
            .select_related("book", "user")
            .with_likes(self.request.user)
        )
