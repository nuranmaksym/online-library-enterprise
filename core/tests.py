from io import StringIO

from django.apps import apps
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse


class MigrationsTests(TestCase):
    def test_models_and_migrations_are_in_sync(self):
        """
        Если изменить модель и забыть `makemigrations`, на чистой базе (например, в Docker на неделе 15)
        появятся ошибки. Тест падает, когда в моделях есть изменения без миграции.
        """
        output = StringIO()
        try:
            call_command("makemigrations", check=True, dry_run=True, interactive=False, stdout=output, stderr=output)
        except SystemExit:
            self.fail("Есть изменения моделей без миграций. Выполните `python manage.py makemigrations`.\n" + output.getvalue())


class ProjectConfigTests(TestCase):
    def test_all_modules_are_installed(self):
        for label in ("users", "books", "reviews", "bookshelf"):
            self.assertTrue(apps.is_installed(f"apps.{label}"), label)

    def test_new_api_routes_are_connected(self):
        self.assertEqual(reverse("bookshelf-list"), "/api/bookshelf/")
        self.assertEqual(reverse("bookshelf-summary"), "/api/bookshelf/summary/")
        self.assertEqual(reverse("review-like", args=[1]), "/api/reviews/1/like/")
