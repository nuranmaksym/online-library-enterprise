import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    """v2: книжная полка пользователя («Моя полка»)."""

    initial = True

    dependencies = [
        ("books", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="BookshelfItem",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("want_to_read", "Хочу прочитать"),
                            ("reading", "Читаю сейчас"),
                            ("read", "Прочитано"),
                        ],
                        default="want_to_read",
                        max_length=20,
                        verbose_name="Статус чтения",
                    ),
                ),
                ("added_at", models.DateTimeField(auto_now_add=True, verbose_name="Добавлена")),
                ("updated_at", models.DateTimeField(auto_now=True, verbose_name="Изменена")),
                (
                    "book",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="shelf_items",
                        to="books.book",
                        verbose_name="Книга",
                    ),
                ),
                (
                    "user",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="bookshelf_items",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="Пользователь",
                    ),
                ),
            ],
            options={
                "verbose_name": "Позиция на полке",
                "verbose_name_plural": "Книжная полка",
                "ordering": ["-updated_at"],
            },
        ),
        migrations.AddConstraint(
            model_name="bookshelfitem",
            constraint=models.UniqueConstraint(
                fields=("user", "book"), name="unique_bookshelf_item_per_user_per_book"
            ),
        ),
    ]
