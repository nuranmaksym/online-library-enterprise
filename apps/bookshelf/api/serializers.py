from rest_framework import serializers

from apps.books.api.serializers import CoverUrlMixin
from apps.books.models import Book

from ..models import BookshelfItem


class ShelfBookSerializer(CoverUrlMixin, serializers.ModelSerializer):
    """Краткие данные книги внутри записи полки."""

    author_name = serializers.CharField(source="author.full_name", read_only=True)
    cover_url = serializers.SerializerMethodField()

    class Meta:
        model = Book
        fields = ("id", "title", "author_name", "language", "genre", "pages", "cover", "cover_url")


class BookshelfItemSerializer(serializers.ModelSerializer):
    """book — id для записи, book_detail — вложенные данные для чтения. Владелец (user) берётся из токена."""

    book_detail = ShelfBookSerializer(source="book", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    progress_percent = serializers.IntegerField(read_only=True)

    class Meta:
        model = BookshelfItem
        fields = (
            "id", "book", "book_detail", "status", "status_display", "current_page", "progress_percent",
            "added_at", "updated_at",
        )
        # Текущая страница меняется только через PATCH /api/bookshelf/<id>/progress/
        read_only_fields = ("id", "current_page", "added_at", "updated_at")
        validators = []  # уникальность пары (пользователь, книга) обрабатывается во ViewSet (upsert)

    def validate_book(self, value):
        if self.instance is not None and value.pk != self.instance.book_id:
            raise serializers.ValidationError(
                "Книгу в записи изменить нельзя: удалите запись и добавьте нужную книгу заново."
            )
        return value


class ProgressSerializer(serializers.Serializer):
    """Тело запроса PATCH /api/bookshelf/<id>/progress/: {"current_page": 120}."""

    current_page = serializers.IntegerField(
        min_value=0,
        error_messages={
            "required": "Укажите текущую страницу.",
            "invalid": "Страница должна быть целым числом.",
            "min_value": "Страница не может быть отрицательной.",
        },
    )

    def validate_current_page(self, value):
        pages = self.context["item"].book.pages
        if pages and value > pages:
            raise serializers.ValidationError(f"В книге всего {pages} стр.")
        return value
