from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.contrib.messages.views import SuccessMessageMixin
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.views import View
from django.views.generic import DeleteView, UpdateView

from apps.books.models import Book

from .forms import ReviewForm
from .models import Review


class ReviewCreateView(LoginRequiredMixin, View):
    """Принимает форму отзыва со страницы книги (только POST)."""

    http_method_names = ["post"]

    def post(self, request, book_id):
        book = get_object_or_404(Book, pk=book_id)
        if Review.objects.filter(book=book, user=request.user).exists():
            messages.error(request, "Вы уже оставили отзыв на эту книгу. Его можно изменить.")
            return redirect(book)

        form = ReviewForm(request.POST)
        if form.is_valid():
            review = form.save(commit=False)
            review.book = book
            review.user = request.user
            review.save()
            messages.success(request, "Спасибо! Ваш отзыв опубликован.")
        else:
            for field_name, errors in form.errors.items():
                label = form.fields[field_name].label if field_name in form.fields else "Отзыв"
                for error in errors:
                    messages.error(request, f"{label}: {error}")
        return redirect(f"{book.get_absolute_url()}#reviews")


class ReviewUpdateView(LoginRequiredMixin, UserPassesTestMixin, SuccessMessageMixin, UpdateView):
    model = Review
    form_class = ReviewForm
    template_name = "crud/form.html"
    success_message = "Отзыв обновлён."
    extra_context = {"page_title": "Изменить отзыв", "submit_label": "Сохранить изменения"}

    def test_func(self):
        return self.get_object().user_id == self.request.user.id

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["api_url"] = reverse("review-detail", kwargs={"pk": self.object.pk})
        context["api_method"] = "PATCH"
        context["success_pattern"] = f"{self.object.get_absolute_url()}#reviews"
        context["api_flash"] = "Отзыв обновлён."
        return context


class ReviewDeleteView(LoginRequiredMixin, UserPassesTestMixin, DeleteView):
    model = Review
    template_name = "crud/confirm_delete.html"
    extra_context = {"page_title": "Удаление отзыва", "warning": "Действие нельзя отменить."}

    def test_func(self):
        review = self.get_object()
        user = self.request.user
        return review.user_id == user.id or user.is_staff

    def get_success_url(self):
        return self.object.book.get_absolute_url()

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, "Отзыв удалён.")
        return response
