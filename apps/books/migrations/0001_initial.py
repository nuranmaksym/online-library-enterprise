import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    """Состояние моделей на неделе 13 (до расширения v2)."""

    initial = True

    dependencies = []

    operations = [
        migrations.CreateModel(
            name="Author",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("first_name", models.CharField(max_length=100, verbose_name="Имя")),
                ("last_name", models.CharField(max_length=100, verbose_name="Фамилия")),
                ("biography", models.TextField(blank=True, verbose_name="Биография")),
                ("birth_date", models.DateField(blank=True, null=True, verbose_name="Дата рождения")),
                ("created_at", models.DateTimeField(auto_now_add=True, verbose_name="Создан")),
            ],
            options={
                "verbose_name": "Автор",
                "verbose_name_plural": "Авторы",
                "ordering": ["last_name", "first_name"],
            },
        ),
        migrations.CreateModel(
            name="Book",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("title", models.CharField(max_length=255, verbose_name="Название")),
                ("description", models.TextField(blank=True, verbose_name="Описание")),
                (
                    "isbn",
                    models.CharField(
                        help_text="10 или 13 цифр, дефисы допускаются",
                        max_length=17,
                        unique=True,
                        verbose_name="ISBN",
                    ),
                ),
                ("published_year", models.PositiveSmallIntegerField(verbose_name="Год издания")),
                ("cover", models.ImageField(blank=True, upload_to="books/covers/", verbose_name="Обложка")),
                ("created_at", models.DateTimeField(auto_now_add=True, verbose_name="Добавлена")),
                (
                    "author",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="books",
                        to="books.author",
                        verbose_name="Автор",
                    ),
                ),
            ],
            options={
                "verbose_name": "Книга",
                "verbose_name_plural": "Книги",
                "ordering": ["title"],
            },
        ),
    ]
