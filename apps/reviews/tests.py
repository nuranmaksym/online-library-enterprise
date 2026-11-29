import shutil
import tempfile
from io import StringIO
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db.models import Avg
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image
from rest_framework.test import APITestCase

from apps.books.models import Author, Book, BookQuote

from .models import Review

User = get_user_model()
PASSWORD = "StrongPass123!"

# seed_demo рисует обложки в MEDIA_ROOT: в тестах это временная папка, а не настоящая media/
TEST_MEDIA_ROOT = tempfile.mkdtemp(prefix="online_library_test_media_")


def tearDownModule():
    shutil.rmtree(TEST_MEDIA_ROOT, ignore_errors=True)


def make_user(username, staff=False):
    return User.objects.create_user(
        username=username, email=f"{username}@example.com", password=PASSWORD, is_staff=staff
    )


class ReviewApiTests(APITestCase):
    def setUp(self):
        self.reader = make_user("reader")
        self.other = make_user("other")
        self.librarian = make_user("librarian", staff=True)
        author = Author.objects.create(first_name="Лев", last_name="Толстой")
        self.book = Book.objects.create(title="Война и мир", author=author, isbn="9780000000001", published_year=1869)
        self.foreign = Review.objects.create(book=self.book, user=self.other, rating=4, text="Чужой отзыв на книгу.")
        self.list_url = reverse("review-list")
        self.payload = {"book": self.book.pk, "rating": 5, "text": "Отличная книга, рекомендую."}

    # --- создание и владелец ---
    def test_reader_can_create_review(self):
        self.client.force_authenticate(self.reader)
        response = self.client.post(self.list_url, self.payload, format="json")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["user"], "reader")

    def test_owner_is_taken_from_auth_not_from_request(self):
        self.client.force_authenticate(self.reader)
        response = self.client.post(self.list_url, {**self.payload, "user": "other"}, format="json")
        self.assertEqual(response.status_code, 201)
        self.assertTrue(Review.objects.filter(book=self.book, user=self.reader).exists())

    def test_anonymous_cannot_create_review(self):
        response = self.client.post(self.list_url, self.payload, format="json")
        self.assertEqual(response.status_code, 401)

    # --- валидация ---
    def test_second_review_for_same_book_is_rejected(self):
        self.client.force_authenticate(self.reader)
        self.client.post(self.list_url, self.payload, format="json")
        response = self.client.post(self.list_url, self.payload, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("non_field_errors", response.json()["error"]["fields"])

    def test_rating_must_be_between_1_and_5(self):
        self.client.force_authenticate(self.reader)
        for bad_rating in (0, 6, "abc"):
            response = self.client.post(self.list_url, {**self.payload, "rating": bad_rating}, format="json")
            self.assertEqual(response.status_code, 400, bad_rating)
            self.assertIn("rating", response.json()["error"]["fields"])

    def test_too_short_text_is_rejected(self):
        self.client.force_authenticate(self.reader)
        response = self.client.post(self.list_url, {**self.payload, "text": "ok"}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("text", response.json()["error"]["fields"])

    # --- права на чужие отзывы ---
    def test_reader_cannot_edit_foreign_review(self):
        self.client.force_authenticate(self.reader)
        response = self.client.patch(reverse("review-detail", args=[self.foreign.pk]), {"rating": 1}, format="json")
        self.assertEqual(response.status_code, 403)

    def test_reader_cannot_delete_foreign_review(self):
        self.client.force_authenticate(self.reader)
        response = self.client.delete(reverse("review-detail", args=[self.foreign.pk]))
        self.assertEqual(response.status_code, 403)

    def test_owner_can_edit_own_review(self):
        self.client.force_authenticate(self.other)
        response = self.client.patch(reverse("review-detail", args=[self.foreign.pk]), {"rating": 5}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["rating"], 5)

    def test_librarian_can_delete_but_not_edit_foreign_review(self):
        self.client.force_authenticate(self.librarian)
        url = reverse("review-detail", args=[self.foreign.pk])
        self.assertEqual(self.client.patch(url, {"rating": 1}, format="json").status_code, 403)
        self.assertEqual(self.client.delete(url).status_code, 204)


class ReviewLikesApiTests(APITestCase):
    """v2: лайки рецензий («полезная рецензия») и сортировка по ним."""

    def setUp(self):
        self.reader = make_user("reader")
        self.author_user = make_user("author")
        self.third = make_user("third")
        self.librarian = make_user("librarian", staff=True)
        writer = Author.objects.create(first_name="Лев", last_name="Толстой")
        self.book = Book.objects.create(title="Война и мир", author=writer, isbn="9780000000001", published_year=1869)
        self.review = Review.objects.create(
            book=self.book, user=self.author_user, rating=5, text="Отличная книга, рекомендую."
        )
        self.like_url = reverse("review-like", args=[self.review.pk])

    # --- переключатель ---
    def test_reader_can_like_review(self):
        self.client.force_authenticate(self.reader)
        response = self.client.post(self.like_url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"liked": True, "likes_count": 1})
        self.assertTrue(self.review.likes.filter(pk=self.reader.pk).exists())

    def test_second_request_removes_like(self):
        self.client.force_authenticate(self.reader)
        self.client.post(self.like_url)
        response = self.client.post(self.like_url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"liked": False, "likes_count": 0})
        self.assertEqual(self.review.likes.count(), 0)

    def test_likes_of_different_users_are_independent(self):
        self.client.force_authenticate(self.reader)
        self.client.post(self.like_url)
        self.client.force_authenticate(self.third)
        self.assertEqual(self.client.post(self.like_url).json()["likes_count"], 2)
        self.client.force_authenticate(self.reader)
        self.assertEqual(self.client.post(self.like_url).json(), {"liked": False, "likes_count": 1})
        self.assertEqual(list(self.review.likes.all()), [self.third])

    def test_librarian_can_like_review(self):
        self.client.force_authenticate(self.librarian)
        self.assertEqual(self.client.post(self.like_url).status_code, 200)

    # --- доступ ---
    def test_anonymous_cannot_like(self):
        response = self.client.post(self.like_url)
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["error"]["code"], "not_authenticated")
        self.assertEqual(self.review.likes.count(), 0)

    def test_author_cannot_like_own_review(self):
        self.client.force_authenticate(self.author_user)
        response = self.client.post(self.like_url)
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["error"]["code"], "permission_denied")
        self.assertEqual(self.review.likes.count(), 0)

    def test_like_of_unknown_review_returns_404(self):
        self.client.force_authenticate(self.reader)
        self.assertEqual(self.client.post(reverse("review-like", args=[9999])).status_code, 404)

    def test_like_endpoint_accepts_only_post(self):
        self.client.force_authenticate(self.reader)
        self.assertEqual(self.client.get(self.like_url).status_code, 405)

    # --- данные в ответе ---
    def test_review_contains_likes_count_and_liked_by_me(self):
        self.review.likes.add(self.reader)
        url = reverse("review-detail", args=[self.review.pk])
        self.client.force_authenticate(self.reader)
        data = self.client.get(url).json()
        self.assertEqual((data["likes_count"], data["liked_by_me"]), (1, True))
        self.client.force_authenticate(self.third)
        data = self.client.get(url).json()
        self.assertEqual((data["likes_count"], data["liked_by_me"]), (1, False))
        self.client.force_authenticate(None)
        data = self.client.get(url).json()
        self.assertEqual((data["likes_count"], data["liked_by_me"]), (1, False))

    def test_new_review_starts_with_zero_likes(self):
        self.client.force_authenticate(self.reader)
        payload = {"book": self.book.pk, "rating": 4, "text": "Хорошая книга, читается легко."}
        data = self.client.post(reverse("review-list"), payload, format="json").json()
        self.assertEqual((data["likes_count"], data["liked_by_me"]), (0, False))

    def test_editing_review_keeps_its_likes(self):
        self.review.likes.add(self.reader, self.third)
        self.client.force_authenticate(self.author_user)
        response = self.client.patch(reverse("review-detail", args=[self.review.pk]), {"rating": 4}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["likes_count"], 2)
        self.assertEqual(self.review.likes.count(), 2)

    def test_likes_are_removed_together_with_review(self):
        self.review.likes.add(self.reader)
        self.review.delete()
        self.assertEqual(Review.likes.through.objects.count(), 0)
        self.assertTrue(User.objects.filter(pk=self.reader.pk).exists())

    # --- сортировка по полезности ---
    def test_list_can_be_sorted_by_likes(self):
        other_book = Book.objects.create(
            title="Анна Каренина", author=self.book.author, isbn="9780000000002", published_year=1878
        )
        quiet = Review.objects.create(book=other_book, user=self.author_user, rating=4, text="Неплохо, но длинновато.")
        self.review.likes.add(self.reader, self.third)
        url = reverse("review-list")
        popular_first = [item["id"] for item in self.client.get(url, {"ordering": "-likes_count"}).json()["results"]]
        self.assertEqual(popular_first, [self.review.pk, quiet.pk])
        popular_last = [item["id"] for item in self.client.get(url, {"ordering": "likes_count"}).json()["results"]]
        self.assertEqual(popular_last, [quiet.pk, self.review.pk])

    def test_book_reviews_route_can_be_sorted_by_likes(self):
        newer = Review.objects.create(book=self.book, user=self.third, rating=3, text="Средне, ожидал большего.")
        newest = Review.objects.create(book=self.book, user=self.reader, rating=4, text="Понравилось, но местами долго.")
        newer.likes.add(self.reader, self.librarian)
        url = reverse("book-reviews", args=[self.book.pk])
        by_likes = [item["id"] for item in self.client.get(url, {"ordering": "-likes_count"}).json()["results"]]
        self.assertEqual(by_likes[0], newer.pk)
        default = [item["id"] for item in self.client.get(url).json()["results"]]
        self.assertEqual(default, [newest.pk, newer.pk, self.review.pk])  # по умолчанию: новые сверху


