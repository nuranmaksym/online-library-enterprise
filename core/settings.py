"""Настройки проекта «Онлайн-библиотека»."""
import os
import sys
from datetime import timedelta
from pathlib import Path

from django.contrib.messages import constants as messages
from django.core.exceptions import ImproperlyConfigured

from .config import (
    build_database, build_logging, env_bool, env_int, env_list, env_str, is_testing, load_dotenv_file,
)

BASE_DIR = Path(__file__).resolve().parent.parent

# --- Переменные окружения (.env) ----------------------------------------------
# Файл .env лежит в корне проекта (шаблон: .env.example, в Git не попадает). Реальные переменные окружения
# (Docker, CI) важнее значений из файла. Старые имена DJANGO_* по-прежнему читаются.
load_dotenv_file(BASE_DIR)
TESTING = is_testing()

DEBUG = env_bool(os.environ, "DEBUG", "DJANGO_DEBUG", default=False)
ALLOWED_HOSTS = env_list(os.environ, "ALLOWED_HOSTS", "DJANGO_ALLOWED_HOSTS", default="127.0.0.1,localhost")
CSRF_TRUSTED_ORIGINS = env_list(os.environ, "CSRF_TRUSTED_ORIGINS")

_DEV_KEY = "dev-only-insecure-key-do-not-use-in-production"
SECRET_KEY = env_str(os.environ, "SECRET_KEY", "DJANGO_SECRET_KEY")
if not SECRET_KEY:
    if DEBUG or TESTING:
        SECRET_KEY = _DEV_KEY
    else:
        raise ImproperlyConfigured("Не задан SECRET_KEY. Скопируйте .env.example в .env и укажите секретный ключ.")
if not DEBUG and not TESTING and SECRET_KEY == _DEV_KEY:
    raise ImproperlyConfigured("В production нельзя использовать ключ разработки: задайте собственный SECRET_KEY.")

# Защита при работе за Nginx (HTTP по умолчанию; для HTTPS включите SECURE_COOKIES=1 и USE_X_FORWARDED_PROTO=1)
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
SESSION_COOKIE_SECURE = env_bool(os.environ, "SECURE_COOKIES", default=False)
CSRF_COOKIE_SECURE = SESSION_COOKIE_SECURE
SECURE_SSL_REDIRECT = env_bool(os.environ, "SECURE_SSL_REDIRECT", default=False)
if env_bool(os.environ, "USE_X_FORWARDED_PROTO", default=False):
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# --- Приложения ---------------------------------------------------------------
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Сторонние
    "widget_tweaks",
    "rest_framework",
    "django_filters",
    # Локальные модули (каждый живёт в apps/ и переносится независимо)
    "apps.users",
    "apps.books",
    "apps.reviews",
    "apps.bookshelf",
]

AUTH_USER_MODEL = "users.User"

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    'whitenoise.middleware.WhiteNoiseMiddleware',
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "core.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "core.wsgi.application"
ASGI_APPLICATION = "core.asgi.application"

# --- База данных: PostgreSQL (DB_* в .env). При `manage.py test` без запущенного PostgreSQL тесты идут на SQLite.
_database, _database_note = build_database(os.environ, BASE_DIR, testing=TESTING)
if _database_note:
    print(f"[settings] {_database_note}", file=sys.stderr)
DATABASES = {"default": _database}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# --- Локализация --------------------------------------------------------------
LANGUAGE_CODE = "ru"
TIME_ZONE = "Asia/Aqtau"
USE_I18N = True
USE_TZ = True

# --- Статика и медиа ----------------------------------------------------------
STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- Аутентификация -----------------------------------------------------------
LOGIN_URL = "users:login"
LOGIN_REDIRECT_URL = "books:home"
LOGOUT_REDIRECT_URL = "books:home"

# --- Сообщения и CSRF ---------------------------------------------------------
MESSAGE_TAGS = {messages.ERROR: "danger"}
CSRF_FAILURE_VIEW = "core.views.csrf_failure"

# --- REST framework -----------------------------------------------------------
REST_FRAMEWORK = {
    # На защите показываем сайт и Postman, поэтому встроенный Browsable API отключён.
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    # JWT — для внешних клиентов (Postman), сессия — для форм самого сайта (с CSRF-защитой).
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework_simplejwt.authentication.JWTAuthentication",
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticatedOrReadOnly"],
    "DEFAULT_FILTER_BACKENDS": [
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.OrderingFilter",
    ],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 5,
    "EXCEPTION_HANDLER": "core.exceptions.custom_exception_handler",
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=env_int(os.environ, "JWT_ACCESS_MINUTES", 30)),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=env_int(os.environ, "JWT_REFRESH_DAYS", 1)),
    "ALGORITHM": env_str(os.environ, "JWT_ALGORITHM", default="HS256"),
    "SIGNING_KEY": env_str(os.environ, "JWT_SIGNING_KEY", default=SECRET_KEY),
    "AUTH_HEADER_TYPES": tuple(env_list(os.environ, "JWT_AUTH_HEADER_TYPES", default="Bearer")),
}

# --- Логирование: консоль и файл logs/django.log (LOG_LEVEL, LOG_DIR) ---------------
LOGGING = build_logging(BASE_DIR, os.environ)
