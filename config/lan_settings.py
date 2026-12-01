"""Opt-in trusted-LAN demonstration settings. No machine addresses are stored."""
import ipaddress
import os

from django.core.exceptions import ImproperlyConfigured
from .settings import *  # noqa: F403

try:
    LAN_ADDRESS = ipaddress.IPv4Address(os.environ.get("QINGLINJI_LAN_IP", ""))
except ipaddress.AddressValueError as exc:
    raise ImproperlyConfigured("请使用 scripts/start_lan.ps1 选择本机局域网 IPv4 地址。") from exc
if not LAN_ADDRESS.is_private or LAN_ADDRESS.is_loopback or LAN_ADDRESS.is_link_local or LAN_ADDRESS.is_unspecified or LAN_ADDRESS.is_multicast:
    raise ImproperlyConfigured("局域网演示必须使用有效的私有 IPv4 地址。")

ALLOWED_HOSTS = list(dict.fromkeys([*ALLOWED_HOSTS, "localhost", "127.0.0.1", str(LAN_ADDRESS)]))  # noqa: F405
# Same-origin HTTP forms use the standard CSRF checks; no trusted-origin wildcard.
# DEBUG/static/media/database/cookie flags remain inherited from development settings.
