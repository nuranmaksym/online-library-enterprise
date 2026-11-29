from django import template

from ..forms import ReviewForm
from ..models import Review

register = template.Library()


@register.inclusion_tag("reviews/_stars.html")
def stars(value):
    """Пять иконок-звёзд по числовой оценке (допускаются половинки)."""
    try:
        value = float(value or 0)
    except (TypeError, ValueError):
        value = 0.0
    icons = []
    for i in range(1, 6):
        if value >= i - 0.25:
            icons.append("bi-star-fill")
        elif value >= i - 0.75:
            icons.append("bi-star-half")
        else:
            icons.append("bi-star")
    return {"icons": icons, "value": value}


@register.inclusion_tag("reviews/_section.html", takes_context=True)
def review_section(context, book):
    """Блок отзывов и форма на странице книги: модуль рецензий подключается одной строкой."""
    request = context["request"]
    user = request.user
    by_likes = request.GET.get("rsort") == "likes"
    ordering = ("-likes_count", "-created_at", "-pk") if by_likes else ("-created_at", "-pk")
    reviews = list(Review.objects.filter(book=book).select_related("user").with_likes(user).order_by(*ordering))
    total = len(reviews)
    user_review = None
    if user.is_authenticated:
        user_review = next((r for r in reviews if r.user_id == user.id), None)
    return {
        "book": book,
        "reviews": reviews,
        "total": total,
        "avg": (sum(r.rating for r in reviews) / total) if total else None,
        "rating_sum": sum(r.rating for r in reviews),
        "user_review": user_review,
        "by_likes": by_likes,
        "form": ReviewForm() if user.is_authenticated and user_review is None else None,
        "request": request,
        "csrf_token": context.get("csrf_token"),
    }


@register.inclusion_tag("reviews/_user_reviews.html")
def user_reviews(user):
    """Список отзывов пользователя (для страницы профиля)."""
    reviews = (
        Review.objects.filter(user=user)
        .select_related("book", "book__author")
        .with_likes(user)
        .order_by("-created_at", "-pk")
    )
    return {"reviews": reviews}
