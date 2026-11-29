"""
Демо-данные: авторы, книги на трёх языках, пользователи, отзывы, лайки рецензий и книжные полки.

    python manage.py seed_demo
    python manage.py seed_demo --password "MyDemoPass1!"
    python manage.py seed_demo --no-covers          # без генерации обложек
    python manage.py seed_demo --regenerate-covers  # перерисовать обложки заново

Команда идемпотентна: повторный запуск не создаёт дубликатов. Книги и авторы, созданные версией
недели 13 (без языка, жанра и страниц), обновляются: ISBN строится по номеру в списке.
Статусы на полках, которые пользователь поменял, повторный запуск не сбрасывает.
Обложки 600×900 рисует Pillow (apps/books/covers.py) в media/covers/<isbn>.png; загруженные вручную обложки не трогаются.
Также создаются цитаты (BookQuote) для 15 книг и текущие страницы у книг со статусом «Читаю сейчас».
Пароль демо-пользователей нужен только для локальной разработки.
"""
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction

from apps.books.covers import cover_relative_name, generate_cover, save_cover
from apps.books.models import Author, Book, BookQuote
from apps.bookshelf.models import BookshelfItem
from apps.reviews.models import Review

from ._demo_data import AUTHORS, BOOKS, LIBRARIAN, LIKES, READERS, REVIEWS, SHELVES
from ._demo_quotes import QUOTES, READING_PROGRESS


class Command(BaseCommand):
    help = "Создаёт демо-данные для онлайн-библиотеки (идемпотентно)."

    def add_arguments(self, parser):
        parser.add_argument("--password", default="Demo12345!", help="Пароль демо-пользователей (только для разработки).")
        parser.add_argument("--no-covers", action="store_true", help="Не создавать обложки.")
        parser.add_argument("--regenerate-covers", action="store_true", help="Перерисовать обложки, даже если файлы уже есть.")

    @staticmethod
    def ensure_cover(book, number, author, force):
        """Рисует обложку в MEDIA_ROOT/covers/<isbn>.png и привязывает к book.cover. Возвращает True, если файл создан."""
        relative = cover_relative_name(book.isbn)
        target = Path(settings.MEDIA_ROOT) / relative
        if book.cover and book.cover.name != relative:
            return False  # обложка загружена вручную: не перезаписываем
        created = False
        if force or not target.exists():
            image = generate_cover(
                book.title, author.full_name, seed=number, label=book.get_genre_display() if book.genre else ""
            )
            save_cover(image, target)
            created = True
        if book.cover.name != relative:
            Book.objects.filter(pk=book.pk).update(cover=relative)
            book.cover.name = relative
        return created

    @transaction.atomic
    def handle(self, *args, **options):
        User = get_user_model()
        password = options["password"]

        authors = {}
        for first, last, country, birth_year, birth_date, bio in AUTHORS:
            author, _ = Author.objects.update_or_create(
                first_name=first,
                last_name=last,
                defaults={"country": country, "birth_year": birth_year, "birth_date": birth_date, "biography": bio},
            )
            authors[last] = author

        books = {}
        covers_created = 0
        for number, (last, title, year, language, genre, age_rating, pages, publisher, description) in enumerate(BOOKS, start=1):
            book, _ = Book.objects.update_or_create(
                isbn=f"97800000{number:05d}",  # условный демо-ISBN из 13 цифр
                defaults={
                    "title": title,
                    "author": authors[last],
                    "published_year": year,
                    "language": language,
                    "genre": genre,
                    "age_rating": age_rating,
                    "pages": pages,
                    "publisher": publisher,
                    "description": description,
                },
            )
            books[title] = book
            if not options["no_covers"]:
                covers_created += self.ensure_cover(book, number, authors[last], options["regenerate_covers"])

        # Роль задаётся флагом is_staff: библиотекарь = True, читатели = False
        users = {}
        for username, email in [*READERS, LIBRARIAN]:
            user, created = User.objects.get_or_create(username=username, defaults={"email": email})
            if created:
                user.set_password(password)
            user.is_staff = username == LIBRARIAN[0]
            user.save()
            users[username] = user

        for username, title, rating, text in REVIEWS:
            Review.objects.get_or_create(
                user=users[username], book=books[title], defaults={"rating": rating, "text": text}
            )
            # Кто написал рецензию, тот книгу прочитал
            BookshelfItem.objects.get_or_create(
                user=users[username], book=books[title], defaults={"status": BookshelfItem.Status.READ}
            )

        for liker, author_name, title in LIKES:
            review = Review.objects.get(user=users[author_name], book=books[title])
            review.likes.add(users[liker])

        for username, title, status in SHELVES:
            BookshelfItem.objects.get_or_create(
                user=users[username], book=books[title], defaults={"status": status}
            )

        for username, title, page in READING_PROGRESS:
            item = BookshelfItem.objects.get(user=users[username], book=books[title])
            if item.status == BookshelfItem.Status.READING and item.current_page == 0:  # прогресс пользователя не затираем
                item.set_progress(page)

        for username, title, page, text in QUOTES:
            BookQuote.objects.get_or_create(user=users[username], book=books[title], text=text, defaults={"page": page})

        self.stdout.write(self.style.SUCCESS(
            f"Готово: авторов {Author.objects.count()}, книг {Book.objects.count()}, "
            f"пользователей {User.objects.count()}, отзывов {Review.objects.count()}, "
            f"лайков {Review.likes.through.objects.count()}, записей на полках {BookshelfItem.objects.count()}, "
            f"цитат {BookQuote.objects.count()}, новых обложек {covers_created}."
        ))
        readers = ", ".join(username for username, _ in READERS)
        self.stdout.write(f"Читатели: {readers}. Библиотекарь: {LIBRARIAN[0]}. Пароль: {password}")
