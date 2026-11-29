"""Чтение настроек из окружения (.env) и выбор базы данных.

Модуль не зависит от Django, поэтому его легко проверять тестами: все функции получают словарь окружения
и (для проверки PostgreSQL) функцию доступности сервера как аргументы.
"""
import os
import socket
import sys
from pathlib import Path

TRUE_VALUES = {"1", "true", "yes", "on", "y", "t"}
FALSE_VALUES = {"0", "false", "no", "off", "n", "f", ""}
SQLITE_ALIASES = {"sqlite", "sqlite3"}


def load_dotenv_file(base_dir):
    """Подгружает .env из корня проекта. Уже заданные переменные окружения (Docker, CI) имеют приоритет."""
    try:
        from dotenv import load_dotenv
    except ImportError:  # python-dotenv не установлен: работаем только с реальным окружением
        return False
    return load_dotenv(Path(base_dir) / ".env", override=False)


def env_str(environ, *names, default=""):
    """Первое непустое значение из списка имён (первое имя основное, остальные поддерживаются для совместимости)."""
    for name in names:
        value = environ.get(name)
        if value is not None and value.strip() != "":
            return value.strip()
    return default


def env_bool(environ, *names, default=False):
    value = env_str(environ, *names, default="").lower()
    if value in TRUE_VALUES:
        return True
    if value in FALSE_VALUES:
        return default if value == "" else False
    return default


def env_int(environ, name, default):
    try:
        return int(env_str(environ, name, default=str(default)))
    except ValueError:
        return default


def env_list(environ, *names, default=""):
    return [item.strip() for item in env_str(environ, *names, default=default).split(",") if item.strip()]


def is_testing(argv=None):
    """True при запуске `python manage.py test`."""
    argv = sys.argv if argv is None else argv
    return len(argv) > 1 and argv[1] == "test"


def postgres_reachable(host, port, timeout=1.0):
    """Проверяет, принимает ли PostgreSQL TCP-соединения (без драйвера БД)."""
    try:
        with socket.create_connection((host, int(port)), timeout=timeout):
            return True
    except (OSError, ValueError):
        return False


def build_database(environ, base_dir, testing=False, reachable=postgres_reachable):
    """Возвращает (настройки DATABASES['default'], сообщение или None).

    DB_ENGINE=postgres (по умолчанию) подключает PostgreSQL. Только при `manage.py test`, если сервер не отвечает,
    тесты автоматически идут на SQLite, чтобы запускаться локально в один клик. DB_ENGINE=sqlite включает SQLite явно.
    """
    sqlite = {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": env_str(environ, "SQLITE_PATH", default=str(Path(base_dir) / "db.sqlite3")),
    }
    engine = env_str(environ, "DB_ENGINE", default="postgres").lower()
    if engine in SQLITE_ALIASES:
        return sqlite, None

    host = env_str(environ, "DB_HOST", default="localhost")
    port = env_str(environ, "DB_PORT", default="5432")
    if testing and not reachable(host, port):
        return sqlite, f"PostgreSQL ({host}:{port}) недоступен: тесты используют SQLite."

    return {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": env_str(environ, "DB_NAME", default="online_library"),
        "USER": env_str(environ, "DB_USER", default="library"),
        "PASSWORD": env_str(environ, "DB_PASSWORD", default=""),
        "HOST": host,
        "PORT": port,
        "CONN_MAX_AGE": env_int(environ, "DB_CONN_MAX_AGE", 60),
        "OPTIONS": {"connect_timeout": env_int(environ, "DB_CONNECT_TIMEOUT", 5)},
    }, None


def build_logging(base_dir, environ=None):
    """Словарь LOGGING: консоль и файл logs/django.log (с ротацией). Если папку создать нельзя, остаётся только консоль."""
    environ = os.environ if environ is None else environ
    level = env_str(environ, "LOG_LEVEL", default="INFO").upper()
    log_dir = Path(env_str(environ, "LOG_DIR", default=str(Path(base_dir) / "logs")))
    handlers = {"console": {"class": "logging.StreamHandler", "formatter": "simple"}}
    try:
        log_dir.mkdir(parents=True, exist_ok=True)
        handlers["file"] = {
            "class": "logging.handlers.RotatingFileHandler",
            "filename": str(log_dir / "django.log"),
            "maxBytes": 5 * 1024 * 1024,
            "backupCount": 3,
            "encoding": "utf-8",
            "formatter": "verbose",
        }
    except OSError:
        pass
    names = list(handlers)
    return {
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {
            "verbose": {"format": "{asctime} {levelname} {name} [{process:d}] {message}", "style": "{"},
            "simple": {"format": "{levelname} {name}: {message}", "style": "{"},
        },
        "handlers": handlers,
        "root": {"handlers": names, "level": "WARNING"},
        "loggers": {
            "django": {"handlers": names, "level": level, "propagate": False},
            "django.request": {"handlers": names, "level": "WARNING", "propagate": False},
            "apps": {"handlers": names, "level": level, "propagate": False},
            "core": {"handlers": names, "level": level, "propagate": False},
        },
    }
