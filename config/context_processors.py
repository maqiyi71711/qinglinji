from django.urls import NoReverseMatch, reverse
from django.conf import settings


def live_sync(request):
    match = request.resolver_match
    if not match:
        return {}
    kind = {"home": "home", "catalog:product_list": "products", "market:list": "products",
            "catalog:textbook_list": "textbooks", "market:textbook_list": "textbooks",
            "catalog:product_detail": "product", "market:detail": "product",
            "orders:list": "orders", "orders:detail": "order",
            "catalog:product_selling": "selling"}.get(match.view_name)
    if match.view_name in ("catalog:product_mine", "market:mine"):
        kind = "mine"
    if match.view_name == "chat:inbox":
        kind = "inbox"
    if not kind:
        return {}
    object_id = match.kwargs.get("pk", match.kwargs.get("id"))
    try:
        url = reverse("sync-object", kwargs={"kind": kind, "id": object_id}) if object_id is not None else reverse("sync-page", kwargs={"kind": kind})
    except NoReverseMatch:
        # A's isolated test/preview URLConf intentionally has no sync routes.
        return {}
    return {"sync_interval": getattr(settings, "SYNC_INTERVAL_SECONDS", 4), "sync_kind": kind, "sync_url": url}
