import base64
from io import BytesIO
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
from tempfile import TemporaryDirectory

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import Client, SimpleTestCase, TestCase, override_settings
from PIL import Image
from market.models import Product


class PublicSettingsTests(SimpleTestCase):
    def load(self, **extra):
        env = {**os.environ, "DJANGO_SETTINGS_MODULE": "config.public_settings",
               "QINGLINJI_PUBLIC_ORIGIN": "https://fixture.example.test",
               "QINGLINJI_PUBLIC_SECRET": secrets.token_urlsafe(64),
               "QINGLINJI_DEMO_PASSWORD": secrets.token_urlsafe(24), **extra}
        return subprocess.run([sys.executable, "-c", "import json; from django.conf import settings as s; print(json.dumps({k:getattr(s,k) for k in ['DEBUG','ALLOWED_HOSTS','CSRF_TRUSTED_ORIGINS','SESSION_COOKIE_SECURE','CSRF_COOKIE_SECURE','SECURE_SSL_REDIRECT','DATABASES','SYNC_INTERVAL_SECONDS']},default=str))"],
                              cwd=settings.BASE_DIR, env=env, capture_output=True, text=True, timeout=20)

    def test_public_security_and_ten_second_poll(self):
        response = self.load()
        self.assertEqual(response.returncode, 0, response.stderr)
        data = json.loads(response.stdout)
        self.assertFalse(data["DEBUG"])
        self.assertEqual(data["ALLOWED_HOSTS"], ["fixture.example.test"])
        self.assertEqual(data["CSRF_TRUSTED_ORIGINS"], ["https://fixture.example.test"])
        for name in ("SESSION_COOKIE_SECURE", "CSRF_COOKIE_SECURE", "SECURE_SSL_REDIRECT"):
            self.assertTrue(data[name])
        self.assertEqual(data["SYNC_INTERVAL_SECONDS"], 10)
        self.assertIn("public_demo", data["DATABASES"]["default"]["NAME"])

    def test_invalid_origin_and_missing_secrets_refused(self):
        for origin in ("http://fixture.example.test", "https://*.example.test", "https://example.test/path", "https://user:pass@example.test", "https://localhost"):
            self.assertNotEqual(self.load(QINGLINJI_PUBLIC_ORIGIN=origin).returncode, 0)
        self.assertNotEqual(self.load(QINGLINJI_PUBLIC_SECRET="").returncode, 0)
        self.assertNotEqual(self.load(QINGLINJI_DEMO_PASSWORD="").returncode, 0)


@override_settings(ROOT_URLCONF="config.public_urls", DEBUG=False,
                   DEMO_ACCESS_USER="demo", DEMO_ACCESS_PASSWORD="fixture-invitation-only", ALLOWED_HOSTS=["testserver"])
class PublicAccessTests(TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.enterContext(override_settings(MEDIA_ROOT=temporary.name))
        self.seller = get_user_model().objects.create_user(username="public_seller")
        self.product = Product.objects.create(seller=self.seller, title="公开教材", description="测试", price=20,
                                             campus="校园", image="products/test.png")
        path = Path(temporary.name)/"products/test.png"
        path.parent.mkdir()
        Image.new("RGB", (1800, 1200), "green").save(path)

    def test_no_public_admin_and_no_filesystem_traversal(self):
        self.assertEqual(self.client.get("/admin/", secure=True).status_code, 404)
        for path in ("/media/db.sqlite3", "/media/../db.sqlite3", "/media/products/unknown.png", "/media/.env"):
            self.assertEqual(self.client.get(path, secure=True).status_code, 404)

    def test_only_visible_raster_is_served_compressed_cached_and_thumbnail(self):
        url = "/media/products/test.png?w=480"
        response = self.client.get(url, secure=True)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "image/jpeg")
        with Image.open(BytesIO(response.content)) as image:
            self.assertEqual(image.size, (480,320))
        self.assertEqual(self.client.get(url, secure=True, HTTP_IF_NONE_MATCH=response["ETag"]).status_code, 304)
        Product.objects.filter(pk=self.product.pk).update(status="OFF_SHELF")
        self.assertEqual(self.client.get(url, secure=True, HTTP_IF_NONE_MATCH=response["ETag"]).status_code, 404)
        self.client.force_login(self.seller)
        self.assertEqual(self.client.get(url, secure=True).status_code, 200)

    def test_invitation_gate_protects_pages_sync_and_assets(self):
        middleware = ["config.public_middleware.DemoAccessMiddleware", *settings.MIDDLEWARE]
        with override_settings(MIDDLEWARE=middleware):
            client = Client()
            for url in ("/", "/sync/products/", "/static/style.css", "/media/products/test.png"):
                self.assertEqual(client.get(url, secure=True).status_code, 401)
            self.assertEqual(client.get('/static/style.css', secure=True, HTTP_HOST='untrusted.example').status_code, 400)
            encoded = base64.b64encode(b"demo:fixture-invitation-only").decode()
            self.assertEqual(client.get("/", secure=True, HTTP_AUTHORIZATION="Basic "+encoded).status_code, 200)
            self.assertEqual(client.post("/accounts/login/", secure=True, HTTP_AUTHORIZATION="Basic "+encoded).status_code, 200)

    def test_csrf_still_required_after_invitation(self):
        middleware = ["config.public_middleware.DemoAccessMiddleware", *settings.MIDDLEWARE]
        with override_settings(MIDDLEWARE=middleware):
            client = Client(enforce_csrf_checks=True)
            encoded = base64.b64encode(b"demo:fixture-invitation-only").decode()
            self.assertEqual(client.post("/accounts/login/", secure=True, HTTP_AUTHORIZATION="Basic "+encoded).status_code, 403)
