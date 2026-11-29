"""Единый JSON-формат ошибок API: {"error": {"code", "message", "status", "fields"}}."""
from rest_framework import exceptions
from rest_framework.views import exception_handler

CODES_BY_STATUS = {
    400: "bad_request",
    401: "not_authenticated",
    403: "permission_denied",
    404: "not_found",
    405: "method_not_allowed",
    409: "conflict",
    415: "unsupported_media_type",
    429: "throttled",
}


def _messages(value):
    """Превращает вложенные структуры ошибок DRF в плоский список строк."""
    if isinstance(value, (list, tuple)):
        return [text for item in value for text in _messages(item)]
    if isinstance(value, dict):
        return [text for item in value.values() for text in _messages(item)]
    return [str(value)]


def _fields(data):
    if isinstance(data, dict):
        return {name: _messages(value) for name, value in data.items()}
    return {"non_field_errors": _messages(data)}


def custom_exception_handler(exc, context):
    response = exception_handler(exc, context)
    if response is None:
        return None

    status_code = response.status_code
    if isinstance(exc, exceptions.ValidationError):
        error = {
            "code": "validation_error",
            "message": "Данные не прошли проверку. Исправьте отмеченные поля.",
            "fields": _fields(response.data),
        }
    else:
        detail = response.data.get("detail") if isinstance(response.data, dict) else None
        code = getattr(exc, "default_code", None) if isinstance(exc, exceptions.APIException) else None
        error = {
            "code": CODES_BY_STATUS.get(status_code, code or "error"),
            "message": str(detail or exc),
            "fields": {},
        }
    error["status"] = status_code
    response.data = {"error": error}
    return response
