import datetime
import tempfile
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from rest_framework.test import APITestCase

from PIL import Image

from apps.reviews.models import Review

from . import covers
from .models import Author, Book, BookQuote
from .validators import validate_birth_year

User = get_user_model()
PASSWORD = "StrongPass123!"


def make_user(username, staff=False):
    return User.objects.create_user(
        username=username, email=f"{username}@example.com", password=PASSWORD, is_staff=staff
    )


class BookApiTests(APITestCase):
    def setUp(self):
        self.reader = make_user("reader")
        self.librarian = make_user("librarian", staff=True)
        self.author = Author.objects.create(first_name="Лев", last_name="Толстой")
        self.book = Book.objects.create(
            title="Война и мир", author=self.author, isbn="9780000000001", published_year=1869
        )
        self.list_url = reverse("book-list")
        self.payload = {
            "title": "Новая книга",
            "author": self.author.pk,
            "isbn": "9780000000002",
            "published_year": 2020,
            "description": "",
        }

    # --- права доступа ---
    def test_anonymous_can_read_books(self):
        response = self.client.get(self.list_url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["count"], 1)

    def test_anonymous_cannot_create_book(self):
        response = self.client.post(self.list_url, self.payload, format="json")
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["error"]["code"], "not_authenticated")

    def test_reader_cannot_create_book(self):
        self.client.force_authenticate(self.reader)
        response = self.client.post(self.list_url, self.payload, format="json")
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["error"]["code"], "permission_denied")

    def test_reader_cannot_delete_book(self):
        self.client.force_authenticate(self.reader)
        response = self.client.delete(reverse("book-detail", args=[self.book.pk]))
        self.assertEqual(response.status_code, 403)
        self.assertTrue(Book.objects.filter(pk=self.book.pk).exists())

    def test_librarian_can_create_and_delete_book(self):
        self.client.force_authenticate(self.librarian)
        created = self.client.post(self.list_url, self.payload, format="json")
        self.assertEqual(created.status_code, 201)
        deleted = self.client.delete(reverse("book-detail", args=[created.json()["id"]]))
        self.assertEqual(deleted.status_code, 204)

    def test_librarian_cannot_delete_author_with_books(self):
        self.client.force_authenticate(self.librarian)
        response = self.client.delete(reverse("author-detail", args=[self.author.pk]))
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["error"]["code"], "conflict")

    # --- валидация ---
    def test_isbn_must_have_13_digits(self):
        self.client.force_authenticate(self.librarian)
        response = self.client.post(self.list_url, {**self.payload, "isbn": "123456789"}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("isbn", response.json()["error"]["fields"])

    def test_isbn_rejects_letters_and_hyphens(self):
        self.client.force_authenticate(self.librarian)
        for bad_isbn in ("97800000000AB", "978-0-00-000000-2"):
            response = self.client.post(self.list_url, {**self.payload, "isbn": bad_isbn}, format="json")
            self.assertEqual(response.status_code, 400, bad_isbn)
            self.assertIn("isbn", response.json()["error"]["fields"])

    def test_year_cannot_be_in_the_future(self):
        self.client.force_authenticate(self.librarian)
        future = datetime.date.today().year + 1
        response = self.client.post(self.list_url, {**self.payload, "published_year": future}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("published_year", response.json()["error"]["fields"])

    def test_duplicate_isbn_is_rejected(self):
        self.client.force_authenticate(self.librarian)
        response = self.client.post(self.list_url, {**self.payload, "isbn": self.book.isbn}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("isbn", response.json()["error"]["fields"])

    def test_unknown_author_is_rejected(self):
        self.client.force_authenticate(self.librarian)
        response = self.client.post(self.list_url, {**self.payload, "author": 9999}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("author", response.json()["error"]["fields"])

    def test_errors_use_unified_json_format(self):
        self.client.force_authenticate(self.librarian)
        response = self.client.post(self.list_url, {}, format="json")
        self.assertEqual(response.status_code, 400)
        error = response.json()["error"]
        self.assertEqual(error["code"], "validation_error")
        self.assertEqual(error["status"], 400)
        self.assertIsInstance(error["fields"]["title"], list)

    # --- поиск и пагинация ---
    def test_search_ignores_case_for_cyrillic(self):
        response = self.client.get(self.list_url, {"search": "война"})
        self.assertEqual(response.json()["count"], 1)

    def test_list_is_paginated_by_five(self):
        for number in range(6):
            Book.objects.create(
                title=f"Книга {number}", author=self.author, isbn=f"97800000010{number:02d}", published_year=2000
            )
        response = self.client.get(self.list_url)
        data = response.json()
        self.assertEqual(data["count"], 7)
        self.assertEqual(len(data["results"]), 5)


class RoleVisibilityTests(TestCase):
    """Кнопки управления вырезаются на сервере: читатель получает HTML без них."""

    def setUp(self):
        self.reader = make_user("reader")
        self.librarian = make_user("librarian", staff=True)
        author = Author.objects.create(first_name="Лев", last_name="Толстой")
        self.book = Book.objects.create(title="Война и мир", author=author, isbn="9780000000001", published_year=1869)
        self.create_url = reverse("books:book_create")

    def test_reader_does_not_see_management_links(self):
        self.client.login(username="reader", password=PASSWORD)
        detail = self.client.get(self.book.get_absolute_url())
        self.assertNotContains(detail, reverse("books:book_update", args=[self.book.pk]))
        self.assertNotContains(detail, reverse("books:book_delete", args=[self.book.pk]))
        catalog = self.client.get(reverse("books:book_list"))
        self.assertNotContains(catalog, self.create_url)

    def test_librarian_sees_management_links(self):
        self.client.login(username="librarian", password=PASSWORD)
        detail = self.client.get(self.book.get_absolute_url())
        self.assertContains(detail, reverse("books:book_update", args=[self.book.pk]))
        self.assertContains(detail, reverse("books:book_delete", args=[self.book.pk]))

    def test_reader_gets_403_on_management_page(self):
        self.client.login(username="reader", password=PASSWORD)
        self.assertEqual(self.client.get(self.create_url).status_code, 403)

    def test_anonymous_is_redirected_to_login(self):
        response = self.client.get(self.create_url)
        self.assertRedirects(response, f"{reverse('users:login')}?next={self.create_url}")


def make_book(author, number, **extra):
    """Книга с уникальным ISBN из 13 цифр; поля v2 передаются через extra."""
    fields = {"title": f"Книга {number}", "isbn": f"978000100{number:04d}", "published_year": 2000}
    fields.update(extra)
    return Book.objects.create(author=author, **fields)


class BookExtendedFieldsApiTests(APITestCase):
    """v2: язык, жанр, страницы, издательство, возрастной рейтинг."""

    def setUp(self):
        self.reader = make_user("reader")
        self.librarian = make_user("librarian", staff=True)
        self.author = Author.objects.create(first_name="Мухтар", last_name="Ауэзов")
        self.list_url = reverse("book-list")
        self.payload = {
            "title": "Абай жолы",
            "author": self.author.pk,
            "isbn": "9780000000010",
            "published_year": 1942,
            "language": "kk",
            "genre": "classic",
            "pages": 320,
            "publisher": "Жазушы",
            "age_rating": "12+",
        }
        self.client.force_authenticate(self.librarian)

    def test_new_fields_have_defaults_in_model(self):
        book = make_book(self.author, 1)
        self.assertEqual(book.language, "ru")
        self.assertEqual(book.genre, "")
        self.assertIsNone(book.pages)
        self.assertEqual(book.publisher, "")
        self.assertEqual(book.age_rating, "0+")

    def test_librarian_creates_book_with_all_new_fields(self):
        response = self.client.post(self.list_url, self.payload, format="json")
        self.assertEqual(response.status_code, 201)
        data = response.json()
        self.assertEqual((data["language"], data["language_display"]), ("kk", "Қазақша"))
        self.assertEqual((data["genre"], data["genre_display"]), ("classic", "Классика"))
        self.assertEqual((data["pages"], data["publisher"], data["age_rating"]), (320, "Жазушы", "12+"))
        self.assertIsNone(data["avg_rating"])
        self.assertEqual(data["reviews_count"], 0)
        book = Book.objects.get(pk=data["id"])
        self.assertEqual((book.language, book.genre, book.pages, book.age_rating), ("kk", "classic", 320, "12+"))

    def test_book_without_new_fields_gets_defaults(self):
        minimal = {key: self.payload[key] for key in ("title", "author", "isbn", "published_year")}
        response = self.client.post(self.list_url, minimal, format="json")
        self.assertEqual(response.status_code, 201)
        data = response.json()
        self.assertEqual((data["language"], data["genre"], data["age_rating"]), ("ru", "", "0+"))
        self.assertIsNone(data["pages"])

    def test_invalid_choices_are_rejected(self):
        for field, bad_value in (("language", "de"), ("genre", "cooking"), ("age_rating", "21+")):
            response = self.client.post(self.list_url, {**self.payload, field: bad_value}, format="json")
            self.assertEqual(response.status_code, 400, field)
            self.assertIn(field, response.json()["error"]["fields"])

    def test_pages_must_be_between_1_and_10000(self):
        for bad_pages in (0, -5, 10001, "abc"):
            response = self.client.post(self.list_url, {**self.payload, "pages": bad_pages}, format="json")
            self.assertEqual(response.status_code, 400, bad_pages)
            self.assertIn("pages", response.json()["error"]["fields"])

    def test_pages_can_be_cleared_with_null(self):
        book = make_book(self.author, 1, pages=100)
        response = self.client.patch(reverse("book-detail", args=[book.pk]), {"pages": None}, format="json")
        self.assertEqual(response.status_code, 200)
        book.refresh_from_db()
        self.assertIsNone(book.pages)

    def test_reader_cannot_change_new_fields(self):
        book = make_book(self.author, 1)
        self.client.force_authenticate(self.reader)
        response = self.client.patch(reverse("book-detail", args=[book.pk]), {"language": "en"}, format="json")
        self.assertEqual(response.status_code, 403)
        book.refresh_from_db()
        self.assertEqual(book.language, "ru")

    def test_detail_contains_rating_and_review_count(self):
        book = make_book(self.author, 1)
        Review.objects.create(book=book, user=make_user("u1"), rating=5, text="Отличная книга, рекомендую.")
        Review.objects.create(book=book, user=make_user("u2"), rating=4, text="Хорошая книга, читается легко.")
        data = self.client.get(reverse("book-detail", args=[book.pk])).json()
        self.assertEqual(data["avg_rating"], 4.5)
        self.assertEqual(data["reviews_count"], 2)

    def test_author_short_data_contains_country(self):
        self.author.country = "Казахстан"
        self.author.save()
        book = make_book(self.author, 1)
        data = self.client.get(reverse("book-detail", args=[book.pk])).json()
        self.assertEqual(data["author_detail"]["country"], "Казахстан")


class BookFilterApiTests(APITestCase):
    """v2: фильтры language, genre, age_rating, pages_from/pages_to и сортировка по рейтингу."""

    def setUp(self):
        author = Author.objects.create(first_name="Лев", last_name="Толстой")
        self.b1 = make_book(author, 1, language="ru", genre="classic", age_rating="16+", pages=1000)
        self.b2 = make_book(author, 2, language="ru", genre="history", age_rating="12+", pages=200)
        self.b3 = make_book(author, 3, language="kk", genre="classic", age_rating="16+", pages=600)
        self.b4 = make_book(author, 4, language="en", genre="programming", age_rating="0+", pages=450,
                            publisher="Prentice Hall")
        self.b5 = make_book(author, 5, language="en", genre="psychology", age_rating="12+", pages=None)
        self.url = reverse("book-list")

    def titles(self, response):
        self.assertEqual(response.status_code, 200, response.content)
        return [item["title"] for item in response.json()["results"]]

    def assertSameBooks(self, response, books):
        self.assertEqual(sorted(self.titles(response)), sorted(book.title for book in books))

    # --- фильтры по выбору ---
    def test_filter_by_language(self):
        self.assertSameBooks(self.client.get(self.url, {"language": "ru"}), [self.b1, self.b2])
        self.assertSameBooks(self.client.get(self.url, {"language": "kk"}), [self.b3])
        self.assertSameBooks(self.client.get(self.url, {"language": "en"}), [self.b4, self.b5])

    def test_filter_by_genre(self):
        self.assertSameBooks(self.client.get(self.url, {"genre": "classic"}), [self.b1, self.b3])

    def test_filter_by_age_rating(self):
        self.assertSameBooks(self.client.get(self.url, {"age_rating": "12+"}), [self.b2, self.b5])

    def test_age_rating_accepts_plus_sign_written_in_url(self):
        # В адресе «+» превращается в пробел; фильтр это учитывает
        self.assertSameBooks(self.client.get(f"{self.url}?age_rating=12+"), [self.b2, self.b5])
        self.assertSameBooks(self.client.get(f"{self.url}?age_rating=12"), [self.b2, self.b5])

    def test_empty_filter_value_is_ignored(self):
        self.assertEqual(self.client.get(self.url, {"language": ""}).json()["count"], 5)

    def test_invalid_choice_returns_400(self):
        for param, bad_value in (("language", "de"), ("genre", "cooking"), ("age_rating", "21+")):
            response = self.client.get(self.url, {param: bad_value})
            self.assertEqual(response.status_code, 400, param)
            self.assertEqual(response.json()["error"]["code"], "validation_error")
            self.assertIn(param, response.json()["error"]["fields"])

    # --- диапазон страниц ---
    def test_filter_by_pages_range(self):
        self.assertSameBooks(self.client.get(self.url, {"pages_from": 450}), [self.b1, self.b3, self.b4])
        self.assertSameBooks(self.client.get(self.url, {"pages_to": 450}), [self.b2, self.b4])
        self.assertSameBooks(self.client.get(self.url, {"pages_from": 300, "pages_to": 700}), [self.b3, self.b4])

    def test_pages_filter_requires_number(self):
        response = self.client.get(self.url, {"pages_from": "abc"})
        self.assertEqual(response.status_code, 400)
        self.assertIn("pages_from", response.json()["error"]["fields"])

    def test_filters_can_be_combined(self):
        self.assertSameBooks(self.client.get(self.url, {"language": "en", "pages_from": 400}), [self.b4])
        self.assertSameBooks(self.client.get(self.url, {"language": "ru", "genre": "classic"}), [self.b1])

    def test_search_covers_publisher(self):
        self.assertSameBooks(self.client.get(self.url, {"search": "prentice"}), [self.b4])

    # --- сортировка по страницам ---
    def test_ordering_by_pages_puts_unknown_pages_last(self):
        ascending = self.titles(self.client.get(self.url, {"ordering": "pages"}))
        self.assertEqual(ascending, [self.b2.title, self.b4.title, self.b3.title, self.b1.title, self.b5.title])
        descending = self.titles(self.client.get(self.url, {"ordering": "-pages"}))
        self.assertEqual(descending, [self.b1.title, self.b3.title, self.b4.title, self.b2.title, self.b5.title])

    # --- сортировка по рейтингу и числу отзывов ---
    def add_reviews(self):
        users = [make_user(f"reader{n}") for n in range(3)]
        text = "Достаточно длинный текст отзыва."
        # b1: оценки 5 и 5 (среднее 5.0); b2: 4; b4: 3, 4, 5 (среднее 4.0); b3 и b5 без отзывов
        for user, book, rating in (
            (users[0], self.b1, 5), (users[1], self.b1, 5), (users[0], self.b2, 4),
            (users[0], self.b4, 3), (users[1], self.b4, 4), (users[2], self.b4, 5),
        ):
            Review.objects.create(book=book, user=user, rating=rating, text=text)

    def test_ordering_by_rating_descending_puts_unrated_books_last(self):
        self.add_reviews()
        response = self.client.get(self.url, {"ordering": "-avg_rating"})
        self.assertEqual(
            self.titles(response),
            [self.b1.title, self.b2.title, self.b4.title, self.b3.title, self.b5.title],
        )

    def test_ordering_by_rating_ascending_keeps_unrated_books_last(self):
        self.add_reviews()
        response = self.client.get(self.url, {"ordering": "avg_rating"})
        self.assertEqual(
            self.titles(response),
            [self.b2.title, self.b4.title, self.b1.title, self.b3.title, self.b5.title],
        )

    def test_ordering_by_reviews_count(self):
        self.add_reviews()
        most = self.titles(self.client.get(self.url, {"ordering": "-reviews_count"}))
        self.assertEqual(most, [self.b4.title, self.b1.title, self.b2.title, self.b3.title, self.b5.title])
        fewest = self.titles(self.client.get(self.url, {"ordering": "reviews_count"}))
        self.assertEqual(fewest, [self.b3.title, self.b5.title, self.b2.title, self.b1.title, self.b4.title])

    def test_list_returns_rating_and_reviews_count(self):
        self.add_reviews()
        results = {item["title"]: item for item in self.client.get(self.url).json()["results"]}
        self.assertEqual((results[self.b1.title]["avg_rating"], results[self.b1.title]["reviews_count"]), (5.0, 2))
        self.assertEqual((results[self.b4.title]["avg_rating"], results[self.b4.title]["reviews_count"]), (4.0, 3))
        self.assertEqual((results[self.b3.title]["avg_rating"], results[self.b3.title]["reviews_count"]), (None, 0))

    def test_filter_and_rating_ordering_work_together(self):
        self.add_reviews()
        response = self.client.get(self.url, {"language": "en", "ordering": "-avg_rating"})
        self.assertEqual(self.titles(response), [self.b4.title, self.b5.title])

    def test_search_does_not_distort_reviews_count(self):
        self.add_reviews()
        response = self.client.get(self.url, {"search": "Книга 4"})
        result = response.json()["results"][0]
        self.assertEqual((result["title"], result["reviews_count"]), (self.b4.title, 3))


class AuthorExtendedApiTests(APITestCase):
    """v2: страна и год рождения автора."""

    def setUp(self):
        self.librarian = make_user("librarian", staff=True)
        self.list_url = reverse("author-list")
        self.payload = {"first_name": "Абай", "last_name": "Кунанбаев", "country": "Казахстан", "birth_year": 1845}

    def test_librarian_creates_author_with_country_and_birth_year(self):
        self.client.force_authenticate(self.librarian)
        response = self.client.post(self.list_url, self.payload, format="json")
        self.assertEqual(response.status_code, 201)
        data = response.json()
        self.assertEqual((data["country"], data["birth_year"]), ("Казахстан", 1845))
        author = Author.objects.get(pk=data["id"])
        self.assertEqual((author.country, author.birth_year), ("Казахстан", 1845))

    def test_birth_year_is_filled_from_birth_date(self):
        self.client.force_authenticate(self.librarian)
        payload = {"first_name": "Лев", "last_name": "Толстой", "birth_date": "1828-09-09"}
        response = self.client.post(self.list_url, payload, format="json")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["birth_year"], 1828)

    def test_birth_year_must_match_birth_date(self):
        self.client.force_authenticate(self.librarian)
        payload = {**self.payload, "birth_date": "1845-08-10", "birth_year": 1850}
        response = self.client.post(self.list_url, payload, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("birth_year", response.json()["error"]["fields"])

    def test_birth_year_must_be_realistic(self):
        self.client.force_authenticate(self.librarian)
        for bad_year in (0, datetime.date.today().year + 1):
            response = self.client.post(self.list_url, {**self.payload, "birth_year": bad_year}, format="json")
            self.assertEqual(response.status_code, 400, bad_year)
            self.assertIn("birth_year", response.json()["error"]["fields"])

    def test_reader_cannot_create_author(self):
        self.client.force_authenticate(make_user("reader"))
        response = self.client.post(self.list_url, self.payload, format="json")
        self.assertEqual(response.status_code, 403)

    def make_authors(self):
        Author.objects.create(first_name="Мухтар", last_name="Ауэзов", country="Казахстан", birth_year=1897)
        Author.objects.create(first_name="Лев", last_name="Толстой", country="Россия", birth_year=1828)
        Author.objects.create(first_name="Ильяс", last_name="Есенберлин", country="Казахстан")

    def test_filter_by_country(self):
        self.make_authors()
        data = self.client.get(self.list_url, {"country": "Казахстан"}).json()
        self.assertEqual(data["count"], 2)
        self.assertEqual({item["last_name"] for item in data["results"]}, {"Ауэзов", "Есенберлин"})

    def test_search_covers_country(self):
        self.make_authors()
        data = self.client.get(self.list_url, {"search": "россия"}).json()
        self.assertEqual([item["last_name"] for item in data["results"]], ["Толстой"])

    def test_ordering_by_birth_year_puts_unknown_last(self):
        self.make_authors()
        names = lambda params: [i["last_name"] for i in self.client.get(self.list_url, params).json()["results"]]
        self.assertEqual(names({"ordering": "birth_year"}), ["Толстой", "Ауэзов", "Есенберлин"])
        self.assertEqual(names({"ordering": "-birth_year"}), ["Ауэзов", "Толстой", "Есенберлин"])

    def test_author_books_route_returns_new_book_fields(self):
        author = Author.objects.create(first_name="Лев", last_name="Толстой")
        make_book(author, 1, language="en", pages=300)
        data = self.client.get(reverse("author-books", args=[author.pk])).json()
        self.assertEqual(data["count"], 1)
        self.assertEqual((data["results"][0]["language"], data["results"][0]["pages"]), ("en", 300))
        self.assertIn("avg_rating", data["results"][0])


class AuthorModelTests(TestCase):
    def test_clean_fills_birth_year_from_birth_date(self):
        author = Author(first_name="Лев", last_name="Толстой", birth_date=datetime.date(1828, 9, 9))
        author.full_clean()
        self.assertEqual(author.birth_year, 1828)

    def test_clean_rejects_mismatching_birth_year(self):
        author = Author(first_name="Лев", last_name="Толстой", birth_date=datetime.date(1828, 9, 9), birth_year=1830)
        with self.assertRaises(ValidationError) as context:
            author.full_clean()
        self.assertIn("birth_year", context.exception.message_dict)

    def test_validate_birth_year(self):
        self.assertEqual(validate_birth_year(1897), 1897)
        for bad_year in (0, datetime.date.today().year + 1):
            with self.assertRaises(ValidationError):
                validate_birth_year(bad_year)

    def test_book_full_clean_rejects_wrong_pages(self):
        author = Author.objects.create(first_name="Лев", last_name="Толстой")
        book = Book(title="Книга", author=author, isbn="9780002000001", published_year=2000, pages=0)
        with self.assertRaises(ValidationError) as context:
            book.full_clean()
        self.assertIn("pages", context.exception.message_dict)


class SimilarBooksTests(TestCase):
    """Блок «Похожие книги»: тот же автор или жанр, лучшие оценки выше."""

    def setUp(self):
        self.tolstoy = Author.objects.create(first_name="Лев", last_name="Толстой")
        self.dostoevsky = Author.objects.create(first_name="Фёдор", last_name="Достоевский")
        self.base = make_book(self.tolstoy, 1, genre="classic", language="ru")

    def test_same_author_and_same_genre_are_similar_other_books_are_not(self):
        same_author = make_book(self.tolstoy, 2, genre="history", language="ru")
        same_genre = make_book(self.dostoevsky, 3, genre="classic", language="ru")
        unrelated = make_book(self.dostoevsky, 4, genre="programming", language="en")
        similar = self.base.similar_books()
        self.assertIn(same_author, similar)
        self.assertIn(same_genre, similar)
        self.assertNotIn(unrelated, similar)
        self.assertNotIn(self.base, similar)

    def test_result_is_limited_to_four(self):
        for number in range(2, 9):
            make_book(self.tolstoy, number, genre="classic")
        self.assertEqual(len(self.base.similar_books()), 4)
        self.assertEqual(len(self.base.similar_books(limit=2)), 2)

    def test_author_plus_genre_ranks_above_genre_only(self):
        genre_only = make_book(self.dostoevsky, 2, genre="classic")
        both = make_book(self.tolstoy, 3, genre="classic")
        self.assertEqual(self.base.similar_books()[:2], [both, genre_only])

    def test_book_without_genre_is_matched_by_author_only(self):
        lonely = make_book(self.dostoevsky, 2, genre="")
        sibling = make_book(self.dostoevsky, 3, genre="")
        make_book(self.tolstoy, 4, genre="")
        self.assertEqual(lonely.similar_books(), [sibling])

    def test_better_rated_book_goes_first_on_equal_score(self):
        weak = make_book(self.dostoevsky, 2, genre="classic")
        strong = make_book(self.dostoevsky, 3, genre="classic")
        Review.objects.create(book=weak, user=make_user("u1"), rating=2, text="Не понравилось, скучно.")
        Review.objects.create(book=strong, user=make_user("u2"), rating=5, text="Отличная книга, рекомендую.")
        self.assertEqual(self.base.similar_books(), [strong, weak])


class FrontendPagesTests(TestCase):
    """Шаблоны: тема, главная, каталог с фильтрами, страница книги."""

    def setUp(self):
        self.reader = make_user("reader")
        author = Author.objects.create(first_name="Мухтар", last_name="Ауэзов", country="Казахстан", birth_year=1897)
        self.kk = make_book(author, 1, title="Абай жолы", language="kk", genre="classic", age_rating="16+",
                            pages=1200, publisher="Жазушы")
        programmer = Author.objects.create(first_name="Роберт", last_name="Мартин", country="США")
        self.en = make_book(programmer, 2, title="Clean Code", language="en", genre="programming", age_rating="0+",
                            pages=464, publisher="Prentice Hall")
        self.ru = make_book(author, 3, title="Путь Абая", language="ru", genre="classic", age_rating="12+", pages=900)
        Review.objects.create(book=self.kk, user=self.reader, rating=5, text="Отличная книга, рекомендую.")
        self.catalog = reverse("books:book_list")

    def titles(self, response):
        return [book.title for book in response.context["books"]]

    # --- тема и шапка ---
    def test_every_page_has_theme_toggle_and_no_flash_script(self):
        for url in (reverse("books:home"), self.catalog, self.kk.get_absolute_url()):
            html = self.client.get(url).content.decode()
            self.assertIn('data-bs-theme="light"', html, url)  # светлая тема по умолчанию
            self.assertIn("library-theme", html, url)  # встроенный скрипт читает localStorage до отрисовки
            self.assertIn('data-theme-set="light"', html, url)
            self.assertIn('data-theme-set="dark"', html, url)
            self.assertIn("Светлая", html, url)
            self.assertIn("Тёмная", html, url)

    def test_navbar_has_live_search_pointing_to_api(self):
        html = self.client.get(reverse("books:home")).content.decode()
        self.assertIn("data-live-search", html)
        self.assertIn('data-api="/api/books/"', html)

    def test_home_has_new_title(self):
        response = self.client.get(reverse("books:home"))
        self.assertContains(response, "Университетская цифровая библиотека: каталог литературы и рецензий")

    def test_no_neon_classes_left(self):
        html = self.client.get(reverse("books:home")).content.decode()
        for legacy in ("neon", "glass", "Midnight"):
            self.assertNotIn(legacy, html)

    # --- карточки и страница книги ---
    def test_card_shows_language_genre_age_and_pages(self):
        response = self.client.get(self.catalog)
        self.assertContains(response, "KK")
        self.assertContains(response, "Классика")
        self.assertContains(response, "16+")
        self.assertContains(response, "1200 стр.")

    def test_detail_shows_all_new_fields(self):
        response = self.client.get(self.kk.get_absolute_url())
        for expected in ("Қазақша", "Классика", "16+", "1200", "Жазушы"):
            self.assertContains(response, expected)

    def test_anonymous_sees_login_link_instead_of_shelf_select(self):
        response = self.client.get(self.catalog)
        self.assertNotContains(response, "data-shelf-select")
        self.assertContains(response, f"{reverse('users:login')}?next=")

    def test_logged_in_reader_gets_shelf_control_with_current_status(self):
        from apps.bookshelf.models import BookshelfItem

        item = BookshelfItem.objects.create(user=self.reader, book=self.kk, status="reading")
        self.client.login(username="reader", password=PASSWORD)
        html = self.client.get(self.kk.get_absolute_url()).content.decode()
        self.assertIn("data-shelf", html)
        self.assertIn(f'data-item-id="{item.pk}"', html)
        self.assertIn('data-status="reading"', html)
        self.assertIn('data-api="/api/bookshelf/"', html)
        self.assertIn("Читаю сейчас", html)

    def test_detail_has_two_column_layout_with_gauge_and_meta_table(self):
        from apps.bookshelf.models import BookshelfItem

        BookshelfItem.objects.create(user=self.reader, book=self.kk, status="reading", current_page=600)
        self.client.login(username="reader", password=PASSWORD)
        html = self.client.get(self.kk.get_absolute_url()).content.decode()
        for marker in ("detail-layout", "detail-side", "data-gauge", "data-gauge-fill", "data-page-input"):
            self.assertIn(marker, html)
        self.assertIn("50%", html)
        for label in ("Автор", "Издательство", "Страниц", "Язык", "ISBN"):
            self.assertIn(label, html)

    def test_detail_has_quotes_block_with_form_for_reader_only(self):
        anonymous = self.client.get(self.kk.get_absolute_url())
        self.assertContains(anonymous, "Цитаты читателей")
        self.assertContains(anonymous, "data-quotes")
        self.assertNotContains(anonymous, "data-quote-form")
        self.client.login(username="reader", password=PASSWORD)
        self.assertContains(self.client.get(self.kk.get_absolute_url()), "data-quote-form")

    def test_book_cards_use_cover_url_and_pastel_tags(self):
        html = self.client.get(self.catalog).content.decode()
        self.assertIn("tag--kk", html)
        self.assertIn("tag--en", html)
        self.assertIn(self.kk.get_cover_url(), html)

    def test_pages_load_interactive_scripts(self):
        html = self.client.get(self.kk.get_absolute_url()).content.decode()
        for name in ("live-search", "reviews", "gauge", "reveal", "likes", "shelf", "toasts"):
            self.assertIn(f"js/{name}.js", html)

    def test_js_files_never_write_html_from_data(self):
        """Защита от XSS: скрипты строят DOM через textContent, а не через innerHTML и подобные API."""
        js_dir = Path(__file__).resolve().parents[2] / "static" / "js"
        self.assertTrue(list(js_dir.glob("*.js")))
        for path in js_dir.glob("*.js"):
            source = path.read_text(encoding="utf-8")
            for forbidden in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval("):
                self.assertNotIn(forbidden, source, f"{path.name}: {forbidden}")

    def test_review_form_is_ajax_ready_and_summary_has_data(self):
        other = make_user("newcomer")
        self.client.login(username="newcomer", password=PASSWORD)
        html = self.client.get(self.kk.get_absolute_url()).content.decode()
        for marker in ("data-review-form", 'data-endpoint="/api/reviews/"', "data-edit-url", "data-delete-url",
                       "data-rating-summary", 'data-count="1"', "data-hero-rating"):
            self.assertIn(marker, html)
        self.assertEqual(other.username, "newcomer")

    def test_detail_has_similar_books_block(self):
        response = self.client.get(self.kk.get_absolute_url())
        self.assertContains(response, "Похожие книги")
        self.assertIn(self.ru, response.context["similar_books"])
        self.assertNotIn(self.en, response.context["similar_books"])

    def test_detail_without_similar_books_hides_block(self):
        response = self.client.get(self.en.get_absolute_url())
        self.assertNotContains(response, "Похожие книги")

    def test_shelf_is_loaded_with_one_query_for_whole_catalog_page(self):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        from apps.bookshelf.models import BookshelfItem

        BookshelfItem.objects.create(user=self.reader, book=self.kk, status="read")
        self.client.login(username="reader", password=PASSWORD)
        with CaptureQueriesContext(connection) as queries:
            response = self.client.get(self.catalog)
        self.assertEqual(response.status_code, 200)
        shelf_queries = [q for q in queries.captured_queries if "bookshelf_bookshelfitem" in q["sql"]]
        self.assertEqual(len(shelf_queries), 1)  # три карточки, но полка читается один раз

    # --- фильтры каталога ---
    def test_filter_by_language(self):
        self.assertEqual(self.titles(self.client.get(self.catalog, {"language": "kk"})), ["Абай жолы"])

    def test_filter_by_genre(self):
        response = self.client.get(self.catalog, {"genre": "classic"})
        self.assertEqual(sorted(self.titles(response)), ["Абай жолы", "Путь Абая"])

    def test_filter_by_age_rating_accepts_plus_in_url(self):
        self.assertEqual(self.titles(self.client.get(f"{self.catalog}?age_rating=12+")), ["Путь Абая"])
        self.assertEqual(self.titles(self.client.get(self.catalog, {"age_rating": "16+"})), ["Абай жолы"])

    def test_filter_by_minimal_rating(self):
        self.assertEqual(self.titles(self.client.get(self.catalog, {"rating": "4.5"})), ["Абай жолы"])
        Review.objects.update(rating=3)
        self.assertEqual(self.titles(self.client.get(self.catalog, {"rating": "4"})), [])

    def test_invalid_filter_values_are_ignored(self):
        response = self.client.get(self.catalog, {"language": "de", "genre": "cooking", "rating": "9", "age_rating": "99+"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(self.titles(response)), 3)
        self.assertFalse(response.context["filters_active"])

    def test_filters_are_shown_selected_and_form_has_new_controls(self):
        response = self.client.get(self.catalog, {"language": "en", "genre": "programming"})
        self.assertEqual(self.titles(response), ["Clean Code"])
        self.assertTrue(response.context["filters_active"])
        html = response.content.decode()
        for name in ('name="language"', 'name="genre"', 'name="rating"', 'name="age_rating"'):
            self.assertIn(name, html)
        self.assertRegex(html, r'<option value="en"\s+selected>')

    def test_unrated_books_come_last_when_sorted_by_rating(self):
        self.assertEqual(self.titles(self.client.get(self.catalog, {"sort": "rating"}))[0], "Абай жолы")

    def test_sort_by_pages(self):
        asc = self.titles(self.client.get(self.catalog, {"sort": "pages_asc"}))
        self.assertEqual(asc, ["Clean Code", "Путь Абая", "Абай жолы"])

    def test_pagination_keeps_new_filters_in_links(self):
        author = Author.objects.create(first_name="Лев", last_name="Толстой")
        for number in range(10, 20):
            make_book(author, number, language="kk")
        response = self.client.get(self.catalog, {"language": "kk"})
        self.assertContains(response, "language=kk&amp;page=2")


# ----------------------------------------------------------------------------------------------
# Версия 3: генерация обложек, get_cover_url, цитаты
# ----------------------------------------------------------------------------------------------


class CoverGeneratorTests(SimpleTestCase):
    """Pillow-генератор обложек (не требует базы данных)."""

    def test_cover_is_600x900_rgb(self):
        image = covers.generate_cover("Путь Абая", "Мухтар Ауэзов", seed=1, label="Классика")
        self.assertEqual(image.size, (600, 900))
        self.assertEqual(image.mode, "RGB")

    def test_same_seed_gives_identical_image_and_other_seed_differs(self):
        first = covers.generate_cover("Война и мир", "Лев Толстой", seed=3)
        again = covers.generate_cover("Война и мир", "Лев Толстой", seed=3)
        other = covers.generate_cover("Война и мир", "Лев Толстой", seed=4)
        self.assertEqual(first.tobytes(), again.tobytes())
        self.assertNotEqual(first.tobytes(), other.tobytes())

    def test_all_five_palettes_and_all_compositions_are_used(self):
        self.assertEqual({covers.palette_for(n).name for n in range(1, 43)}, {p.name for p in covers.PALETTES})
        self.assertEqual({covers.composition_for(n) for n in range(1, 43)}, set(covers.COMPOSITIONS))

    def test_palette_text_is_readable(self):
        for palette in covers.PALETTES:
            self.assertGreaterEqual(covers.contrast_ratio(palette.ink, palette.bg), 4.5, palette.name)
            self.assertGreaterEqual(covers.contrast_ratio(palette.muted, palette.bg), 4.5, palette.name)

    def test_cyrillic_kazakh_and_very_long_titles_do_not_fail(self):
        titles = [
            "Қорғансыздың күні", "Көшпенділер", "Еңлік–Кебек", "Патологоанатомическая энциклопедия сверхдлинных наименований",
            "Patterns of Enterprise Application Architecture", "Я", "",
        ]
        for number, title in enumerate(titles):
            image = covers.generate_cover(title, "Юваль Ной Харари", seed=number, label="Программирование и IT")
            self.assertEqual(image.size, (600, 900), title)

    def test_title_text_is_actually_drawn(self):
        palette = covers.palette_for(1)
        image = covers.generate_cover("Путь Абая", "Мухтар Ауэзов", seed=1)
        text_zone = image.crop((36, 600, 564, 880))
        ink = covers._rgb(palette.ink)
        data = text_zone.tobytes()
        dark_pixels = sum(
            1 for r, g, b in zip(data[0::3], data[1::3], data[2::3])
            if abs(r - ink[0]) < 40 and abs(g - ink[1]) < 40 and abs(b - ink[2]) < 40
        )
        self.assertGreater(dark_pixels, 500)

    def test_save_cover_writes_png_and_creates_folder(self):
        with tempfile.TemporaryDirectory() as folder:
            target = covers.save_cover(covers.generate_cover("1984", "Джордж Оруэлл", seed=16), Path(folder) / "covers" / "x.png")
            with Image.open(target) as saved:
                self.assertEqual((saved.format, saved.size), ("PNG", (600, 900)))

    def test_relative_name_uses_isbn(self):
        self.assertEqual(covers.cover_relative_name("9780000000001"), "covers/9780000000001.png")


class BookCoverUrlTests(TestCase):
    def setUp(self):
        self.author = Author.objects.create(first_name="Лев", last_name="Толстой")
        self.book = Book.objects.create(title="Война и мир", author=self.author, isbn="9780000000001", published_year=1869)

    def test_uses_file_url_when_cover_is_set(self):
        self.book.cover = "covers/9780000000001.png"
        self.assertEqual(self.book.get_cover_url(), "/media/covers/9780000000001.png")

    def test_falls_back_to_open_library_by_isbn(self):
        self.assertEqual(
            self.book.get_cover_url(), "https://covers.openlibrary.org/b/isbn/9780000000001-L.jpg?default=false"
        )

    def test_isbn_is_cleaned_before_building_url(self):
        self.book.isbn = "978-0-00-000000-1"
        self.assertIn("/isbn/9780000000001-L.jpg", self.book.get_cover_url())

    def test_api_returns_cover_url_for_book_with_and_without_file(self):
        url = reverse("book-detail", args=[self.book.pk])
        self.assertTrue(self.client.get(url).json()["cover_url"].startswith("https://covers.openlibrary.org/"))
        Book.objects.filter(pk=self.book.pk).update(cover="covers/9780000000001.png")
        self.assertEqual(
            self.client.get(url).json()["cover_url"], "http://testserver/media/covers/9780000000001.png"
        )

    def test_covers_are_stored_in_covers_folder(self):
        self.assertEqual(Book._meta.get_field("cover").upload_to, "covers/")


class BookQuoteApiTests(APITestCase):
    def setUp(self):
        self.reader = make_user("reader")
        self.other = make_user("other")
        self.librarian = make_user("librarian", staff=True)
        self.author = Author.objects.create(first_name="Лев", last_name="Толстой")
        self.book = Book.objects.create(
            title="Война и мир", author=self.author, isbn="9780000000001", published_year=1869, pages=1300
        )
        self.url = reverse("book-quotes", args=[self.book.pk])
        self.quote = BookQuote.objects.create(book=self.book, user=self.reader, text="Первая цитата для проверки.", page=10)

    def test_route_is_under_api_books(self):
        self.assertEqual(self.url, f"/api/books/{self.book.pk}/quotes/")

    def test_anyone_can_list_quotes_of_a_book(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["count"], 1)
        self.assertEqual(
            (data["results"][0]["text"], data["results"][0]["page"], data["results"][0]["user"]),
            ("Первая цитата для проверки.", 10, "reader"),
        )

    def test_list_contains_only_this_books_quotes(self):
        another = Book.objects.create(title="Анна Каренина", author=self.author, isbn="9780000000002", published_year=1878)
        BookQuote.objects.create(book=another, user=self.reader, text="Цитата из другой книги.")
        self.assertEqual(self.client.get(self.url).json()["count"], 1)

    def test_newest_quote_comes_first_and_ordering_by_page_works(self):
        newer = BookQuote.objects.create(book=self.book, user=self.other, text="Вторая, более новая цитата.", page=5)
        self.assertEqual(self.client.get(self.url).json()["results"][0]["id"], newer.pk)
        by_page = self.client.get(self.url, {"ordering": "page"}).json()["results"]
        self.assertEqual([item["page"] for item in by_page], [5, 10])

    def test_unknown_book_gives_404_for_list_and_create(self):
        missing = reverse("book-quotes", args=[9999])
        self.assertEqual(self.client.get(missing).status_code, 404)
        self.client.force_authenticate(self.reader)
        self.assertEqual(self.client.post(missing, {"text": "Цитата"}, format="json").status_code, 404)

    def test_anonymous_cannot_create(self):
        response = self.client.post(self.url, {"text": "Цитата без входа"}, format="json")
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["error"]["code"], "not_authenticated")

    def test_authenticated_user_creates_quote_and_owner_comes_from_token(self):
        self.client.force_authenticate(self.other)
        response = self.client.post(
            self.url, {"text": "  Новая цитата  ", "page": 77, "user": "reader", "book": 999}, format="json"
        )
        self.assertEqual(response.status_code, 201)
        data = response.json()
        self.assertEqual((data["user"], data["text"], data["page"], data["book"]), ("other", "Новая цитата", 77, self.book.pk))
        self.assertTrue(BookQuote.objects.filter(user=self.other, book=self.book, page=77).exists())

    def test_page_is_optional(self):
        self.client.force_authenticate(self.reader)
        response = self.client.post(self.url, {"text": "Цитата без страницы"}, format="json")
        self.assertEqual(response.status_code, 201)
        self.assertIsNone(response.json()["page"])

    def test_validation_errors(self):
        self.client.force_authenticate(self.reader)
        cases = {
            "text": [{"text": ""}, {"text": "  "}, {"text": "ab"}, {"text": "я" * 1001}, {}],
            "page": [{"text": "Цитата", "page": 0}, {"text": "Цитата", "page": -3}, {"text": "Цитата", "page": 1301},
                     {"text": "Цитата", "page": "abc"}],
        }
        for field, payloads in cases.items():
            for payload in payloads:
                response = self.client.post(self.url, payload, format="json")
                self.assertEqual(response.status_code, 400, payload)
                self.assertIn(field, response.json()["error"]["fields"], payload)

    def test_page_limit_is_skipped_when_book_has_no_page_count(self):
        no_pages = Book.objects.create(title="Без страниц", author=self.author, isbn="9780000000003", published_year=2000)
        self.client.force_authenticate(self.reader)
        response = self.client.post(reverse("book-quotes", args=[no_pages.pk]), {"text": "Цитата", "page": 5000}, format="json")
        self.assertEqual(response.status_code, 201)

    def test_owner_can_edit_but_others_cannot(self):
        url = reverse("quote-detail", args=[self.quote.pk])
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.patch(url, {"text": "Чужая правка"}, format="json").status_code, 403)
        self.client.force_authenticate(self.librarian)
        self.assertEqual(self.client.patch(url, {"text": "Правка библиотекаря"}, format="json").status_code, 403)
        self.client.force_authenticate(self.reader)
        response = self.client.patch(url, {"text": "Правка автора", "page": 11}, format="json")
        self.assertEqual(response.status_code, 200)
        self.quote.refresh_from_db()
        self.assertEqual((self.quote.text, self.quote.page), ("Правка автора", 11))

    def test_edit_validates_page_against_book(self):
        self.client.force_authenticate(self.reader)
        response = self.client.patch(reverse("quote-detail", args=[self.quote.pk]), {"page": 5000}, format="json")
        self.assertEqual(response.status_code, 400)

    def test_delete_by_owner_or_librarian_but_not_by_other_reader(self):
        url = reverse("quote-detail", args=[self.quote.pk])
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.delete(url).status_code, 403)
        self.client.force_authenticate(self.librarian)
        self.assertEqual(self.client.delete(url).status_code, 204)
        second = BookQuote.objects.create(book=self.book, user=self.reader, text="Ещё одна цитата.")
        self.client.force_authenticate(self.reader)
        self.assertEqual(self.client.delete(reverse("quote-detail", args=[second.pk])).status_code, 204)

    def test_detail_is_public_and_missing_quote_gives_404(self):
        self.assertEqual(self.client.get(reverse("quote-detail", args=[self.quote.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("quote-detail", args=[9999])).status_code, 404)

    def test_deleting_book_removes_its_quotes(self):
        self.book.delete()
        self.assertEqual(BookQuote.objects.count(), 0)

    def test_model_clean_rejects_page_beyond_book(self):
        quote = BookQuote(book=self.book, user=self.reader, text="Цитата", page=2000)
        with self.assertRaises(ValidationError):
            quote.full_clean()
