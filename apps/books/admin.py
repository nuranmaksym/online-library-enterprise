from django.contrib import admin

from .models import Author, Book, BookQuote


@admin.register(Author)
class AuthorAdmin(admin.ModelAdmin):
    list_display = ("full_name", "country", "birth_year", "birth_date")
    list_filter = ("country",)
    search_fields = ("first_name", "last_name", "country")


@admin.register(Book)
class BookAdmin(admin.ModelAdmin):
    list_display = ("title", "author", "language", "genre", "pages", "age_rating", "published_year", "isbn")
    list_filter = ("language", "genre", "age_rating", "author")
    search_fields = ("title", "isbn", "publisher")


@admin.register(BookQuote)
class BookQuoteAdmin(admin.ModelAdmin):
    list_display = ("book", "user", "page", "created_at")
    search_fields = ("text", "book__title", "user__username")
    raw_id_fields = ("book", "user")
