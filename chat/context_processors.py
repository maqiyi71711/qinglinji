from django.conf import settings
from django.urls import reverse, NoReverseMatch
from .services import unread_for


def unread_badge(request):
    if not request.user.is_authenticated:
        return {}
    try:
        reverse("chat:inbox")
    except NoReverseMatch:
        return {}
    return {"chat_unread": unread_for(request.user).count(), "chat_poll_interval": getattr(settings, "SYNC_INTERVAL_SECONDS", 4)}
