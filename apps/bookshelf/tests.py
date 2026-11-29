from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APITestCase

from apps.books.models import Author, Book

from .models import BookshelfItem

User = get_user_model()
PASSWORD = "StrongPass123!"


def make_user(username, staff=False):
    return User.objects.create_user(
        username=username, email=f"{username}@example.com", password=PASSWORD, is_staff=staff
    )


def make_books(count=3):
    author = Author.objects.create(first_name="Лев", last_name="Толстой")
    return [
        Book.objects.create(title=f"Книга {n}", author=author, isbn=f"97800004000{n:02d}", published_year=2000)
        for n in range(1, count + 1)
    ]


class BookshelfApiTests(APITestCase):
    def setUp(self):
        self.reader = make_user("reader")
        self.other = make_user("other")
        self.books = make_books()
        self.list_url = reverse("bookshelf-list")
        self.client.force_authenticate(self.reader)

    # --- добавление и смена статуса ---
    def test_add_book_to_shelf_with_status(self):
        response = self.client.post(self.list_url, {"book": self.books[0].pk, "status": "reading"}, format="json")
        self.assertEqual(response.status_code, 201)
        data = response.json()
        self.assertEqual((data["status"], data["status_display"]), ("reading", "Читаю сейчас"))
        self.assertEqual(data["book_detail"]["title"], "Книга 1")
        self.assertEqual(data["book_detail"]["author_name"], "Лев Толстой")
        self.assertTrue(BookshelfItem.objects.filter(user=self.reader, book=self.books[0]).exists())

    def test_default_status_is_want_to_read(self):
        response = self.client.post(self.list_url, {"book": self.books[0].pk}, format="json")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["status"], "want_to_read")

    def test_posting_same_book_again_changes_status_instead_of_duplicating(self):
        self.client.post(self.list_url, {"book": self.books[0].pk, "status": "want_to_read"}, format="json")
        response = self.client.post(self.list_url, {"book": self.books[0].pk, "status": "read"}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "read")
        self.assertEqual(BookshelfItem.objects.filter(user=self.reader).count(), 1)

    def test_patch_changes_status(self):
        item = BookshelfItem.objects.create(user=self.reader, book=self.books[0])
        url = reverse("bookshelf-detail", args=[item.pk])
        response = self.client.patch(url, {"status": "reading"}, format="json")
        self.assertEqual(response.status_code, 200)
        item.refresh_from_db()
        self.assertEqual(item.status, BookshelfItem.Status.READING)

    def test_book_in_existing_item_cannot_be_changed(self):
        item = BookshelfItem.objects.create(user=self.reader, book=self.books[0])
        url = reverse("bookshelf-detail", args=[item.pk])
        response = self.client.patch(url, {"book": self.books[1].pk}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("book", response.json()["error"]["fields"])

    # --- валидация ---
    def test_invalid_status_is_rejected(self):
        response = self.client.post(self.list_url, {"book": self.books[0].pk, "status": "finished"}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"]["code"], "validation_error")
        self.assertIn("status", response.json()["error"]["fields"])

    def test_unknown_book_is_rejected(self):
        response = self.client.post(self.list_url, {"book": 9999, "status": "read"}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("book", response.json()["error"]["fields"])

    def test_book_is_required(self):
        response = self.client.post(self.list_url, {"status": "read"}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("book", response.json()["error"]["fields"])

    def test_owner_cannot_be_set_through_request(self):
        response = self.client.post(
            self.list_url, {"book": self.books[0].pk, "user": self.other.pk}, format="json"
        )
        self.assertEqual(response.status_code, 201)
        self.assertTrue(BookshelfItem.objects.filter(user=self.reader, book=self.books[0]).exists())
        self.assertFalse(BookshelfItem.objects.filter(user=self.other).exists())

    # --- доступ ---
    def test_anonymous_gets_401(self):
        self.client.force_authenticate(None)
        for response in (self.client.get(self.list_url), self.client.post(self.list_url, {"book": 1}, format="json")):
            self.assertEqual(response.status_code, 401)
            self.assertEqual(response.json()["error"]["code"], "not_authenticated")

    def test_user_sees_only_own_items(self):
        BookshelfItem.objects.create(user=self.reader, book=self.books[0])
        BookshelfItem.objects.create(user=self.other, book=self.books[1])
        response = self.client.get(self.list_url)
        self.assertEqual(response.json()["count"], 1)
        self.assertEqual(response.json()["results"][0]["book"], self.books[0].pk)

    def test_foreign_item_is_not_accessible(self):
        foreign = BookshelfItem.objects.create(user=self.other, book=self.books[0])
        url = reverse("bookshelf-detail", args=[foreign.pk])
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.patch(url, {"status": "read"}, format="json").status_code, 404)
        self.assertEqual(self.client.delete(url).status_code, 404)
        foreign.refresh_from_db()
        self.assertEqual(foreign.status, BookshelfItem.Status.WANT_TO_READ)

    def test_librarian_also_sees_only_own_shelf(self):
        BookshelfItem.objects.create(user=self.reader, book=self.books[0])
        self.client.force_authenticate(make_user("librarian", staff=True))
        self.assertEqual(self.client.get(self.list_url).json()["count"], 0)

    # --- список, фильтр, удаление ---
    def test_filter_by_status_and_book(self):
        BookshelfItem.objects.create(user=self.reader, book=self.books[0], status="read")
        BookshelfItem.objects.create(user=self.reader, book=self.books[1], status="reading")
        BookshelfItem.objects.create(user=self.reader, book=self.books[2], status="read")
        by_status = self.client.get(self.list_url, {"status": "read"}).json()
        self.assertEqual(by_status["count"], 2)
        by_book = self.client.get(self.list_url, {"book": self.books[1].pk}).json()
        self.assertEqual([item["status"] for item in by_book["results"]], ["reading"])
        self.assertEqual(self.client.get(self.list_url, {"status": "bogus"}).status_code, 400)

    def test_delete_removes_item_from_shelf(self):
        item = BookshelfItem.objects.create(user=self.reader, book=self.books[0])
        response = self.client.delete(reverse("bookshelf-detail", args=[item.pk]))
        self.assertEqual(response.status_code, 204)
        self.assertFalse(BookshelfItem.objects.filter(pk=item.pk).exists())

    def test_summary_counts_items_per_status(self):
        BookshelfItem.objects.create(user=self.reader, book=self.books[0], status="read")
        BookshelfItem.objects.create(user=self.reader, book=self.books[1], status="read")
        BookshelfItem.objects.create(user=self.reader, book=self.books[2], status="reading")
        BookshelfItem.objects.create(user=self.other, book=self.books[0], status="want_to_read")
        response = self.client.get(reverse("bookshelf-summary"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"want_to_read": 0, "reading": 1, "read": 2, "total": 3})

    # --- v2: JWT, пагинация, закрытый summary ---
    def test_shelf_works_with_jwt_token(self):
        self.client.force_authenticate(None)
        token = self.client.post(
            reverse("token-obtain"), {"username": "reader", "password": PASSWORD}, format="json"
        ).json()["access"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        response = self.client.post(self.list_url, {"book": self.books[0].pk, "status": "reading"}, format="json")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(self.client.get(self.list_url).json()["count"], 1)

    def test_invalid_token_gets_401(self):
        self.client.force_authenticate(None)
        self.client.credentials(HTTP_AUTHORIZATION="Bearer not-a-real-token")
        self.assertEqual(self.client.get(self.list_url).status_code, 401)

    def test_summary_requires_authentication(self):
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get(reverse("bookshelf-summary")).status_code, 401)

    def test_shelf_list_is_paginated_by_five(self):
        author = Author.objects.create(first_name="Антон", last_name="Чехов")
        for number in range(6):
            book = Book.objects.create(
                title=f"Рассказ {number}", author=author, isbn=f"97800005000{number:02d}", published_year=1890
            )
            BookshelfItem.objects.create(user=self.reader, book=book)
        data = self.client.get(self.list_url).json()
        self.assertEqual(data["count"], 6)
        self.assertEqual(len(data["results"]), 5)
        self.assertIsNotNone(data["next"])


class BookshelfModelTests(TestCase):
    def test_unique_constraint_on_user_and_book(self):
        user = make_user("reader")
        book = make_books(1)[0]
        BookshelfItem.objects.create(user=user, book=book)
        with self.assertRaises(IntegrityError), transaction.atomic():
            BookshelfItem.objects.create(user=user, book=book)

    def test_status_labels(self):
        self.assertEqual(
            dict(BookshelfItem.Status.choices),
            {"want_to_read": "Хочу прочитать", "reading": "Читаю сейчас", "read": "Прочитано"},
        )

    def test_item_is_removed_with_its_book(self):
        user = make_user("reader")
        book = make_books(1)[0]
        BookshelfItem.objects.create(user=user, book=book)
        book.delete()
        self.assertEqual(BookshelfItem.objects.count(), 0)


# ----------------------------------------------------------------------------------------------
# Версия 3: трекер прогресса и аналитика читателя
# ----------------------------------------------------------------------------------------------


def make_book(title, pages=200, genre="classic", isbn_tail=1):
    author, _ = Author.objects.get_or_create(first_name="Лев", last_name="Толстой")
    return Book.objects.create(
        title=title, author=author, isbn=f"97800005{isbn_tail:05d}", published_year=2000, pages=pages, genre=genre
    )


class ReadingProgressModelTests(TestCase):
    def setUp(self):
        self.user = make_user("reader")
        self.book = make_book("Книга на 200 страниц", pages=200)

    def item(self, **kwargs):
        return BookshelfItem.objects.create(user=self.user, book=self.book, **kwargs)

    def test_default_current_page_is_zero(self):
        item = self.item()
        self.assertEqual((item.current_page, item.progress_percent), (0, 0))

    def test_progress_percent_is_share_of_book_pages(self):
        self.assertEqual(self.item(status="reading", current_page=50).progress_percent, 25)

    def test_progress_percent_is_rounded_and_capped_at_100(self):
        item = self.item(status="reading", current_page=67)
        self.assertEqual(item.progress_percent, 34)
        item.current_page = 999
        self.assertEqual(item.progress_percent, 100)

    def test_progress_is_zero_when_book_has_no_page_count(self):
        book = make_book("Без страниц", pages=None, isbn_tail=2)
        item = BookshelfItem.objects.create(user=self.user, book=book, status="reading", current_page=30)
        self.assertEqual(item.progress_percent, 0)

    def test_read_status_means_100_percent_and_last_page(self):
        item = self.item(status="read")
        self.assertEqual((item.progress_percent, item.current_page), (100, 200))

    def test_update_or_create_to_read_saves_last_page(self):
        BookshelfItem.objects.update_or_create(user=self.user, book=self.book, defaults={"status": "reading"})
        BookshelfItem.objects.update_or_create(user=self.user, book=self.book, defaults={"status": "read"})
        self.assertEqual(BookshelfItem.objects.get(user=self.user, book=self.book).current_page, 200)

    def test_set_progress_starts_reading_from_want_to_read(self):
        item = self.item()
        item.set_progress(40)
        item.refresh_from_db()
        self.assertEqual((item.current_page, item.status, item.progress_percent), (40, "reading", 20))

    def test_set_progress_on_last_page_marks_book_as_read(self):
        item = self.item(status="reading", current_page=10)
        item.set_progress(200)
        item.refresh_from_db()
        self.assertEqual((item.status, item.progress_percent), ("read", 100))

    def test_set_progress_clamps_to_book_pages(self):
        item = self.item(status="reading")
        item.set_progress(5000)
        self.assertEqual((item.current_page, item.status), (200, "read"))

    def test_set_progress_on_read_book_means_rereading(self):
        item = self.item(status="read")
        item.set_progress(30)
        item.refresh_from_db()
        self.assertEqual((item.status, item.current_page), ("reading", 30))

    def test_set_progress_zero_keeps_want_to_read(self):
        item = self.item()
        item.set_progress(0)
        self.assertEqual(item.status, "want_to_read")

    def test_clean_rejects_page_beyond_book(self):
        item = BookshelfItem(user=self.user, book=self.book, status="reading", current_page=201)
        with self.assertRaises(ValidationError):
            item.clean()


class ReadingProgressApiTests(APITestCase):
    def setUp(self):
        self.reader = make_user("reader")
        self.other = make_user("other")
        self.book = make_book("Книга на 200 страниц", pages=200)
        self.item = BookshelfItem.objects.create(user=self.reader, book=self.book, status="want_to_read")
        self.url = reverse("bookshelf-progress", args=[self.item.pk])
        self.client.force_authenticate(self.reader)

    def test_route(self):
        self.assertEqual(self.url, f"/api/bookshelf/{self.item.pk}/progress/")

    def test_patch_updates_page_percent_and_status(self):
        response = self.client.patch(self.url, {"current_page": 50}, format="json")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual((data["current_page"], data["progress_percent"], data["status"]), (50, 25, "reading"))
        self.item.refresh_from_db()
        self.assertEqual(self.item.current_page, 50)

    def test_last_page_marks_book_as_read(self):
        data = self.client.patch(self.url, {"current_page": 200}, format="json").json()
        self.assertEqual((data["status"], data["progress_percent"]), ("read", 100))

    def test_page_beyond_book_is_rejected(self):
        response = self.client.patch(self.url, {"current_page": 201}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("current_page", response.json()["error"]["fields"])

    def test_invalid_values_are_rejected(self):
        for payload in ({"current_page": -1}, {"current_page": "abc"}, {"current_page": None}, {}):
            response = self.client.patch(self.url, payload, format="json")
            self.assertEqual(response.status_code, 400, payload)

    def test_post_is_also_accepted(self):
        self.assertEqual(self.client.post(self.url, {"current_page": 10}, format="json").status_code, 200)

    def test_anonymous_gets_401(self):
        self.client.force_authenticate(None)
        self.assertEqual(self.client.patch(self.url, {"current_page": 5}, format="json").status_code, 401)

    def test_foreign_item_gives_404(self):
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.patch(self.url, {"current_page": 5}, format="json").status_code, 404)

    def test_regular_patch_cannot_change_current_page(self):
        response = self.client.patch(
            reverse("bookshelf-detail", args=[self.item.pk]), {"current_page": 150}, format="json"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["current_page"], 0)

    def test_list_and_create_contain_progress_fields_and_cover_url(self):
        other_book = make_book("Вторая книга", isbn_tail=2)
        created = self.client.post(reverse("bookshelf-list"), {"book": other_book.pk, "status": "reading"}, format="json").json()
        self.assertEqual((created["current_page"], created["progress_percent"]), (0, 0))
        self.assertTrue(created["book_detail"]["cover_url"].startswith("https://covers.openlibrary.org/"))
        first = self.client.get(reverse("bookshelf-list")).json()["results"][0]
        self.assertIn("progress_percent", first)

    def test_moving_to_read_through_status_patch_sets_last_page(self):
        data = self.client.patch(reverse("bookshelf-detail", args=[self.item.pk]), {"status": "read"}, format="json").json()
        self.assertEqual((data["current_page"], data["progress_percent"]), (200, 100))


class ReadingStatsTests(APITestCase):
    def setUp(self):
        self.user = make_user("reader")
        self.novel = make_book("Роман", pages=300, genre="classic", isbn_tail=1)
        self.novel2 = make_book("Роман 2", pages=100, genre="classic", isbn_tail=2)
        self.science = make_book("Научпоп", pages=400, genre="popular_science", isbn_tail=3)
        self.active = make_book("Читаю", pages=200, genre="history", isbn_tail=4)
        self.active2 = make_book("Читаю 2", pages=100, genre="history", isbn_tail=5)
        self.wish = make_book("Хочу", pages=500, genre="fantasy", isbn_tail=6)

    def shelve(self, book, status, page=0):
        return BookshelfItem.objects.create(user=self.user, book=book, status=status, current_page=page)

    def test_empty_shelf(self):
        self.assertEqual(
            self.user.reading_stats(),
            {"books_read": 0, "pages_read": 0, "active_books": 0, "avg_progress": 0.0, "favorite_genre": None, "shelf_total": 0},
        )

    def test_stats_values(self):
        self.shelve(self.novel, "read")
        self.shelve(self.novel2, "read")
        self.shelve(self.science, "read")
        self.shelve(self.active, "reading", 100)  # 50 %
        self.shelve(self.active2, "reading", 25)  # 25 %
        self.shelve(self.wish, "want_to_read")
        stats = self.user.reading_stats()
        self.assertEqual(stats["books_read"], 3)
        self.assertEqual(stats["pages_read"], 300 + 100 + 400 + 100 + 25)
        self.assertEqual(stats["active_books"], 2)
        self.assertEqual(stats["avg_progress"], 37.5)
        self.assertEqual(stats["favorite_genre"], {"code": "classic", "label": "Классика"})
        self.assertEqual(stats["shelf_total"], 6)

    def test_favorite_genre_tie_is_resolved_by_genre_code(self):
        self.shelve(self.science, "read")
        self.shelve(self.novel, "read")
        self.assertEqual(self.user.reading_stats()["favorite_genre"]["code"], "classic")

    def test_favorite_genre_falls_back_to_whole_shelf_when_nothing_is_read(self):
        self.shelve(self.active, "reading", 10)
        self.shelve(self.active2, "reading", 10)
        self.shelve(self.wish, "want_to_read")
        self.assertEqual(self.user.reading_stats()["favorite_genre"]["code"], "history")

    def test_other_users_do_not_affect_stats(self):
        BookshelfItem.objects.create(user=make_user("other"), book=self.novel, status="read")
        self.assertEqual(self.user.reading_stats()["books_read"], 0)

    def test_books_without_genre_or_pages_do_not_break_stats(self):
        no_info = make_book("Без данных", pages=None, genre="", isbn_tail=7)
        self.shelve(no_info, "read")
        stats = self.user.reading_stats()
        self.assertEqual((stats["books_read"], stats["pages_read"], stats["favorite_genre"]), (1, 0, None))

    def test_api_endpoints_return_stats(self):
        self.shelve(self.novel, "read")
        self.client.force_authenticate(self.user)
        for url in ("/api/auth/me/stats/", reverse("bookshelf-stats")):
            data = self.client.get(url).json()
            self.assertEqual((data["books_read"], data["pages_read"]), (1, 300), url)

    def test_api_requires_authentication(self):
        for url in ("/api/auth/me/stats/", reverse("bookshelf-stats")):
            self.assertEqual(self.client.get(url).status_code, 401, url)

    def test_profile_page_context_has_stats(self):
        self.shelve(self.novel, "read")
        self.client.login(username="reader", password=PASSWORD)
        response = self.client.get(reverse("users:profile"))
        self.assertEqual(response.context["reading_stats"]["books_read"], 1)
