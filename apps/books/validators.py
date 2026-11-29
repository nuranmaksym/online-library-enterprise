import datetime
import re

from django.core.exceptions import ValidationError

ISBN13_MASK = re.compile(r"^\d{13}$")


def validate_isbn13(value: str) -> str:
    """ISBN-13: строго 13 цифр по маске, без дефисов и пробелов."""
    isbn = (value or "").strip()
    if not ISBN13_MASK.fullmatch(isbn):
        raise ValidationError("ISBN должен состоять ровно из 13 цифр, без дефисов и пробелов.")
    return isbn


def validate_published_year(year: int) -> int:
    """Год издания не может быть больше текущего года."""
    if year > datetime.date.today().year:
        raise ValidationError("Год издания не может быть больше текущего года.")
    if year < 1:
        raise ValidationError("Укажите корректный год издания.")
    return year


BIRTH_YEAR_MISMATCH = "Год рождения не совпадает с годом в дате рождения."


def validate_birth_year(year: int) -> int:
    """Год рождения автора: положительный и не больше текущего года."""
    if year < 1:
        raise ValidationError("Укажите корректный год рождения.")
    if year > datetime.date.today().year:
        raise ValidationError("Год рождения не может быть больше текущего года.")
    return year
