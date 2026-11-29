from django.db.models import Avg, Count
from rest_framework import serializers

from ..models import Author, Book, BookQuote
from ..validators import BIRTH_YEAR_MISMATCH, validate_isbn13, validate_published_year


class CoverUrlMixin:
    """cover_url: готовая ссылка на обложку (файл или Open Library); локальные пути превращаются в абсолютные."""

    def get_cover_url(self, obj):
        url = obj.get_cover_url()
        request = self.context.get("request")
        if request is not None and url.startswith("/"):
            return request.build_absolute_uri(url)
        return url


class AuthorShortSerializer(serializers.ModelSerializer):
    """Краткие данные автора для вложенного отображения внутри книги."""

    full_name = serializers.CharField(read_only=True)

    class Meta:
        model = Author
        fields = ("id", "full_name", "country")


class AuthorSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(read_only=True)
    books_count = serializers.IntegerField(read_only=True)  # аннотируется во ViewSet

    class Meta:
        model = Author
        fields = (
            "id", "first_name", "last_name", "full_name", "country", "birth_year",
            "birth_date", "biography", "books_count", "created_at",
        )
        read_only_fields = ("id", "created_at")

    def validate(self, attrs):
        """Год рождения не противоречит дате рождения; если указана только дата, год подставляется."""
        birth_date = attrs.get("birth_date", getattr(self.instance, "birth_date", None))
        birth_year = attrs.get("birth_year", getattr(self.instance, "birth_year", None))
        if birth_date is not None:
            if birth_year is None:
                attrs["birth_year"] = birth_date.year
            elif birth_year != birth_date.year:
                raise serializers.ValidationError({"birth_year": [BIRTH_YEAR_MISMATCH]})
        return attrs

    def to_representation(self, instance):
        # books_count аннотируется только в списке и карточке; после создания автора книг ещё нет
        if not hasattr(instance, "books_count"):
            instance.books_count = instance.books.count() if instance.pk else 0
        return super().to_representation(instance)


class BookSerializer(CoverUrlMixin, serializers.ModelSerializer):
    # author — id для записи, author_detail — вложенные данные для чтения
    author_detail = AuthorShortSerializer(source="author", read_only=True)
    language_display = serializers.CharField(source="get_language_display", read_only=True)
    genre_display = serializers.CharField(source="get_genre_display", read_only=True)
    avg_rating = serializers.SerializerMethodField()
    reviews_count = serializers.SerializerMethodField()
    cover_url = serializers.SerializerMethodField()

    class Meta:
        model = Book
        fields = (
            "id", "title", "author", "author_detail", "isbn", "published_year", "description",
            "language", "language_display", "genre", "genre_display", "pages", "publisher",
            "age_rating", "avg_rating", "reviews_count", "cover", "cover_url", "created_at",
        )
        read_only_fields = ("id", "created_at")

    def _rating_stats(self, obj):
        """В списке значения приходят из аннотации with_rating(); после create/update считаем отдельным запросом."""
        if not hasattr(obj, "avg_rating") or not hasattr(obj, "reviews_count"):
            stats = obj.reviews.aggregate(avg=Avg("rating"), total=Count("id"))
            obj.avg_rating, obj.reviews_count = stats["avg"], stats["total"]
        return obj.avg_rating, obj.reviews_count

    def get_avg_rating(self, obj):
        average, _ = self._rating_stats(obj)
        return round(float(average), 2) if average is not None else None

    def get_reviews_count(self, obj):
        _, total = self._rating_stats(obj)
        return total

    def validate_isbn(self, value):
        isbn = validate_isbn13(value)
        duplicates = Book.objects.filter(isbn=isbn)
        if self.instance is not None:
            duplicates = duplicates.exclude(pk=self.instance.pk)
        if duplicates.exists():
            raise serializers.ValidationError("Книга с таким ISBN уже существует.")
        return isbn

    def validate_published_year(self, value):
        return validate_published_year(value)


class BookQuoteSerializer(serializers.ModelSerializer):
    """Владелец и книга задаются сервером (из токена и адреса), клиент их передать не может."""

    user = serializers.CharField(source="user.username", read_only=True)
    book_title = serializers.CharField(source="book.title", read_only=True)

    class Meta:
        model = BookQuote
        fields = ("id", "book", "book_title", "user", "text", "page", "created_at")
        read_only_fields = ("id", "book", "created_at")
        extra_kwargs = {
            "text": {
                "max_length": 1000,
                "error_messages": {
                    "blank": "Введите текст цитаты.",
                    "required": "Введите текст цитаты.",
                    "max_length": "Цитата слишком длинная: не более 1000 символов.",
                },
            },
            "page": {
                "min_value": 1,
                "error_messages": {
                    "min_value": "Номер страницы должен быть не меньше 1.",
                    "invalid": "Номер страницы должен быть целым числом.",
                },
            },
        }

    def validate_text(self, value):
        value = value.strip()
        if len(value) < 3:
            raise serializers.ValidationError("Цитата слишком короткая: хотя бы 3 символа.")
        return value

    def validate_page(self, value):
        book = self.context.get("book") or getattr(self.instance, "book", None)
        if value is not None and book is not None and book.pages and value > book.pages:
            raise serializers.ValidationError(f"В книге всего {book.pages} стр.")
        return value
