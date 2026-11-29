from rest_framework import serializers

from ..models import Review

RATING_ERROR = "Оценка должна быть от 1 до 5."


class ReviewSerializer(serializers.ModelSerializer):
    # Владелец отзыва задаётся сервером из токена или сессии, клиент его передать не может
    user = serializers.CharField(source="user.username", read_only=True)
    book_title = serializers.CharField(source="book.title", read_only=True)
    likes_count = serializers.SerializerMethodField()
    liked_by_me = serializers.SerializerMethodField()

    class Meta:
        model = Review
        fields = ("id", "book", "book_title", "user", "rating", "text", "likes_count", "liked_by_me", "created_at")
        read_only_fields = ("id", "created_at")
        extra_kwargs = {
            "rating": {
                "min_value": 1,
                "max_value": 5,
                "error_messages": {
                    "min_value": RATING_ERROR,
                    "max_value": RATING_ERROR,
                    "invalid": "Оценка должна быть целым числом от 1 до 5.",
                    "required": "Поставьте оценку от 1 до 5.",
                    "null": "Поставьте оценку от 1 до 5.",
                },
            },
            "text": {
                "min_length": 10,
                "max_length": 2000,
                "error_messages": {
                    "min_length": "Отзыв слишком короткий: напишите хотя бы 10 символов.",
                    "max_length": "Отзыв слишком длинный: не более 2000 символов.",
                    "blank": "Напишите текст отзыва.",
                    "required": "Напишите текст отзыва.",
                },
            },
        }
        validators = []  # уникальность пары (книга, пользователь) проверяется в validate()

    def get_likes_count(self, obj):
        # В списках значение приходит из аннотации with_likes(); после create/update считаем отдельным запросом
        value = getattr(obj, "likes_count", None)
        return value if value is not None else obj.likes.count()

    def get_liked_by_me(self, obj):
        value = getattr(obj, "liked_by_me", None)
        if value is not None:
            return bool(value)
        user = getattr(self.context.get("request"), "user", None)
        return bool(user and user.is_authenticated and obj.likes.filter(pk=user.pk).exists())

    def validate_rating(self, value):
        if not 1 <= value <= 5:
            raise serializers.ValidationError(RATING_ERROR)
        return value

    def validate(self, attrs):
        request = self.context.get("request")
        book = attrs.get("book", getattr(self.instance, "book", None))
        user = self.instance.user if self.instance is not None else getattr(request, "user", None)
        duplicates = Review.objects.filter(book=book, user=user)
        if self.instance is not None:
            duplicates = duplicates.exclude(pk=self.instance.pk)
        if duplicates.exists():
            raise serializers.ValidationError("Вы уже оставили отзыв на эту книгу.")
        return attrs
