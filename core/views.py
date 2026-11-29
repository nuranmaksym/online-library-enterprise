"""Общие представления уровня проекта."""
from django.http import JsonResponse
from django.views.csrf import csrf_failure as default_csrf_failure


def csrf_failure(request, reason="", template_name="403_csrf.html"):
    """JSON-ответ при провале CSRF-проверки для /api/, обычная страница — для сайта."""
    if request.path.startswith("/api/"):
        return JsonResponse(
            {"error": "csrf_failed", "message": "CSRF-проверка не пройдена. Получите токен: GET /api/csrf/."},
            status=403,
            json_dumps_params={"ensure_ascii": False},
        )
    return default_csrf_failure(request, reason=reason)
