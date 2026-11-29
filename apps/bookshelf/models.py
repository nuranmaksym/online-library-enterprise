from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


def progress_percent_for(status: str, current_page: int, pages) -> int:
    """Процент прочитанного (0–100): «Прочитано» = 100, нет числа страниц = 0. Общая формула для модели и шаблонов."""
    if status == "read":
        return 100
    if not pages:
        return 0
    return min(100, round(current_page * 100 / pages))


class BookshelfItem(models.Model):
    """
    Модуль «Книжная полка»: книга на личной полке пользователя со статусом чтения.

    Связи заданы строками ("books.Book", AUTH_USER_MODEL), как и в модуле рецензий.
    Одна книга на полке пользователя встречается один раз (UniqueConstraint).
    """

    class Status(models.TextChoices):
        WANT_TO_READ = "want_to_read", "Хочу прочитать"
        READING = "reading", "Читаю сейчас"
        READ = "read", "Прочитано"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="bookshelf_items",
        verbose_name="Пользователь",
    )
    book = models.ForeignKey(
        "books.Book",
        on_delete=models.CASCADE,
        related_name="shelf_items",
        verbose_name="Книга",
    )
    status = models.CharField("Статус чтения", max_length=20, choices=Status.choices, default=Status.WANT_TO_READ)
    current_page = models.PositiveIntegerField("Текущая страница", default=0)
    added_at = models.DateTimeField("Добавлена", auto_now_add=True)
    updated_at = models.DateTimeField("Изменена", auto_now=True)

    class Meta:
        verbose_name = "Позиция на полке"
        verbose_name_plural = "Книжная полка"
        ordering = ["-updated_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "book"],
                name="unique_bookshelf_item_per_user_per_book",
            ),
        ]

    @property
    def progress_percent(self) -> int:
        """Прогресс чтения в процентах от числа страниц книги (0–100). «Прочитано» — всегда 100; страниц нет — 0."""
        return progress_percent_for(self.status, self.current_page, self.book.pages)

    def set_progress(self, page: int) -> None:
        """
        Сохраняет текущую страницу (не больше числа страниц книги) и подстраивает статус:
        дошли до конца — «Прочитано»; начали (или перечитываем) — «Читаю сейчас».
        """
        pages = self.book.pages
        page = max(0, int(page))
        if pages:
            page = min(page, pages)
        self.current_page = page
        if pages and page >= pages:
            self.status = self.Status.READ
        elif page > 0 or self.status == self.Status.READ:
            self.status = self.Status.READING
        self.save()

    def clean(self):
        super().clean()
        pages = self.book.pages if self.book_id else None
        if pages and self.current_page > pages:
            raise ValidationError({"current_page": f"В книге всего {pages} стр."})

    def save(self, *args, **kwargs):
        # Прочитанная книга прочитана целиком
        if self.status == self.Status.READ and self.book.pages and self.current_page != self.book.pages:
            self.current_page = self.book.pages
            if kwargs.get("update_fields") is not None:  # update_or_create сохраняет только изменённые поля
                kwargs["update_fields"] = {*kwargs["update_fields"], "current_page"}
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.user} · {self.book} · {self.get_status_display()}"
