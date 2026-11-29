from django.contrib.auth.mixins import UserPassesTestMixin


class StaffRequiredMixin(UserPassesTestMixin):
    """
    Страница доступна только библиотекарям (is_staff).
    Аноним перенаправляется на вход, вошедший читатель получает 403.
    """

    def test_func(self):
        user = self.request.user
        return user.is_authenticated and user.is_staff
