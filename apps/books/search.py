from django.db.models import Q


def icontains_any(fields, text):
    """
    Поиск без учёта регистра по нескольким полям.

    SQLite сравнивает регистр без учёта только для ASCII, поэтому для кириллицы
    перебираем типичные варианты написания. На PostgreSQL (неделя 14) icontains
    работает с Unicode полностью, и эту функцию можно упростить.
    """
    variants = {text, text.lower(), text.upper(), text.capitalize(), text.title()}
    query = Q()
    for variant in variants:
        for field in fields:
            query |= Q(**{f"{field}__icontains": variant})
    return query
