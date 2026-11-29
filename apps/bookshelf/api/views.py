from django.db.models import Count
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from ..models import BookshelfItem
from .serializers import BookshelfItemSerializer, ProgressSerializer
from ..services import reading_stats


class BookshelfViewSet(viewsets.ModelViewSet):
    """
    «Моя полка»: пользователь видит и меняет только свои записи (чужая запись -> 404).

    POST /api/bookshelf/ {"book": 5, "status": "reading"} — добавить книгу на полку.
    Если книга уже на полке, меняется её статус (ответ 200 вместо 201).
    PATCH /api/bookshelf/<id>/ {"status": "read"} — сменить статус.
    PATCH /api/bookshelf/<id>/progress/ {"current_page": 120} — обновить текущую страницу (статус подстраивается).
    GET /api/bookshelf/summary/ — сколько книг в каждом статусе.
    GET /api/bookshelf/stats/ — аналитика читателя.
    """

    serializer_class = BookshelfItemSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ("status", "book")
    ordering_fields = ("added_at", "updated_at")
    ordering = ("-updated_at", "-pk")

    def get_queryset(self):
        return BookshelfItem.objects.filter(user=self.request.user).select_related("book", "book__author")

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        item, created = BookshelfItem.objects.update_or_create(
            user=request.user,
            book=serializer.validated_data["book"],
            defaults={"status": serializer.validated_data.get("status", BookshelfItem.Status.WANT_TO_READ)},
        )
        item = self.get_queryset().get(pk=item.pk)
        data = self.get_serializer(item).data
        return Response(data, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)

    @action(detail=False, methods=["get"], url_path="summary")
    def summary(self, request):
        rows = self.get_queryset().order_by().values_list("status").annotate(total=Count("id"))
        counts = dict(rows)
        result = {value: counts.get(value, 0) for value in BookshelfItem.Status.values}
        result["total"] = sum(result.values())
        return Response(result)

    @action(detail=True, methods=["patch", "post"], url_path="progress")
    def progress(self, request, pk=None):
        """Трекер чтения: страница не больше числа страниц книги; на последней странице книга становится «Прочитано»."""
        item = self.get_object()
        serializer = ProgressSerializer(data=request.data, context={"item": item})
        serializer.is_valid(raise_exception=True)
        item.set_progress(serializer.validated_data["current_page"])
        return Response(self.get_serializer(item).data)

    @action(detail=False, methods=["get"], url_path="stats")
    def stats(self, request):
        return Response(reading_stats(request.user))