@override_settings(MEDIA_ROOT=TEST_MEDIA_ROOT)
class SeedDemoTests(TestCase):
    """seed_demo: 14 авторов, 42 книги на трёх языках, 6 пользователей, отзывы, лайки и полки."""

    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo", stdout=StringIO())

    def test_creates_expected_amount_of_data(self):
        self.assertEqual(Author.objects.count(), 14)
        self.assertEqual(Book.objects.count(), 42)
        self.assertEqual(User.objects.count(), 6)
        self.assertGreaterEqual(Review.objects.count(), 35)
        self.assertGreaterEqual(Review.likes.through.objects.count(), 30)

    def test_books_are_spread_over_three_languages(self):
        counts = {code: Book.objects.filter(language=code).count() for code in ("ru", "kk", "en")}
        self.assertEqual(counts, {"ru": 22, "kk": 8, "en": 12})

    def test_every_book_has_all_new_fields_filled(self):
        for book in Book.objects.all():
            self.assertTrue(book.genre, book.title)
            self.assertTrue(book.pages, book.title)
            self.assertTrue(book.publisher, book.title)
            self.assertTrue(book.age_rating, book.title)

    def test_all_seeded_objects_pass_model_and_isbn_validation(self):
        from apps.books.validators import validate_isbn13

        for book in Book.objects.all():
            book.full_clean()
            validate_isbn13(book.isbn)
        for author in Author.objects.all():
            author.full_clean()
            self.assertTrue(author.country, author)
            self.assertTrue(author.birth_year, author)

    def test_authors_include_kazakh_classics_world_literature_and_it(self):
        kazakh = set(Author.objects.filter(country="Казахстан").values_list("last_name", flat=True))
        self.assertEqual(kazakh, {"Ауэзов", "Есенберлин", "Кунанбаев"})
        self.assertTrue(Author.objects.filter(last_name="Толстой").exists())
        it_books = Book.objects.filter(genre="programming")
        self.assertEqual({book.author.last_name for book in it_books}, {"Мартин", "Фаулер"})

    def test_demo_users_and_roles(self):
        librarian = User.objects.get(username="librarian")
        self.assertTrue(librarian.is_staff)
        self.assertTrue(librarian.check_password("Demo12345!"))
        self.assertEqual(User.objects.filter(is_staff=False).count(), 5)

    def test_reviewers_have_the_book_marked_as_read(self):
        from apps.bookshelf.models import BookshelfItem

        for review in Review.objects.select_related("user", "book"):
            item = BookshelfItem.objects.get(user=review.user, book=review.book)
            self.assertEqual(item.status, "read", review)

    def test_every_user_has_books_on_the_shelf_and_all_statuses_are_used(self):
        from apps.bookshelf.models import BookshelfItem

        for user in User.objects.all():
            self.assertTrue(BookshelfItem.objects.filter(user=user).exists(), user)
        self.assertEqual(
            set(BookshelfItem.objects.values_list("status", flat=True)), {"want_to_read", "reading", "read"}
        )

    def test_second_run_does_not_create_duplicates(self):
        from apps.bookshelf.models import BookshelfItem

        before = (
            Author.objects.count(), Book.objects.count(), User.objects.count(), Review.objects.count(),
            Review.likes.through.objects.count(), BookshelfItem.objects.count(),
        )
        call_command("seed_demo", stdout=StringIO())
        after = (
            Author.objects.count(), Book.objects.count(), User.objects.count(), Review.objects.count(),
            Review.likes.through.objects.count(), BookshelfItem.objects.count(),
        )
        self.assertEqual(before, after)

    # --- версия 3: обложки, цитаты, прогресс ---
    def test_every_book_gets_a_generated_600x900_cover(self):
        for book in Book.objects.all():
            self.assertEqual(book.cover.name, f"covers/{book.isbn}.png", book.title)
            path = Path(TEST_MEDIA_ROOT) / book.cover.name
            self.assertTrue(path.exists(), book.title)
            with Image.open(path) as image:
                self.assertEqual(image.size, (600, 900), book.title)
            self.assertEqual(book.get_cover_url(), f"/media/covers/{book.isbn}.png")

    def test_second_run_keeps_existing_cover_files(self):
        path = Path(TEST_MEDIA_ROOT) / "covers" / "9780000000001.png"
        before = path.stat().st_mtime_ns
        call_command("seed_demo", stdout=StringIO())
        self.assertEqual(path.stat().st_mtime_ns, before)

    def test_manually_uploaded_cover_is_not_overwritten(self):
        book = Book.objects.get(isbn="9780000000002")
        Book.objects.filter(pk=book.pk).update(cover="covers/custom-upload.png")
        call_command("seed_demo", stdout=StringIO())
        book.refresh_from_db()
        self.assertEqual(book.cover.name, "covers/custom-upload.png")

    def test_fifteen_books_have_two_or_three_quotes(self):
        from django.db.models import Count

        counts = list(Book.objects.annotate(n=Count("quotes")).filter(n__gt=0).values_list("n", flat=True))
        self.assertEqual(len(counts), 15)
        self.assertTrue(all(2 <= n <= 3 for n in counts), counts)
        for quote in BookQuote.objects.select_related("book"):
            self.assertTrue(quote.text)
            self.assertLessEqual(quote.page, quote.book.pages, quote.book.title)

    def test_quotes_are_not_duplicated_on_second_run(self):
        before = BookQuote.objects.count()
        call_command("seed_demo", stdout=StringIO())
        self.assertEqual(BookQuote.objects.count(), before)

    def test_reading_items_have_progress(self):
        from apps.bookshelf.models import BookshelfItem

        reading = BookshelfItem.objects.filter(status="reading")
        self.assertEqual(reading.count(), 9)
        for item in reading:
            self.assertGreater(item.current_page, 0, item)
            self.assertLess(item.progress_percent, 100, item)
        read_item = BookshelfItem.objects.select_related("book").filter(status="read", book__pages__isnull=False).first()
        self.assertEqual(read_item.current_page, read_item.book.pages)

    def test_api_filters_work_on_seeded_data(self):
        books = reverse("book-list")
        self.assertEqual(self.client.get(books, {"language": "kk"}).json()["count"], 8)
        self.assertEqual(self.client.get(books, {"language": "en"}).json()["count"], 12)
        self.assertEqual(self.client.get(books, {"genre": "programming"}).json()["count"], 4)
        self.assertEqual(
            self.client.get(books, {"pages_from": 900}).json()["count"], Book.objects.filter(pages__gte=900).count()
        )
        self.assertEqual(
            self.client.get(books, {"language": "kk", "age_rating": "16+"}).json()["count"],
            Book.objects.filter(language="kk", age_rating="16+").count(),
        )

    def test_api_orders_seeded_books_by_rating(self):
        best = Review.objects.values("book").annotate(avg=Avg("rating")).order_by("-avg").first()["avg"]
        first = self.client.get(reverse("book-list"), {"ordering": "-avg_rating"}).json()["results"][0]
        self.assertEqual(first["avg_rating"], round(best, 2))

    def test_api_orders_seeded_reviews_by_likes(self):
        from collections import Counter

        from apps.reviews.management.commands._demo_data import LIKES

        most_likes = max(Counter((author, title) for _, author, title in LIKES).values())
        first = self.client.get(reverse("review-list"), {"ordering": "-likes_count"}).json()["results"][0]
        self.assertEqual(first["likes_count"], most_likes)


