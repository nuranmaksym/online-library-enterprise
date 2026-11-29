import apps.books.validators
import django.core.validators
from django.db import migrations, models


class Migration(migrations.Migration):
    """v2: язык, жанр, страницы, издательство, возрастной рейтинг у книги; страна и год рождения у автора."""

    dependencies = [
        ("books", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="author",
            name="country",
            field=models.CharField(blank=True, max_length=100, verbose_name="Страна"),
        ),
        migrations.AddField(
            model_name="author",
            name="birth_year",
            field=models.PositiveSmallIntegerField(
                blank=True,
                null=True,
                validators=[apps.books.validators.validate_birth_year],
                verbose_name="Год рождения",
            ),
        ),
        migrations.AddField(
            model_name="book",
            name="language",
            field=models.CharField(
                choices=[("ru", "Русский"), ("kk", "Қазақша"), ("en", "English")],
                default="ru",
                max_length=2,
                verbose_name="Язык",
            ),
        ),
        migrations.AddField(
            model_name="book",
            name="genre",
            field=models.CharField(
                blank=True,
                choices=[
                    ("classic", "Классика"),
                    ("fantasy", "Фантастика"),
                    ("popular_science", "Научпоп"),
                    ("programming", "Программирование и IT"),
                    ("history", "История"),
                    ("psychology", "Психология"),
                ],
                default="",
                max_length=20,
                verbose_name="Жанр",
            ),
        ),
        migrations.AddField(
            model_name="book",
            name="pages",
            field=models.PositiveIntegerField(
                blank=True,
                null=True,
                validators=[django.core.validators.MinValueValidator(1), django.core.validators.MaxValueValidator(10000)],
                verbose_name="Страниц",
            ),
        ),
        migrations.AddField(
            model_name="book",
            name="publisher",
            field=models.CharField(blank=True, max_length=150, verbose_name="Издательство"),
        ),
        migrations.AddField(
            model_name="book",
            name="age_rating",
            field=models.CharField(
                choices=[("0+", "0+"), ("6+", "6+"), ("12+", "12+"), ("16+", "16+"), ("18+", "18+")],
                default="0+",
                max_length=3,
                verbose_name="Возрастное ограничение",
            ),
        ),
    ]
