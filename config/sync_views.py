"""Read-only snapshots rendered by existing authorized page views."""
import hashlib
import re
from copy import copy
from django.urls import resolve
from django.http import JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET
from market import views_catalog
from orders import views as order_views
from chat import views as chat_views
from chat.services import unread_for
from orders.alerts import unread_count
from market import views_manage


@never_cache
@require_GET
def snapshot(request, kind, id=None):
    if (kind.startswith("order") or kind in ("mine", "selling", "inbox")) and not request.user.is_authenticated:
        return JsonResponse({"error": "请重新登录后继续同步。"}, status=401)
    views = {"home": views_catalog.home, "products": views_catalog.product_list,
             "textbooks": views_catalog.textbook_list, "product": views_catalog.product_detail,
             "orders": order_views.order_list, "order": order_views.detail,
             "mine": views_manage.product_mine, "selling": views_manage.product_selling, "inbox": chat_views.inbox}
    view = views.get(kind)
    if view is None or (kind in ("product", "order")) != (id is not None):
        return JsonResponse({"error": "同步页面不存在。"}, status=404)
    previous_revision = request.GET.get("revision")
    page_request = copy(request)
    page_request.GET = request.GET.copy()
    page_request.GET.pop("revision", None)
    paths = {"home": "/", "products": "/products/", "textbooks": "/products/textbooks/",
             "product": f"/products/{id}/", "orders": "/orders/", "order": f"/orders/{id}/",
             "mine": "/products/mine/", "selling": "/products/selling/", "inbox": "/chat/"}
    page_request.path = page_request.path_info = paths[kind]
    page_request.resolver_match = resolve(paths[kind])
    response = view(page_request, **({"pk": id} if kind == "product" else {"id": id} if kind == "order" else {}))
    html = response.content.decode("utf-8")
    stable = re.sub(r'name="csrfmiddlewaretoken" value="[^"]+"', '', html)
    stable = re.sub(r'<div aria-live="polite">.*?</div>', '', stable, flags=re.S)
    revision = hashlib.sha256(stable.encode()).hexdigest()
    unread = unread_for(request.user).count() if request.user.is_authenticated else 0
    trade_unread = unread_count(request.user) if request.user.is_authenticated else 0
    if previous_revision == revision:
        return JsonResponse({"changed": False, "revision": revision, "unread": unread, "trade_unread": trade_unread})
    return JsonResponse({"changed": True, "revision": revision, "html": html, "unread": unread, "trade_unread": trade_unread})
