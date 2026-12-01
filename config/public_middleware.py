import base64
import binascii
from django.conf import settings
from django.http import HttpResponse
from django.utils.crypto import constant_time_compare


class DemoAccessMiddleware:
    """An additional demo invitation gate; Django user authentication still applies."""
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.get_host()  # Validate the whitelist before static middleware can short-circuit.
        value = request.headers.get("Authorization", "")
        try:
            method, encoded = value.split(" ", 1)
            username, password = base64.b64decode(encoded, validate=True).decode("utf-8").split(":", 1)
            allowed = method.lower() == "basic" and constant_time_compare(username, settings.DEMO_ACCESS_USER)
            allowed = constant_time_compare(password, settings.DEMO_ACCESS_PASSWORD) and allowed
        except (ValueError, UnicodeError, binascii.Error):
            allowed = False
        if not allowed:
            response = HttpResponse("仅限获邀演示参与者访问。", status=401, content_type="text/plain; charset=utf-8")
            response["WWW-Authenticate"] = 'Basic realm="Qinglinji demo", charset="UTF-8"'
            response["Cache-Control"] = "no-store"
            return response
        return self.get_response(request)
