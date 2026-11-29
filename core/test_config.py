"""Тесты чтения .env и выбора базы данных (core/config.py). Django для них не нужен."""
import tempfile
import unittest
from pathlib import Path

from . import config


class EnvHelpersTests(unittest.TestCase):
    def test_bool_understands_common_spellings_and_default(self):
        for raw in ("1", "true", "True", "YES", "on"):
            self.assertTrue(config.env_bool({"DEBUG": raw}, "DEBUG"), raw)
        for raw in ("0", "false", "No", "off"):
            self.assertFalse(config.env_bool({"DEBUG": raw}, "DEBUG", default=True), raw)
        self.assertTrue(config.env_bool({}, "DEBUG", default=True))
        self.assertFalse(config.env_bool({"DEBUG": "release"}, "DEBUG"))

    def test_legacy_names_are_still_read(self):
        self.assertEqual(config.env_str({"DJANGO_SECRET_KEY": "old"}, "SECRET_KEY", "DJANGO_SECRET_KEY"), "old")
        self.assertEqual(config.env_str({"SECRET_KEY": "new", "DJANGO_SECRET_KEY": "old"}, "SECRET_KEY", "DJANGO_SECRET_KEY"), "new")

    def test_list_and_int(self):
        self.assertEqual(config.env_list({"ALLOWED_HOSTS": " a.kz, localhost ,,"}, "ALLOWED_HOSTS"), ["a.kz", "localhost"])
        self.assertEqual(config.env_int({"X": "15"}, "X", 30), 15)
        self.assertEqual(config.env_int({"X": "abc"}, "X", 30), 30)
        self.assertEqual(config.env_int({}, "X", 30), 30)

    def test_testing_flag(self):
        self.assertTrue(config.is_testing(["manage.py", "test"]))
        self.assertFalse(config.is_testing(["manage.py", "runserver"]))
        self.assertFalse(config.is_testing(["gunicorn"]))


class DatabaseChoiceTests(unittest.TestCase):
    ENV = {"DB_NAME": "lib", "DB_USER": "u", "DB_PASSWORD": "p", "DB_HOST": "db", "DB_PORT": "5432"}

    def test_postgres_is_used_by_default(self):
        database, note = config.build_database(self.ENV, "/app", reachable=lambda *a: False)
        self.assertEqual(database["ENGINE"], "django.db.backends.postgresql")
        self.assertEqual((database["NAME"], database["USER"], database["HOST"], database["PORT"]), ("lib", "u", "db", "5432"))
        self.assertIsNone(note)

    def test_tests_use_postgres_when_it_is_running(self):
        database, _ = config.build_database(self.ENV, "/app", testing=True, reachable=lambda *a: True)
        self.assertEqual(database["ENGINE"], "django.db.backends.postgresql")

    def test_tests_fall_back_to_sqlite_without_postgres(self):
        database, note = config.build_database(self.ENV, "/app", testing=True, reachable=lambda *a: False)
        self.assertEqual(database["ENGINE"], "django.db.backends.sqlite3")
        self.assertIn("SQLite", note)

    def test_runserver_does_not_silently_switch_to_sqlite(self):
        database, _ = config.build_database(self.ENV, "/app", testing=False, reachable=lambda *a: False)
        self.assertEqual(database["ENGINE"], "django.db.backends.postgresql")

    def test_sqlite_can_be_chosen_explicitly(self):
        database, _ = config.build_database({"DB_ENGINE": "sqlite"}, "/app")
        self.assertEqual(database["ENGINE"], "django.db.backends.sqlite3")
        self.assertTrue(str(database["NAME"]).endswith("db.sqlite3"))

    def test_unreachable_port_check_is_safe(self):
        self.assertFalse(config.postgres_reachable("127.0.0.1", "1", timeout=0.2))
        self.assertFalse(config.postgres_reachable("127.0.0.1", "not-a-port", timeout=0.2))