@override_settings(MEDIA_ROOT=TEST_MEDIA_ROOT)
class SeedDemoUpgradeTests(TestCase):
    """Данные недели 13 (без языка, жанра и страниц) обновляются, а не дублируются."""

    def test_week13_book_and_author_are_updated_in_place(self):
        author = Author.objects.create(first_name="Мухтар", last_name="Ауэзов")
        book = Book.objects.create(title="Путь Абая", author=author, isbn="9780000000001", published_year=1942)
        call_command("seed_demo", stdout=StringIO())
        self.assertEqual(Book.objects.filter(isbn="9780000000001").count(), 1)
        self.assertEqual(Author.objects.filter(last_name="Ауэзов").count(), 1)
        book.refresh_from_db()
        author.refresh_from_db()
        self.assertEqual((book.pages, book.genre, book.language), (1296, "classic", "ru"))
        self.assertEqual((author.country, author.birth_year), ("Казахстан", 1897))

    def test_no_covers_option_skips_image_generation(self):
        call_command("seed_demo", "--no-covers", stdout=StringIO())
        self.assertFalse(Book.objects.exclude(cover="").exists())

    def test_custom_password_option(self):
        call_command("seed_demo", "--password=Custom12345!", stdout=StringIO())
        self.assertTrue(User.objects.get(username="aigerim").check_password("Custom12345!"))

    def test_rerun_keeps_status_changed_by_user(self):
        from apps.bookshelf.models import BookshelfItem

        call_command("seed_demo", stdout=StringIO())
        item = BookshelfItem.objects.get(user__username="aigerim", book__title="Идиот")
        item.status = "read"
        item.save()
        call_command("seed_demo", stdout=StringIO())
        item.refresh_from_db()
        self.assertEqual(item.status, "read")


