from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """
    Модуль «Пользователи».

    Из AbstractUser приходят: id, username (логин), password (хеш),
    first_name, last_name, is_staff, is_active, date_joined.
    """

    email = models.EmailField("Email", unique=True)

    class Meta:
        verbose_name = "Пользователь"
        verbose_name_plural = "Пользователи"
        ordering = ["username"]

    @property
    def is_librarian(self) -> bool:
        """Роль «Библиотекарь» = активный пользователь с флагом is_staff."""
        return self.is_active and self.is_staff

    @property
    def role_label(self) -> str:
        if self.is_superuser:
            return "Администратор"
        return "Библиотекарь" if self.is_staff else "Читатель"

    def reading_stats(self) -> dict:
        """Аналитика читателя: прочитано книг и страниц, средний прогресс, любимый жанр (см. apps.bookshelf.services)."""
        from apps.bookshelf.services import reading_stats  # локальный импорт: модули связаны слабо

        return reading_stats(self)

    def __str__(self) -> str:
        return self.username
