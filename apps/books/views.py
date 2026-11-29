from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.messages.views import SuccessMessageMixin
from django.db.models import Avg, Count, F, ProtectedError
from django.shortcuts import redirect
from django.urls import reverse, reverse_lazy
from django.views.generic import CreateView, DeleteView, DetailView, ListView, TemplateView, UpdateView

from apps.users.mixins import StaffRequiredMixin

from .forms import AuthorForm, BookForm
from .models import Author, Book
from .search import icontains_any


class ApiFormMixin:
    """Передаёт в шаблон данные, чтобы форма отправлялась в API без перезагрузки страницы."""

    api_basename = ""
    api_update_method = "PUT"
    api_flash = "Сохранено."
    success_route = ""

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        obj = getattr(self, "object", None)
        if obj is not None and obj.pk:
            context["api_url"] = reverse(f"{self.api_basename}-detail", kwargs={"pk": obj.pk})
            context["api_method"] = self.api_update_method
            context["success_pattern"] = obj.get_absolute_url()
        else:
            context["api_url"] = reverse(f"{self.api_basename}-list")
            context["api_method"] = "POST"
            context["success_pattern"] = reverse(self.success_route, kwargs={"pk": 0}).replace("/0/", "/{id}/")
        context["api_flash"] = self.api_flash
        return context


# ---------------------------------------------------------------- Главная ----
class HomeView(TemplateView):
    template_name = "home.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        books = Book.objects.select_related("author").with_rating()
        context["latest_books"] = books.order_by("-created_at", "-pk")[:4]
        context["top_books"] = books.filter(reviews_count__gt=0).order_by("-avg_rating", "-reviews_count")[:4]
        context["genres"] = Book.Genre.choices
        context["languages"] = Book.Language.choices
        context["books_total"] = Book.objects.count()
        context["authors_total"] = Author.objects.count()
        context["readers_total"] = get_user_model().objects.filter(is_active=True, is_staff=False).count()
        context["top_authors"] = (
            Author.objects.annotate(books_count=Count("books"))
            .filter(books_count__gt=0)
            .order_by("-books_count", "last_name")[:3]
        )
        return context


# ------------------------------------------------------------------ Книги ----
class BookListView(ListView):
    template_name = "books/book_list.html"
    context_object_name = "books"
    paginate_by = 8

    # ключ параметра sort -> (поле сортировки, подпись в интерфейсе)
    SORT_OPTIONS = {
        "title": ("title", "По названию"),
        "newest": ("-created_at", "Сначала новые поступления"),
        "year_desc": ("-published_year", "Год издания: сначала новые"),
        "year_asc": ("published_year", "Год издания: сначала старые"),
        "rating": ("-avg_rating", "По оценке читателей"),
        "reviews": ("-reviews_count", "По числу отзывов"),
        "pages_asc": ("pages", "Сначала короткие"),
        "pages_desc": ("-pages", "Сначала объёмные"),
    }
    # минимальная средняя оценка: значение параметра -> подпись
    RATING_OPTIONS = (("3", "от 3,0"), ("4", "от 4,0"), ("4.5", "от 4,5"))

    def _int_param(self, name):
        value = self.request.GET.get(name, "").strip()
        return int(value) if value.isdigit() else None

    def _choice_param(self, name, allowed):
        """Значение из списка допустимых или пустая строка. «12 » из адреса (плюс стал пробелом) читается как «12+»."""
        value = self.request.GET.get(name, "").strip()
        if name == "age_rating" and value.isdigit():
            value = f"{value}+"
        return value if value in allowed else ""

    def _rating_param(self):
        value = self.request.GET.get("rating", "").strip()
        return value if value in dict(self.RATING_OPTIONS) else ""

    def get_queryset(self):
        queryset = Book.objects.select_related("author").with_rating()
        query = self.request.GET.get("q", "").strip()
        if query:
            queryset = queryset.filter(
                icontains_any(("title", "author__first_name", "author__last_name"), query)
            )
        author_id = self._int_param("author")
        if author_id is not None:
            queryset = queryset.filter(author_id=author_id)
        year_from = self._int_param("year_from")
        if year_from is not None:
            queryset = queryset.filter(published_year__gte=year_from)
        year_to = self._int_param("year_to")
        if year_to is not None:
            queryset = queryset.filter(published_year__lte=year_to)
        language = self._choice_param("language", Book.Language.values)
        if language:
            queryset = queryset.filter(language=language)
        genre = self._choice_param("genre", Book.Genre.values)
        if genre:
            queryset = queryset.filter(genre=genre)
        age_rating = self._choice_param("age_rating", Book.AgeRating.values)
        if age_rating:
            queryset = queryset.filter(age_rating=age_rating)
        rating = self._rating_param()
        if rating:
            queryset = queryset.filter(avg_rating__gte=float(rating))
        field = self.SORT_OPTIONS.get(self.request.GET.get("sort"), self.SORT_OPTIONS["title"])[0]
        expression = F(field.lstrip("-"))
        # Книги без значения (без отзывов или без страниц) всегда в конце, одинаково в SQLite и PostgreSQL
        expression = expression.desc(nulls_last=True) if field.startswith("-") else expression.asc(nulls_last=True)
        return queryset.order_by(expression, "title", "pk")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        params = self.request.GET.copy()
        params.pop("page", None)
        context["q"] = self.request.GET.get("q", "").strip()
        context["querystring"] = params.urlencode()
        context["authors"] = Author.objects.all()
        context["selected_author"] = self._int_param("author")
        context["year_from"] = self._int_param("year_from")
        context["year_to"] = self._int_param("year_to")
        context["language"] = self._choice_param("language", Book.Language.values)
        context["genre"] = self._choice_param("genre", Book.Genre.values)
        context["age_rating"] = self._choice_param("age_rating", Book.AgeRating.values)
        context["rating"] = self._rating_param()
        context["language_options"] = Book.Language.choices
        context["genre_options"] = Book.Genre.choices
        context["age_options"] = Book.AgeRating.choices
        context["rating_options"] = self.RATING_OPTIONS
        context["sort"] = self.request.GET.get("sort", "title")
        context["sort_options"] = [(key, label) for key, (_, label) in self.SORT_OPTIONS.items()]
        context["filters_active"] = any(
            [
                context["q"], context["selected_author"], context["year_from"], context["year_to"],
                context["language"], context["genre"], context["age_rating"], context["rating"],
            ]
        )
        return context


