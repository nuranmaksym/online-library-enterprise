import re

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Avg, Count, Q
from django.urls import reverse

from .validators import BIRTH_YEAR_MISMATCH, validate_birth_year

OPEN_LIBRARY_COVER_URL = "https://covers.openlibrary.org/b/isbn/{isbn}-L.jpg?default=false"


class Author(models.Model):
    """Модуль «Книги»: автор."""

    first_name = models.CharField("Имя", max_length=100)
    last_name = models.CharField("Фамилия", max_length=100)
    biography = models.TextField("Биография", blank=True)
    birth_date = models.DateField("Дата рождения", null=True, blank=True)
    country = models.CharField("Страна", max_length=100, blank=True)
    birth_year = models.PositiveSmallIntegerField(
        "Год рождения",
        null=True,
        blank=True,
        validators=[validate_birth_year],
    )
    created_at = models.DateTimeField("Создан", auto_now_add=True)

    class Meta:
        verbose_name = "Автор"
        verbose_name_plural = "Авторы"
        ordering = ["last_name", "first_name"]

    def clean(self):
        """Год рождения не должен противоречить дате рождения; если указана только дата, год подставляется."""
        super().clean()
        if self.birth_date is None:
            return
        if self.birth_year is None:
            self.birth_year = self.birth_date.year
        elif self.birth_year != self.birth_date.year:
            raise ValidationError({"birth_year": BIRTH_YEAR_MISMATCH})

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}"

    def get_absolute_url(self) -> str:
        return reverse("books:author_detail", kwargs={"pk": self.pk})

    def __str__(self) -> str:
        return self.full_name


class BookQuerySet(models.QuerySet):
    def with_rating(self):
        """Добавляет средний рейтинг и число отзывов (через обратную связь `reviews`)."""
        return self.annotate(avg_rating=Avg("reviews__rating"), reviews_count=Count("reviews"))


class Book(models.Model):
    """Модуль «Книги»: книга."""

    class Language(models.TextChoices):
        RUSSIAN = "ru", "Русский"
        KAZAKH = "kk", "Қазақша"
        ENGLISH = "en", "English"

    class Genre(models.TextChoices):
        CLASSIC = "classic", "Классика"
        FANTASY = "fantasy", "Фантастика"
        POPULAR_SCIENCE = "popular_science", "Научпоп"
        PROGRAMMING = "programming", "Программирование и IT"
        HISTORY = "history", "История"
        PSYCHOLOGY = "psychology", "Психология"

    class AgeRating(models.TextChoices):
        AGE_0 = "0+", "0+"
        AGE_6 = "6+", "6+"
        AGE_12 = "12+", "12+"
        AGE_16 = "16+", "16+"
        AGE_18 = "18+", "18+"

    title = models.CharField("Название", max_length=255)
    author = models.ForeignKey(
        Author,
        on_delete=models.PROTECT,  # нельзя удалить автора, у которого есть книги
        related_name="books",
        verbose_name="Автор",
    )
    description = models.TextField("Описание", blank=True)
    isbn = models.CharField(
        "ISBN",
        max_length=17,
        unique=True,
        help_text="10 или 13 цифр, дефисы допускаются",
    )
    published_year = models.PositiveSmallIntegerField("Год издания")
    cover = models.ImageField("Обложка", upload_to="covers/", blank=True)
    language = models.CharField("Язык", max_length=2, choices=Language.choices, default=Language.RUSSIAN)
    genre = models.CharField("Жанр", max_length=20, choices=Genre.choices, blank=True, default="")
    pages = models.PositiveIntegerField(
        "Страниц",
        null=True,
        blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(10000)],
    )
    publisher = models.CharField("Издательство", max_length=150, blank=True)
    age_rating = models.CharField(
        "Возрастное ограничение",
        max_length=3,
        choices=AgeRating.choices,
        default=AgeRating.AGE_0,
    )
    created_at = models.DateTimeField("Добавлена", auto_now_add=True)

    objects = BookQuerySet.as_manager()

    class Meta:
        verbose_name = "Книга"
        verbose_name_plural = "Книги"
        ordering = ["title"]

    @property
    def cover_tone(self) -> int:
        """Номер цветовой схемы для обложки-заглушки (0–5)."""
        return (self.pk or 0) % 6

    def similar_books(self, limit: int = 4) -> list:
        """
        Похожие книги для блока на странице книги: тот же автор (3 балла) или тот же жанр (2 балла),
        совпадение языка добавляет ещё 1 балл. Книги без общего автора и жанра не попадают в выдачу.
        При равных баллах выше стоят книги с лучшей оценкой и большим числом отзывов.
        """
        match = Q(author_id=self.author_id)
        if self.genre:
            match |= Q(genre=self.genre)
        candidates = Book.objects.exclude(pk=self.pk).filter(match).select_related("author").with_rating()

        def score(book) -> int:
            points = 3 if book.author_id == self.author_id else 0
            points += 2 if self.genre and book.genre == self.genre else 0
            return points + (1 if book.language == self.language else 0)

        ranked = sorted(
            candidates.order_by("title", "pk"),
            key=lambda book: (-score(book), -(book.avg_rating or 0), -book.reviews_count),
        )
        return ranked[:limit]

    def get_cover_url(self) -> str:
        """
        Адрес обложки: загруженный/сгенерированный файл, а если его нет — обложка из Open Library по ISBN.
        Open Library с ?default=false отвечает 404, когда обложки нет, поэтому в шаблоне стоит запасной вариант (onerror).
        """
        if self.cover:
            try:
                return self.cover.url
            except ValueError:  # поле заполнено, но файла нет
                pass
        isbn = re.sub(r"[^0-9Xx]", "", self.isbn or "")
        return OPEN_LIBRARY_COVER_URL.format(isbn=isbn) if isbn else ""

    def get_absolute_url(self) -> str:
        return reverse("books:book_detail", kwargs={"pk": self.pk})

    def __str__(self) -> str:
        return self.title


class BookQuote(models.Model):
    """Модуль «Книги»: цитата из книги, которую сохранил пользователь."""

    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name="quotes", verbose_name="Книга")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="book_quotes",
        verbose_name="Пользователь",
    )
    text = models.TextField("Текст цитаты")
    page = models.PositiveIntegerField("Страница", null=True, blank=True, validators=[MinValueValidator(1)])
    created_at = models.DateTimeField("Создана", auto_now_add=True)

    class Meta:
        verbose_name = "Цитата"
        verbose_name_plural = "Цитаты"
        ordering = ["-created_at", "-pk"]

    def clean(self):
        super().clean()
        pages = self.book.pages if self.book_id else None
        if pages and self.page and self.page > pages:
            raise ValidationError({"page": f"В книге всего {pages} стр."})

    def __str__(self) -> str:
        return f"«{self.text[:40]}» · {self.book}"
