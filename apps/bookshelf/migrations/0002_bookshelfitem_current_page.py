from django.db import migrations, models


def fill_current_page_for_read_books(apps, schema_editor):
    """Уже прочитанные книги считаются прочитанными целиком."""
    BookshelfItem = apps.get_model("bookshelf", "BookshelfItem")
    items = list(
        BookshelfItem.objects.filter(status="read", book__pages__isnull=False).select_related("book")
    )
    for item in items:
        item.current_page = item.book.pages
    BookshelfItem.objects.bulk_update(items, ["current_page"], batch_size=500)


class Migration(migrations.Migration):
    """v3: трекер прогресса чтения (текущая страница)."""

    dependencies = [
        ("bookshelf", "0001_initial"),
        ("books", "0002_book_author_extra_fields"),
    ]

    operations = [
        migrations.AddField(
            model_name="bookshelfitem",
            name="current_page",
            field=models.PositiveIntegerField(default=0, verbose_name="Текущая страница"),
        ),
        migrations.RunPython(fill_current_page_for_read_books, migrations.RunPython.noop),
    ]
