from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import BooleanField, Count, Exists, OuterRef, Value


class ReviewQuerySet(models.QuerySet):
    def with_likes(self, user=None):
        """Добавляет likes_count и liked_by_me (лайкнул ли рецензию переданный пользователь)."""
        queryset = self.annotate(likes_count=Count("likes", distinct=True))
        if user is not None and user.is_authenticated:
            through = self.model.likes.through
            liked = through.objects.filter(review_id=OuterRef("pk"), user_id=user.pk)
            return queryset.annotate(liked_by_me=Exists(liked))
        return queryset.annotate(liked_by_me=Value(False, output_field=BooleanField()))


class Review(models.Model):
    """
    Модуль «Взаимодействие»: рецензия пользователя на книгу.

    Связи заданы строками ("books.Book", AUTH_USER_MODEL), чтобы приложение
    не импортировало модели соседних модулей напрямую.
    """

    book = models.ForeignKey(
        "books.Book",
        on_delete=models.CASCADE,
        related_name="reviews",
        verbose_name="Книга",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="reviews",
        verbose_name="Пользователь",
    )
    text = models.TextField("Текст отзыва")
    rating = models.PositiveSmallIntegerField(
        "Оценка",
        validators=[MinValueValidator(1), MaxValueValidator(5)],
    )
    created_at = models.DateTimeField("Дата", auto_now_add=True)
    likes = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        related_name="liked_reviews",
        blank=True,
        verbose_name="Лайки",
        help_text="Пользователи, которым рецензия показалась полезной.",
    )

    objects = ReviewQuerySet.as_manager()

    class Meta:
        verbose_name = "Рецензия"
        verbose_name_plural = "Рецензии"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["book", "user"],
                name="unique_review_per_user_per_book",
            ),
        ]

    def get_absolute_url(self) -> str:
        return self.book.get_absolute_url()

    def __str__(self) -> str:
        return f"{self.user} → {self.book} ({self.rating}/5)"
