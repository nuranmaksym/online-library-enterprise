from django.urls import path

from . import views

app_name = "reviews"

urlpatterns = [
    path("book/<int:book_id>/add/", views.ReviewCreateView.as_view(), name="add"),
    path("<int:pk>/edit/", views.ReviewUpdateView.as_view(), name="edit"),
    path("<int:pk>/delete/", views.ReviewDeleteView.as_view(), name="delete"),
]
