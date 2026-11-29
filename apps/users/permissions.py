from rest_framework.permissions import SAFE_METHODS, BasePermission


class IsLibrarianOrReadOnly(BasePermission):
    """
    Чтение (GET, HEAD, OPTIONS) разрешено всем.
    POST, PUT, PATCH, DELETE — только библиотекарям (is_staff).

    Аноним получает 401, вошедший читатель — 403.
    """

    message = "Изменять каталог могут только библиотекари."

    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return True
        user = request.user
        return bool(user and user.is_authenticated and user.is_staff)
