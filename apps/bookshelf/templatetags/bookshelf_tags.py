from django import template

from ..models import BookshelfItem, progress_percent_for

register = template.Library()


@register.inclusion_tag("bookshelf/_shelf_control.html", takes_context=True)
def shelf_control(context, book, variant="card"):
    """
    Кнопка «Моя полка»: выбор статуса чтения без перезагрузки страницы (static/js/shelf.js).
    variant: "card" (выпадающий список для карточки) или "detail" (кнопки для страницы книги).
    Полка пользователя читается одним запросом на страницу и кладётся в кеш запроса.
    """
    request = context["request"]
    user = request.user
    entry = None
    if user.is_authenticated:
        cache = getattr(request, "_shelf_cache", None)
        if cache is None:
            rows = BookshelfItem.objects.filter(user=user).values_list("book_id", "pk", "status", "current_page")
            cache = {
                book_id: {"id": pk, "status": status, "current_page": page}
                for book_id, pk, status, page in rows
            }
            request._shelf_cache = cache
        entry = cache.get(book.pk)
    return {
        "book": book,
        "item": entry,
        "current": entry["status"] if entry else "",
        "current_page": entry["current_page"] if entry else 0,
        "pages": book.pages,
        "progress": progress_percent_for(entry["status"], entry["current_page"], book.pages) if entry else 0,
        "variant": variant,
        "statuses": BookshelfItem.Status.choices,
        "request": request,
        "authenticated": user.is_authenticated,
    }