class ReviewSectionPageTests(TestCase):
    """Страница книги: кнопка «Полезно 👍» со счётчиком и порядок отзывов."""

    def setUp(self):
        self.viewer = make_user("viewer")
        self.first_author = make_user("first_author")
        self.second_author = make_user("second_author")
        writer = Author.objects.create(first_name="Лев", last_name="Толстой")
        self.book = Book.objects.create(title="Война и мир", author=writer, isbn="9780000000001", published_year=1869)
        self.first = Review.objects.create(
            book=self.book, user=self.first_author, rating=5, text="Первый отзыв: книга очень понравилась."
        )
        self.second = Review.objects.create(
            book=self.book, user=self.second_author, rating=3, text="Второй отзыв: читается тяжеловато."
        )
        self.first.likes.add(self.viewer, self.second_author)
        self.url = self.book.get_absolute_url()

    def like_url(self, review):
        return reverse("review-like", args=[review.pk])

    def test_every_review_has_like_button_with_counter(self):
        html = self.client.get(self.url).content.decode()
        self.assertIn(f'data-like-url="{self.like_url(self.first)}"', html)
        self.assertIn(f'data-like-url="{self.like_url(self.second)}"', html)
        self.assertIn('<span class="like-btn__count">2</span>', html)
        self.assertIn('<span class="like-btn__count">0</span>', html)
        self.assertIn("Полезно 👍", html)

    def test_button_is_pressed_only_for_reviews_liked_by_current_user(self):
        import re

        self.client.login(username="viewer", password=PASSWORD)
        html = self.client.get(self.url).content.decode()
        pressed = rf'data-like-url="{re.escape(self.like_url(self.first))}"\s+aria-pressed="true"'
        not_pressed = rf'data-like-url="{re.escape(self.like_url(self.second))}"\s+aria-pressed="false"'
        self.assertRegex(html, pressed)
        self.assertRegex(html, not_pressed)

    def test_own_review_button_is_disabled_and_has_no_endpoint(self):
        self.client.login(username="first_author", password=PASSWORD)
        html = self.client.get(self.url).content.decode()
        self.assertNotIn(self.like_url(self.first), html)
        self.assertIn(self.like_url(self.second), html)
        self.assertIn("Нельзя отмечать собственную рецензию", html)

    def test_reviews_are_newest_first_by_default(self):
        html = self.client.get(self.url).content.decode()
        self.assertLess(html.index("Второй отзыв"), html.index("Первый отзыв"))

    def test_helpful_sort_puts_most_liked_review_first(self):
        html = self.client.get(self.url, {"rsort": "likes"}).content.decode()
        self.assertLess(html.index("Первый отзыв"), html.index("Второй отзыв"))
        self.assertIn("rsort=likes", html)

    def test_sort_switch_is_hidden_for_single_review(self):
        self.second.delete()
        self.assertNotIn("rsort=likes", self.client.get(self.url).content.decode())


