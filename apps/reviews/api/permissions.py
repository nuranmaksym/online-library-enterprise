from rest_framework.permissions import SAFE_METHODS, BasePermission


class ReviewPermission(BasePermission):
    """
    Чтение — всем. Создание — любому аутентифицированному пользователю.
    Изменение (PUT, PATCH) — только автору отзыва.
    Удаление — автору отзыва или библиотекарю (модерация).
    """

    message = "Изменять или удалять чужие отзывы нельзя."

    def has_permission(self, request, view):
        return request.method in SAFE_METHODS or bool(request.user and request.user.is_authenticated)

    def has_object_permission(self, request, view, obj):
        if request.method in SAFE_METHODS:
            return True
        is_owner = obj.user_id == request.user.id
        if request.method == "DELETE":
            return is_owner or request.user.is_staff
        return is_owner
