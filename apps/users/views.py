from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import LoginView
from django.http import JsonResponse
from django.shortcuts import redirect
from django.urls import reverse_lazy
from django.views.generic import CreateView, TemplateView

from apps.bookshelf.models import BookshelfItem
from apps.reviews.models import Review

from .forms import RegisterForm


class AjaxFormMixin:
    """
    Если форма отправлена через fetch (заголовок X-Requested-With), ошибки возвращаются
    в том же JSON-формате, что и у API: {"error": {"code", "message", "status", "fields"}}.
    Обычная отправка формы работает как раньше.
    """

    def form_invalid(self, form):
        if self.request.headers.get("X-Requested-With") == "XMLHttpRequest":
            fields = {
                name: [item["message"] for item in errors]
                for name, errors in form.errors.get_json_data().items()
            }
            payload = {
                "error": {
                    "code": "validation_error",
                    "message": "Проверьте введённые данные.",
                    "status": 400,
                    "fields": fields,
                }
            }
            return JsonResponse(payload, status=400, json_dumps_params={"ensure_ascii": False})
        return super().form_invalid(form)


class SiteLoginView(AjaxFormMixin, LoginView):
    template_name = "users/login.html"
    redirect_authenticated_user = True

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, f"С возвращением, {form.get_user().username}!")
        return response


class RegisterView(AjaxFormMixin, CreateView):
    form_class = RegisterForm
    template_name = "users/register.html"
    success_url = reverse_lazy("books:home")

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect(self.success_url)
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        response = super().form_valid(form)
        login(self.request, self.object)  # сразу входим после регистрации
        messages.success(self.request, f"Добро пожаловать, {self.object.username}! Аккаунт создан.")
        return response


class ProfileView(LoginRequiredMixin, TemplateView):
    """Личный кабинет: вкладки «Хочу прочитать», «Читаю сейчас», «Прочитано» и «Мои рецензии»."""

    template_name = "users/profile.html"
    TAB_ORDER = ("reading", "want_to_read", "read")
    TAB_ICONS = {
        "want_to_read": "bi-bookmark-plus",
        "reading": "bi-book-half",
        "read": "bi-check2-circle",
    }

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        items = (
            BookshelfItem.objects.filter(user=user)
            .select_related("book", "book__author")
            .order_by("-updated_at", "-pk")
        )
        grouped = {value: [] for value in BookshelfItem.Status.values}
        for item in items:
            grouped[item.status].append(item)
        labels = dict(BookshelfItem.Status.choices)
        context["shelf_tabs"] = [  # порядок вкладок: «Читаю сейчас», «Хочу прочитать», «Прочитано»
            {"key": value, "label": labels[value], "icon": self.TAB_ICONS[value], "entries": grouped[value]}
            for value in self.TAB_ORDER
        ]
        context["shelf_total"] = len(items)
        context["reviews_total"] = Review.objects.filter(user=user).count()
        stats = user.reading_stats()
        context["reading_stats"] = stats
        context["read_share"] = round(stats["books_read"] * 100 / stats["shelf_total"]) if stats["shelf_total"] else 0
        return context
