import logging

from rest_framework import generics, permissions
from rest_framework.response import Response
from rest_framework.views import APIView

from .serializers import RegisterSerializer, UserSerializer


logger = logging.getLogger(__name__)


class RegisterView(generics.CreateAPIView):
    """POST /api/auth/register/: регистрация доступна без аутентификации."""

    serializer_class = RegisterSerializer
    permission_classes = [permissions.AllowAny]
    authentication_classes = []

    def perform_create(self, serializer):
        user = serializer.save()
        logger.info("Зарегистрирован пользователь id=%s", user.pk)


class MeView(generics.RetrieveAPIView):
    """GET /api/auth/me/: профиль текущего пользователя (нужна аутентификация)."""

    serializer_class = UserSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_object(self):
        return self.request.user


class MeStatsView(APIView):
    """GET /api/auth/me/stats/: аналитика читателя (прочитано книг и страниц, средний прогресс, любимый жанр)."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        return Response(request.user.reading_stats())