class BookDetailView(DetailView):
    queryset = Book.objects.select_related("author")
    template_name = "books/book_detail.html"
    context_object_name = "book"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["similar_books"] = self.object.similar_books(limit=4)
        stats = self.object.reviews.aggregate(avg=Avg("rating"), total=Count("id"))
        context["avg_rating"], context["reviews_total"] = stats["avg"], stats["total"]
        context["quotes"] = list(self.object.quotes.select_related("user")[:10])
        context["quotes_total"] = self.object.quotes.count()
        return context


class BookCreateView(StaffRequiredMixin, ApiFormMixin, SuccessMessageMixin, CreateView):
    api_basename = "book"
    api_flash = "Книга добавлена в каталог."
    success_route = "books:book_detail"
    model = Book
    form_class = BookForm
    template_name = "crud/form.html"
    success_message = "Книга «%(title)s» добавлена в каталог."
    extra_context = {
        "page_title": "Добавить книгу",
        "submit_label": "Добавить книгу",
        "multipart": True,
        "cancel_url": reverse_lazy("books:book_list"),
    }


class BookUpdateView(StaffRequiredMixin, ApiFormMixin, SuccessMessageMixin, UpdateView):
    api_basename = "book"
    api_flash = "Изменения сохранены."
    model = Book
    form_class = BookForm
    template_name = "crud/form.html"
    success_message = "Изменения в книге «%(title)s» сохранены."
    extra_context = {"page_title": "Изменить книгу", "submit_label": "Сохранить изменения", "multipart": True}


class BookDeleteView(StaffRequiredMixin, DeleteView):
    model = Book
    template_name = "crud/confirm_delete.html"
    success_url = reverse_lazy("books:book_list")
    extra_context = {
        "page_title": "Удаление книги",
        "warning": "Вместе с книгой удалятся все отзывы на неё. Действие нельзя отменить.",
    }

    def form_valid(self, form):
        title = self.object.title
        response = super().form_valid(form)
        messages.success(self.request, f"Книга «{title}» удалена.")
        return response


# ----------------------------------------------------------------- Авторы ----
class AuthorListView(ListView):
    template_name = "authors/author_list.html"
    context_object_name = "authors"
    paginate_by = 12

    def get_queryset(self):
        return Author.objects.annotate(books_count=Count("books"))


class AuthorDetailView(DetailView):
    model = Author
    template_name = "authors/author_detail.html"
    context_object_name = "author"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["books"] = self.object.books.select_related("author").with_rating().order_by("title", "pk")
        return context


class AuthorCreateView(StaffRequiredMixin, ApiFormMixin, SuccessMessageMixin, CreateView):
    api_basename = "author"
    api_flash = "Автор добавлен."
    success_route = "books:author_detail"
    model = Author
    form_class = AuthorForm
    template_name = "crud/form.html"
    success_message = "Автор «%(first_name)s %(last_name)s» добавлен."
    extra_context = {
        "page_title": "Добавить автора",
        "submit_label": "Добавить автора",
        "cancel_url": reverse_lazy("books:author_list"),
    }


class AuthorUpdateView(StaffRequiredMixin, ApiFormMixin, SuccessMessageMixin, UpdateView):
    api_basename = "author"
    api_flash = "Данные автора сохранены."
    model = Author
    form_class = AuthorForm
    template_name = "crud/form.html"
    success_message = "Данные автора сохранены."
    extra_context = {"page_title": "Изменить автора", "submit_label": "Сохранить изменения"}


class AuthorDeleteView(StaffRequiredMixin, DeleteView):
    model = Author
    template_name = "crud/confirm_delete.html"
    success_url = reverse_lazy("books:author_list")
    extra_context = {"page_title": "Удаление автора", "warning": "Действие нельзя отменить."}

    def form_valid(self, form):
        name = self.object.full_name
        try:
            response = super().form_valid(form)
        except ProtectedError:
            messages.error(
                self.request,
                "Нельзя удалить автора, пока у него есть книги. Сначала удалите или перенесите его книги.",
            )
            return redirect(self.object)
        messages.success(self.request, f"Автор «{name}» удалён.")
        return response
