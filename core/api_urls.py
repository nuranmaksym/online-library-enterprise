"""Единая точка подключения API всех модулей (префикс /api/ задан в core/urls.py)."""
from django.urls import include, path

urlpatterns = [
    path("auth/", include("apps.users.api.urls")),
    path("", include("apps.books.api.urls")),
    path("", include("apps.reviews.api.urls")),
    path("", include("apps.bookshelf.api.urls")),
]