@override_settings(MEDIA_ROOT=TEST_MEDIA_ROOT)
class SeededSitePagesTest(TestCase):
    """Все страницы сайта открываются на демо-данных (шаблоны, теги и фильтры работают вместе)."""

    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo", stdout=StringIO())

    def check(self, url, status=200):
        response = self.client.get(url)
        self.assertEqual(response.status_code, status, url)
        return response

    def test_public_pages(self):
        book = Book.objects.get(title="Путь Абая")
        author = book.author
        for url in (
            reverse("books:home"), reverse("books:book_list"), reverse("books:author_list"),
            book.get_absolute_url(), author.get_absolute_url(),
            f"{reverse('books:book_list')}?language=kk&genre=classic&rating=4&sort=rating",
            f"{reverse('books:book_list')}?age_rating=16+&page=2",
        ):
            self.check(url)

    def test_detail_of_seeded_book_has_reviews_likes_and_similar_books(self):
        book = Book.objects.get(title="Путь Абая")
        response = self.check(book.get_absolute_url())
        self.assertContains(response, "Отзывы читателей")
        self.assertContains(response, "Похожие книги")
        self.assertLessEqual(len(response.context["similar_books"]), 4)
        self.assertContains(response, "Полезно 👍")

    def test_profile_of_seeded_reader_shows_shelf_and_reviews(self):
        self.client.login(username="aigerim", password="Demo12345!")
        response = self.check(reverse("users:profile"))
        from apps.bookshelf.models import BookshelfItem

        self.assertEqual(response.context["shelf_total"], BookshelfItem.objects.filter(user__username="aigerim").count())
        self.assertEqual(response.context["reviews_total"], Review.objects.filter(user__username="aigerim").count())
        self.assertContains(response, "Читала за три вечера.")

    def test_catalog_filters_return_expected_counts(self):
        response = self.check(f"{reverse('books:book_list')}?language=kk")
        self.assertEqual(response.context["page_obj"].paginator.count, 8)
        response = self.check(f"{reverse('books:book_list')}?genre=programming")
        self.assertEqual(response.context["page_obj"].paginator.count, 4)
