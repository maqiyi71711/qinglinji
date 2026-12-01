import json
import os
import subprocess
import sys

from django.conf import settings
from django.test import SimpleTestCase


class LanConfigurationTests(SimpleTestCase):
    def load_settings(self, address=None, module="config.lan_settings"):
        env = {**os.environ, "DJANGO_SETTINGS_MODULE": module, "PYTHONIOENCODING": "utf-8"}
        env.pop("QINGLINJI_LAN_IP", None)
        if address is not None:
            env["QINGLINJI_LAN_IP"] = address
        return subprocess.run([
            sys.executable, "-c",
            "import json; from django.conf import settings as s; "
            "print(json.dumps({k:getattr(s,k) for k in "
            "['ALLOWED_HOSTS','DEBUG','CSRF_TRUSTED_ORIGINS','SESSION_COOKIE_SECURE',"
            "'CSRF_COOKIE_SECURE','MIDDLEWARE','DATABASES','MEDIA_ROOT','STATICFILES_DIRS']},default=str))",
        ], cwd=settings.BASE_DIR, env=env, capture_output=True, text=True, encoding="utf-8", timeout=20)

    def test_explicit_hosts_without_wildcard(self):
        result = self.load_settings("192.168.50.2")
        self.assertEqual(result.returncode, 0, result.stderr)
        config = json.loads(result.stdout)
        self.assertEqual(config["ALLOWED_HOSTS"], ["localhost", "127.0.0.1", "192.168.50.2"])
        self.assertNotIn("*", config["ALLOWED_HOSTS"])

    def test_missing_or_unsafe_address_fails_closed(self):
        for address in (None, "", "*", "8.8.8.8", "127.0.0.1", "0.0.0.0", "169.254.1.1", "224.0.0.1", "::1"):
            with self.subTest(address=address):
                result = self.load_settings(address)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("ImproperlyConfigured", result.stderr)

    def test_same_database_media_and_security_as_normal_local_server(self):
        normal = self.load_settings(module="config.settings")
        lan = self.load_settings("10.20.30.40")
        self.assertEqual((normal.returncode, lan.returncode), (0, 0))
        base, network = json.loads(normal.stdout), json.loads(lan.stdout)
        base.pop("ALLOWED_HOSTS")
        network.pop("ALLOWED_HOSTS")
        self.assertEqual(base, network)
        self.assertIn("django.middleware.csrf.CsrfViewMiddleware", network["MIDDLEWARE"])
        self.assertEqual(network["CSRF_TRUSTED_ORIGINS"], [])

    def test_normal_settings_do_not_require_lan_environment(self):
        result = self.load_settings(module="config.settings")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["ALLOWED_HOSTS"], [])
