import django_filters
from django.db.models import F
from rest_framework.filters import BaseFilterBackend, OrderingFilter

from ..models import Book
from ..search import icontains_any


class BookFilter(django_filters.FilterSet):
    """
    ?author=<id>, ?published_year=<год>, ?year_from=<год>&year_to=<год>,
    ?language=ru|kk|en, ?genre=<код>, ?age_rating=0+|6+|12+|16+|18+,
    ?pages_from=<число>&pages_to=<число>.
    """

    language = django_filters.ChoiceFilter(choices=Book.Language.choices)
    genre = django_filters.ChoiceFilter(choices=Book.Genre.choices)
    age_rating = django_filters.ChoiceFilter(choices=Book.AgeRating.choices)
    year_from = django_filters.NumberFilter(field_name="published_year", lookup_expr="gte")
    year_to = django_filters.NumberFilter(field_name="published_year", lookup_expr="lte")
    pages_from = django_filters.NumberFilter(field_name="pages", lookup_expr="gte")
    pages_to = django_filters.NumberFilter(field_name="pages", lookup_expr="lte")

    class Meta:
        model = Book
        fields = ["author", "published_year", "language", "genre", "age_rating"]

    def __init__(self, data=None, *args, **kwargs):
        # В адресе «+» читается как пробел: ?age_rating=12+ приходит как «12 ». Приводим к «12+»; «12» тоже принимаем.
        if data is not None and "age_rating" in data:
            data = data.copy()
            value = data["age_rating"].replace(" ", "+")
            data["age_rating"] = f"{value}+" if value.isdigit() else value
        super().__init__(data, *args, **kwargs)


class CaseInsensitiveSearchFilter(BaseFilterBackend):
    """?search=<текст>: поиск по полям `search_fields` без учёта регистра (в том числе кириллицы)."""

    search_param = "search"

    def filter_queryset(self, request, queryset, view):
        fields = getattr(view, "search_fields", None)
        term = request.query_params.get(self.search_param, "").strip()
        if not fields or not term:
            return queryset
        return queryset.filter(icontains_any(fields, term))


class NullsLastOrderingFilter(OrderingFilter):
    """
    ?ordering=-avg_rating: то же, что OrderingFilter, но записи без значения (книга без отзывов, неизвестное число страниц)
    всегда идут в конце. Без этого SQLite и PostgreSQL по-разному ставят NULL при сортировке по убыванию.
    В конец добавляется pk, чтобы порядок на страницах пагинации был стабильным.
    """

    def filter_queryset(self, request, queryset, view):
        ordering = self.get_ordering(request, queryset, view)
        if not ordering:
            return queryset
        expressions = []
        for term in ordering:
            field = F(term.lstrip("-"))
            expressions.append(field.desc(nulls_last=True) if term.startswith("-") else field.asc(nulls_last=True))
        return queryset.order_by(*expressions, "pk")
