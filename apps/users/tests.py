from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APITestCase

User = get_user_model()
PASSWORD = "StrongPass123!"


class AuthApiTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="reader", email="reader@example.com", password=PASSWORD)
        self.register_url = reverse("api-register")

    def register(self, **overrides):
        data = {"username": "newbie", "email": "newbie@example.com", "password": PASSWORD, **overrides}
        return self.client.post(self.register_url, data, format="json")

    def test_registration_hashes_password(self):
        response = self.register()
        self.assertEqual(response.status_code, 201)
        self.assertNotIn("password", response.json())
        user = User.objects.get(username="newbie")
        self.assertNotEqual(user.password, PASSWORD)
        self.assertTrue(user.check_password(PASSWORD))

    def test_registration_rejects_weak_password(self):
        response = self.register(password="12345678")
        self.assertEqual(response.status_code, 400)
        self.assertIn("password", response.json()["error"]["fields"])

    def test_registration_rejects_duplicate_username_and_email(self):
        self.assertEqual(self.register(username="reader").status_code, 400)
        self.assertEqual(self.register(email="READER@example.com").status_code, 400)

    def test_token_is_issued_for_valid_credentials(self):
        response = self.client.post(reverse("token-obtain"), {"username": "reader", "password": PASSWORD}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertIn("access", response.json())

    def test_profile_requires_authentication(self):
        self.assertEqual(self.client.get(reverse("api-me")).status_code, 401)
        self.client.force_authenticate(self.user)
        response = self.client.get(reverse("api-me"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["username"], "reader")


class SiteAuthTests(TestCase):
    ajax = {"HTTP_X_REQUESTED_WITH": "XMLHttpRequest"}

    def test_register_form_returns_json_errors_for_ajax(self):
        data = {"username": "x", "email": "not-an-email", "password1": "a", "password2": "b"}
        response = self.client.post(reverse("users:register"), data, **self.ajax)
        self.assertEqual(response.status_code, 400)
        error = response.json()["error"]
        self.assertEqual(error["code"], "validation_error")
        self.assertIn("email", error["fields"])

    def test_login_with_wrong_password_returns_json_error(self):
        response = self.client.post(reverse("users:login"), {"username": "nobody", "password": "wrong"}, **self.ajax)
        self.assertEqual(response.status_code, 400)
        self.assertIn("__all__", response.json()["error"]["fields"])

    def test_role_labels(self):
        reader = User.objects.create_user(username="r", email="r@example.com", password=PASSWORD)
        librarian = User.objects.create_user(username="l", email="l@example.com", password=PASSWORD, is_staff=True)
        self.assertEqual(reader.role_label, "Читатель")
        self.assertEqual(librarian.role_label, "Библиотекарь")
        self.assertFalse(reader.is_librarian)
        self.assertTrue(librarian.is_librarian)


class ProfilePageTests(TestCase):
    """Личный кабинет: вкладки «Хочу прочитать», «Читаю сейчас», «Прочитано» и «Мои рецензии»."""

    def setUp(self):
        from apps.books.models import Author, Book
        from apps.bookshelf.models import BookshelfItem
        from apps.reviews.models import Review

        self.user = User.objects.create_user(username="reader", email="reader@example.com", password=PASSWORD)
        self.other = User.objects.create_user(username="other", email="other@example.com", password=PASSWORD)
        author = Author.objects.create(first_name="Лев", last_name="Толстой")
        self.books = [
            Book.objects.create(title=f"Книга {n}", author=author, isbn=f"97800006000{n:02d}", published_year=2000)
            for n in range(1, 5)
        ]
        BookshelfItem.objects.create(user=self.user, book=self.books[0], status="want_to_read")
        BookshelfItem.objects.create(user=self.user, book=self.books[1], status="reading")
        BookshelfItem.objects.create(user=self.user, book=self.books[2], status="read")
        BookshelfItem.objects.create(user=self.other, book=self.books[3], status="reading")  # чужая запись
        self.review = Review.objects.create(
            book=self.books[2], user=self.user, rating=4, text="Мой личный отзыв на третью книгу."
        )
        self.review.likes.add(self.other)
        self.url = reverse("users:profile")

    def test_anonymous_is_redirected_to_login(self):
        response = self.client.get(self.url)
        self.assertRedirects(response, f"{reverse('users:login')}?next={self.url}")

    def test_profile_has_four_tabs(self):
        self.client.login(username="reader", password=PASSWORD)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        for label in ("Хочу прочитать", "Читаю сейчас", "Прочитано", "Мои рецензии"):
            self.assertContains(response, label)
        for pane in ("pane-want_to_read", "pane-reading", "pane-read", "pane-reviews"):
            self.assertContains(response, f'id="{pane}"')

    def test_profile_has_stats_panel_with_gauges_and_tab_order(self):
        self.client.login(username="reader", password=PASSWORD)
        html = self.client.get(self.url).content.decode()
        self.assertIn("data-profile-stats", html)
        self.assertIn("data-gauge", html)
        panes = [html.index(f'id="{pane}"') for pane in ("pane-reading", "pane-want_to_read", "pane-read", "pane-reviews")]
        self.assertEqual(panes, sorted(panes))

    def test_books_are_grouped_by_status(self):
        self.client.login(username="reader", password=PASSWORD)
        tabs = {tab["key"]: tab["entries"] for tab in self.client.get(self.url).context["shelf_tabs"]}
        self.assertEqual([item.book for item in tabs["want_to_read"]], [self.books[0]])
        self.assertEqual([item.book for item in tabs["reading"]], [self.books[1]])
        self.assertEqual([item.book for item in tabs["read"]], [self.books[2]])

    def test_foreign_shelf_is_not_shown(self):
        self.client.login(username="reader", password=PASSWORD)
        response = self.client.get(self.url)
        self.assertEqual(response.context["shelf_total"], 3)
        self.assertNotContains(response, "Книга 4")

    def test_shelf_card_has_status_control_without_reload(self):
        self.client.login(username="reader", password=PASSWORD)
        html = self.client.get(self.url).content.decode()
        self.assertIn("data-shelf-item", html)
        self.assertIn("data-shelf-select", html)
        self.assertIn('data-api="/api/bookshelf/"', html)

    def test_reviews_tab_shows_own_review_with_likes(self):
        self.client.login(username="reader", password=PASSWORD)
        response = self.client.get(self.url)
        self.assertContains(response, "Мой личный отзыв на третью книгу.")
        self.assertContains(response, "Полезно 👍 1")
        self.assertEqual(response.context["reviews_total"], 1)

    def test_empty_sections_show_hint(self):
        self.client.login(username="other", password=PASSWORD)
        response = self.client.get(self.url)
        self.assertContains(response, "В разделе «Прочитано» пока пусто.")
        self.assertContains(response, "Вы пока не оставили ни одного отзыва.")
