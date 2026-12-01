"""Loopback WSGI listener for an HTTPS-only cpolar tunnel."""
import os
import atexit
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["DJANGO_SETTINGS_MODULE"] = "config.public_settings"
from django.core.wsgi import get_wsgi_application
from waitress import serve

if __name__ == "__main__":
    pid_file = Path(__file__).resolve().parent.parent / "handoff_local" / "public_demo" / "waitress.pid"
    pid_file.parent.mkdir(parents=True, exist_ok=True)
    pid_file.write_text(str(os.getpid()), encoding="ascii")
    atexit.register(lambda: pid_file.unlink(missing_ok=True))
    serve(get_wsgi_application(), host="127.0.0.1", port=int(os.environ.get("QINGLINJI_PUBLIC_PORT", "8088")),
          threads=4, url_scheme="https", clear_untrusted_proxy_headers=True,
          max_request_body_size=6 * 1024 * 1024, expose_tracebacks=False)
