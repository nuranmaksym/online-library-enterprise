from rest_framework.permissions import SAFE_METHODS, BasePermission


class QuotePermission(BasePermission):
    """
    Чтение — всем. Создание — аутентифицированным пользователям.
    Изменение (PUT, PATCH) — только автору цитаты. Удаление — автору или библиотекарю (модерация).
    """

    message = "Изменять или удалять чужие цитаты нельзя."

    def has_permission(self, request, view):
        return request.method in SAFE_METHODS or bool(request.user and request.user.is_authenticated)

    def has_object_permission(self, request, view, obj):
        if request.method in SAFE_METHODS:
            return True
        is_owner = obj.user_id == request.user.id
        if request.method == "DELETE":
            return is_owner or request.user.is_staff
        return is_owner
