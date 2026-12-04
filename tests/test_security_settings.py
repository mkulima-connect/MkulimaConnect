import json
import os
import subprocess
import sys
from pathlib import Path

from django.test import SimpleTestCase

BASE_DIR = Path(__file__).resolve().parent.parent


def run_settings_probe(code, **env_overrides):
    """Import the project settings in a clean process and return the result."""
    env = os.environ.copy()
    env.update(
        {
            "DJANGO_SETTINGS_MODULE": "MkulimaSystem.settings",
            "DEBUG": "False",
            "SECRET_KEY": "test-secret-key-not-the-default",
            "DATABASE_URL": "postgres://user:pass@db.internal:5432/app",
            "DB_ENGINE": "",
            "DB_SSL_REQUIRE": "True",
        }
    )
    env.update(env_overrides)
    return subprocess.run(
        [sys.executable, "-c", code],
        cwd=BASE_DIR,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )


class ProductionSettingsTests(SimpleTestCase):
    def test_production_rejects_default_secret_key(self):
        result = run_settings_probe(
            "import MkulimaSystem.settings",
            SECRET_KEY="django-insecure-change-me",
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("SECRET_KEY must be set", result.stderr)

    def test_production_refuses_to_fall_back_to_sqlite(self):
        result = run_settings_probe(
            "import MkulimaSystem.settings",
            DATABASE_URL="",
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("DATABASE_URL", result.stderr)

    def test_postgres_connections_require_tls_in_production(self):
        code = (
            "import django; django.setup();"
            "from django.conf import settings;"
            "print(settings.DATABASES['default'].get('OPTIONS', {}).get('sslmode'))"
        )
        result = run_settings_probe(code)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "require")

    def test_tls_requirement_can_be_overridden(self):
        code = (
            "import django; django.setup();"
            "from django.conf import settings;"
            "print(settings.DATABASES['default'].get('OPTIONS', {}).get('sslmode'))"
        )
        result = run_settings_probe(code, DB_SSL_REQUIRE="False")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "None")

    def test_production_enables_https_hardening(self):
        code = (
            "import json, django; django.setup();"
            "from django.conf import settings;"
            "print(json.dumps({"
            "'hsts': settings.SECURE_HSTS_SECONDS,"
            "'session_cookie': settings.SESSION_COOKIE_SECURE,"
            "'csrf_cookie': settings.CSRF_COOKIE_SECURE,"
            "'ssl_redirect': settings.SECURE_SSL_REDIRECT,"
            "'frame_options': settings.X_FRAME_OPTIONS,"
            "'nosniff': settings.SECURE_CONTENT_TYPE_NOSNIFF,"
            "}))"
        )
        result = run_settings_probe(code)
        self.assertEqual(result.returncode, 0, result.stderr)
        values = json.loads(result.stdout)
        self.assertEqual(values["hsts"], 31536000)
        self.assertTrue(values["session_cookie"])
        self.assertTrue(values["csrf_cookie"])
        self.assertTrue(values["ssl_redirect"])
        self.assertEqual(values["frame_options"], "DENY")
        self.assertTrue(values["nosniff"])
