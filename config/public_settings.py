"""Explicit HTTPS-only temporary demo. Never imports personal LAN addresses."""
import os
from urllib.parse import urlsplit
from django.core.exceptions import ImproperlyConfigured
from .settings import *  # noqa: F403

DEBUG = False
SYNC_INTERVAL_SECONDS = 10
SECRET_KEY = os.environ.get("QINGLINJI_PUBLIC_SECRET", "")
PUBLIC_ORIGIN = os.environ.get("QINGLINJI_PUBLIC_ORIGIN", "")
origin = urlsplit(PUBLIC_ORIGIN)
if (origin.scheme != "https" or not origin.hostname or origin.username or origin.password
        or origin.path not in ("", "/") or origin.query or origin.fragment or origin.port not in (None, 443)
        or "*" in origin.netloc or origin.hostname in ("localhost", "127.0.0.1")):
    raise ImproperlyConfigured("QINGLINJI_PUBLIC_ORIGIN 必须为确切的 HTTPS 公网来源。")
if len(SECRET_KEY) < 50 or SECRET_KEY.startswith("django-insecure"):
    raise ImproperlyConfigured("请配置至少 50 字符的独立公网 SECRET_KEY。")
DEMO_ACCESS_USER = "demo"
DEMO_ACCESS_PASSWORD = os.environ.get("QINGLINJI_DEMO_PASSWORD", "")
if len(DEMO_ACCESS_PASSWORD) < 16:
    raise ImproperlyConfigured("请配置至少 16 字符的独立演示访问口令。")
ALLOWED_HOSTS = [origin.hostname]
CSRF_TRUSTED_ORIGINS = [f"https://{origin.hostname}"]
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_SSL_REDIRECT = True
SECURE_HSTS_SECONDS = 3600
SECURE_HSTS_INCLUDE_SUBDOMAINS = False
SECURE_HSTS_PRELOAD = False
SECURE_REFERRER_POLICY = "same-origin"
# Waitress sets wsgi.url_scheme=https on its loopback-only HTTPS tunnel listener.
# All incoming proxy headers are stripped; no unverified forwarded header is trusted.
SECURE_PROXY_SSL_HEADER = None
ROOT_URLCONF = "config.public_urls"
PUBLIC_DATA_ROOT = BASE_DIR / "handoff_local" / "public_demo"  # noqa: F405
CHAT_IMAGE_ROOT = PUBLIC_DATA_ROOT / 'private_chat_images'
DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3",
                        "NAME": PUBLIC_DATA_ROOT / "db.sqlite3", "OPTIONS": {"timeout": 20}}}
MEDIA_ROOT = PUBLIC_DATA_ROOT / "media"
STATIC_ROOT = PUBLIC_DATA_ROOT / "static"
STATIC_URL = "/static/"
MEDIA_URL = "/media/"
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "config.public_middleware.DemoAccessMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.middleware.gzip.GZipMiddleware",
    *MIDDLEWARE[1:],  # noqa: F405
]
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}
WHITENOISE_USE_FINDERS = False
WHITENOISE_AUTOREFRESH = False
