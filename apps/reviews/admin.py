from django.contrib import admin
from django.db.models import Count

from .models import Review


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ("book", "user", "rating", "likes_total", "created_at")
    list_filter = ("rating",)
    search_fields = ("book__title", "user__username", "text")
    filter_horizontal = ("likes",)

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(_likes_total=Count("likes", distinct=True))

    @admin.display(description="Лайки", ordering="_likes_total")
    def likes_total(self, obj):
        return obj._likes_total
