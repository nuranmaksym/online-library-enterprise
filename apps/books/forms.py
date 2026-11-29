from django import forms

from .models import Author, Book
from .validators import validate_isbn13, validate_published_year


class AuthorForm(forms.ModelForm):
    class Meta:
        model = Author
        fields = ("first_name", "last_name", "country", "birth_year", "birth_date", "biography")
        widgets = {
            "birth_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "biography": forms.Textarea(attrs={"rows": 5}),
        }


class BookForm(forms.ModelForm):
    class Meta:
        model = Book
        fields = (
            "title", "author", "isbn", "published_year", "language", "genre",
            "pages", "publisher", "age_rating", "description", "cover",
        )
        widgets = {"description": forms.Textarea(attrs={"rows": 5})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["author"].empty_label = "Выберите автора"
        self.fields["genre"].choices = [("", "Не указан"), *Book.Genre.choices]
        self.fields["isbn"].help_text = "Ровно 13 цифр без дефисов"

    def clean_isbn(self):
        return validate_isbn13(self.cleaned_data["isbn"])

    def clean_published_year(self):
        return validate_published_year(self.cleaned_data["published_year"])
