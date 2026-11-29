from django.contrib import admin

from .models import BookshelfItem


@admin.register(BookshelfItem)
class BookshelfItemAdmin(admin.ModelAdmin):
    list_display = ("user", "book", "status", "updated_at")
    list_filter = ("status",)
    search_fields = ("user__username", "book__title")
    raw_id_fields = ("user", "book")
