"""Аналитика читателя: считается по записям книжной полки пользователя."""
from collections import Counter

from apps.books.models import Book

from .models import BookshelfItem


def reading_stats(user) -> dict:
    """
    Статистика пользователя:
      books_read      — сколько книг прочитано;
      pages_read      — прочитано страниц (целые страницы прочитанных книг + текущие страницы остальных);
      active_books    — сколько книг читается сейчас;
      avg_progress    — средний прогресс (%) по книгам «Читаю сейчас», 0.0 если таких нет;
      favorite_genre  — самый частый жанр среди прочитанных ({"code", "label"}); если ничего не прочитано — среди всей полки;
      shelf_total     — всего книг на полке.
    """
    items = list(BookshelfItem.objects.filter(user=user).select_related("book"))
    read = [item for item in items if item.status == BookshelfItem.Status.READ]
    active = [item for item in items if item.status == BookshelfItem.Status.READING]

    pages_read = sum(
        (item.book.pages or item.current_page) if item.status == BookshelfItem.Status.READ else item.current_page
        for item in items
    )
    avg_progress = round(sum(item.progress_percent for item in active) / len(active), 1) if active else 0.0

    pool = read or items
    counts = Counter(item.book.genre for item in pool if item.book.genre)
    favorite = None
    if counts:
        code = sorted(counts.items(), key=lambda pair: (-pair[1], pair[0]))[0][0]  # при равенстве — по коду жанра
        favorite = {"code": code, "label": dict(Book.Genre.choices).get(code, code)}

    return {
        "books_read": len(read),
        "pages_read": pages_read,
        "active_books": len(active),
        "avg_progress": avg_progress,
        "favorite_genre": favorite,
        "shelf_total": len(items),
    }
