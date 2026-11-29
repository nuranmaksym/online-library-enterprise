from django import forms

from .models import Review

RATING_CHOICES = [
    ("", "Выберите оценку"),
    (5, "5 — отлично"),
    (4, "4 — хорошо"),
    (3, "3 — нормально"),
    (2, "2 — слабо"),
    (1, "1 — плохо"),
]


class ReviewForm(forms.ModelForm):
    rating = forms.TypedChoiceField(label="Оценка", choices=RATING_CHOICES, coerce=int, empty_value=None)
    text = forms.CharField(
        label="Ваш отзыв",
        min_length=10,
        max_length=2000,
        widget=forms.Textarea(attrs={"rows": 4}),
        help_text="От 10 до 2000 символов.",
    )

    class Meta:
        model = Review
        fields = ("rating", "text")