class LoggingTests(unittest.TestCase):
    def test_console_and_file_handlers(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = config.build_logging(tmp, {"LOG_LEVEL": "debug", "LOG_DIR": str(Path(tmp) / "logs")})
            self.assertEqual(set(cfg["handlers"]), {"console", "file"})
            self.assertTrue(cfg["handlers"]["file"]["filename"].endswith("django.log"))
            self.assertEqual(cfg["loggers"]["django"]["level"], "DEBUG")
            self.assertTrue((Path(tmp) / "logs").is_dir())

    def test_unwritable_directory_leaves_console_only(self):
        with tempfile.NamedTemporaryFile() as blocker:  # путь внутри файла создать нельзя
            cfg = config.build_logging(tmp := blocker.name, {"LOG_DIR": str(Path(tmp) / "logs")})
        self.assertEqual(set(cfg["handlers"]), {"console"})


class DotenvTests(unittest.TestCase):
    def test_real_environment_wins_over_file(self):
        import os

        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / ".env").write_text("CFG_TEST_A=from_file\nCFG_TEST_B=from_file\n", encoding="utf-8")
            os.environ["CFG_TEST_A"] = "from_env"
            try:
                config.load_dotenv_file(tmp)
                self.assertEqual(os.environ["CFG_TEST_A"], "from_env")
                self.assertEqual(os.environ["CFG_TEST_B"], "from_file")
            finally:
                os.environ.pop("CFG_TEST_A", None)
                os.environ.pop("CFG_TEST_B", None)


class ProjectFilesTests(unittest.TestCase):
    ROOT = Path(__file__).resolve().parent.parent

    def test_deployment_files_exist(self):
        for name in (".env.example", "Dockerfile", "entrypoint.sh", "docker-compose.yml", "nginx/nginx.conf", ".dockerignore"):
            self.assertTrue((self.ROOT / name).is_file(), name)

    def test_env_example_has_every_variable_settings_reads(self):
        text = (self.ROOT / ".env.example").read_text(encoding="utf-8")
        for name in ("SECRET_KEY", "DEBUG", "ALLOWED_HOSTS", "DB_NAME", "DB_USER", "DB_PASSWORD", "DB_HOST", "DB_PORT",
                     "JWT_ACCESS_MINUTES", "JWT_REFRESH_DAYS", "LOG_LEVEL"):
            self.assertIn(f"\n{name}=", "\n" + text, name)

    def test_env_example_has_no_real_secrets(self):
        text = (self.ROOT / ".env.example").read_text(encoding="utf-8")
        self.assertIn("SECRET_KEY=change-me", text)
        self.assertIn("DB_PASSWORD=change-me", text)

    def test_requirements_cover_production_stack(self):
        text = (self.ROOT / "requirements.txt").read_text(encoding="utf-8").lower()
        for package in ("python-dotenv", "psycopg", "gunicorn"):
            self.assertIn(package, text)

    def test_nginx_serves_static_and_proxies_to_gunicorn(self):
        conf = (self.ROOT / "nginx" / "nginx.conf").read_text(encoding="utf-8")
        for expected in ("listen 80", "location /static/", "location /media/", "proxy_pass http://django", "server web:8000"):
            self.assertIn(expected, conf)

    def test_compose_has_three_services_and_shared_volumes(self):
        text = (self.ROOT / "docker-compose.yml").read_text(encoding="utf-8")
        for expected in ("postgres:16", "service_healthy", "static_data:/app/staticfiles", "static_data:/var/www/static:ro",
                         "media_data:/app/media", "media_data:/var/www/media:ro"):
            self.assertIn(expected, text)

    def test_entrypoint_runs_all_steps_in_order(self):
        text = (self.ROOT / "entrypoint.sh").read_text(encoding="utf-8")
        positions = [text.index(step) for step in ("migrate --noinput", "collectstatic --noinput", "seed_demo", "exec gunicorn")]
        self.assertEqual(positions, sorted(positions))
