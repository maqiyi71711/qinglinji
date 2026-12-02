import uuid
import hashlib
from pathlib import Path
from django.core.exceptions import ValidationError
from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import IntegrityError, OperationalError
from django.db.models import Count, OuterRef, Q, Subquery
from django.http import Http404, HttpResponse, HttpResponseNotModified, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST
from market.models import Product
from orders.alerts import notice_url, notices_for, unread_count
from orders.review_visibility import published_reviews
from .forms import MessageForm
from .models import Message
from .services import ChatConflict, RateLimited, conversations_for, send_message, start_conversation, unread_for


def conversation_list(user):
    latest = Message.objects.filter(conversation_id=OuterRef("pk")).order_by("-id")
    return conversations_for(user).annotate(
        unread=Count("messages", filter=Q(messages__read_at__isnull=True) & ~Q(messages__sender=user)),
        last_text=Subquery(latest.values("content")[:1]), last_kind=Subquery(latest.values('kind')[:1]),
        last_time=Subquery(latest.values("created_at")[:1])).order_by("-updated_at", "-pk")


def number(value, default=0):
    try:
        return max(0, int(value))
    except (TypeError, ValueError):
        return default


def serialize(message, user):
    data = {"id": message.pk, "content": message.content, "mine": message.sender_id == user.pk,
            "time": timezone.localtime(message.created_at).isoformat(), "read": message.read_at is not None, 'kind': message.kind}
    if message.kind == 'IMAGE':
        data.update(image=message.image_url, thumbnail=message.thumbnail_url)
    elif message.kind == 'PRICE_CHANGE':
        data.update(title=message.product_title, old_price=str(message.old_price), new_price=str(message.new_price),
                    product_url=f'/products/{message.conversation.product_id}/')
    return data


def review_snapshot(conversation):
    reviews = published_reviews().filter(
        order__product_id=conversation.product_id,
        order__buyer_id=conversation.buyer_id,
        order__product__seller_id=conversation.seller_id,
    ).order_by("-order_id", "pk")
    events = {}
    for review in reviews:
        directions = events.setdefault(review.order_id, {})
        role = "buyer" if review.author_id == conversation.buyer_id else "seller"
        directions[role] = review
    html = render_to_string("chat/_reviews.html", {"events": events}).strip()
    return {"html": html, "version": hashlib.sha256(html.encode()).hexdigest()}


def busy(exc):
    if isinstance(exc, OperationalError) and "locked" not in str(exc).lower() and "busy" not in str(exc).lower():
        raise exc
    return JsonResponse({"error": "当前服务正忙，请保留输入，稍后重试。"}, status=409)


@login_required
@require_POST
def start(request, product_id):
    get_object_or_404(Product.objects.only("pk"), pk=product_id)
    try:
        conversation = start_conversation(product_id, request.user)
    except ChatConflict as exc:
        return render(request, "chat/unavailable.html", {"error": str(exc)}, status=409)
    except (IntegrityError, OperationalError) as exc:
        return busy(exc)
    return redirect("chat:detail", id=conversation.pk)


@never_cache
@login_required
@require_GET
def inbox(request):
    page = Paginator(conversation_list(request.user), 20).get_page(request.GET.get("page"))
    notices = Paginator(notices_for(request.user).select_related("order__product", "conversation__product"), 12)
    return render(request, "chat/inbox.html", {
        "page_obj": page, "notices": notices.get_page(request.GET.get("alerts")),
    })


@login_required
@require_POST
def open_notice(request, id):
    notice = get_object_or_404(notices_for(request.user), pk=id)
    notices_for(request.user).filter(pk=id, read_at__isnull=True).update(read_at=timezone.now())
    return redirect(notice_url(notice))


@never_cache
@login_required
@require_GET
def detail(request, id):
    conversation = get_object_or_404(conversations_for(request.user), pk=id)
    messages = conversation.messages.select_related("sender")
    before = number(request.GET.get("before"))
    if before:
        messages = messages.filter(pk__lt=before)
    history = list(messages.order_by("-id")[:50])[::-1]
    older = bool(history) and conversation.messages.filter(pk__lt=history[0].pk).exists()
    return render(request, "chat/detail.html", {"conversation": conversation, "history": history,
        "older": older, "form": MessageForm(initial={"client_id": uuid.uuid4()}),
        "review_snapshot": review_snapshot(conversation),
        "chat_cursor": history[-1].pk if history else 0,
        "chat_interval": getattr(settings, "SYNC_INTERVAL_SECONDS", 4), "history_mode": bool(before)})


@never_cache
@login_required
@require_POST
def send(request, id):
    conversation = get_object_or_404(conversations_for(request.user), pk=id)
    if len(request.FILES.getlist('image')) > 1:
        return JsonResponse({'error': '每条消息最多一张图片。'}, status=400)
    form = MessageForm(request.POST, request.FILES)
    if not form.is_valid():
        return JsonResponse({"error": "请输入最多1000字文字或选择一张图片；发送标识须有效。"}, status=400)
    try:
        message = send_message(conversation, request.user, **form.cleaned_data)
    except RateLimited:
        response = JsonResponse({"error": "发送过于频繁，请稍后再试，输入已保留。"}, status=429)
        response["Retry-After"] = "3"
        return response
    except ChatConflict as exc:
        return JsonResponse({"error": str(exc)}, status=409)
    except ValidationError as exc:
        return JsonResponse({'error': '；'.join(exc.messages)}, status=400)
    except OSError:
        return JsonResponse({'error': '图片保存暂时失败，输入和选图已保留，请稍后重试。'}, status=503)
    except (IntegrityError, OperationalError) as exc:
        return busy(exc)
    return JsonResponse({"message": serialize(message, request.user)})


@never_cache
@login_required
@require_GET
def updates(request, id):
    conversation = get_object_or_404(conversations_for(request.user), pk=id)
    after = number(request.GET.get("after"))
    batch = list(conversation.messages.filter(pk__gt=after).order_by("pk")[:51])
    product = conversation.product
    data = {"messages": [serialize(m, request.user) for m in batch[:50]], "more": len(batch)>50,
        "unread": unread_for(request.user).count(), "trade_unread": unread_count(request.user),
        "product": {"price": str(product.price), "status": product.get_status_display()}}
    snapshot = review_snapshot(conversation)
    if request.GET.get("reviews") != snapshot["version"]:
        data["reviews"] = snapshot
    return JsonResponse(data)


@never_cache
@login_required
@require_POST
def read(request, id):
    conversation = get_object_or_404(conversations_for(request.user), pk=id)
    through = number(request.POST.get("through"))
    try:
        # Only messages addressed to this authenticated recipient can be changed.
        changed = conversation.messages.filter(pk__lte=through, read_at__isnull=True).exclude(sender=request.user).update(read_at=timezone.now())
    except OperationalError as exc:
        return busy(exc)
    return JsonResponse({"marked": changed, "unread": unread_for(request.user).count()})


@never_cache
@require_GET
def badge(request):
    if not request.user.is_authenticated:
        return JsonResponse({"error": "请先登录。"}, status=401)
    return JsonResponse({"unread": unread_for(request.user).count(), "trade_unread": unread_count(request.user)})


@login_required
@require_GET
def image_file(request, message_id, variant):
    # Both identity and membership are checked before any conditional cache reply.
    message = get_object_or_404(Message.objects.filter(conversation__in=conversations_for(request.user)),
                                pk=message_id, kind='IMAGE')
    field = message.thumbnail if variant == 'thumb' else message.image if variant == 'full' else None
    if not field or not field.name:
        raise Http404
    root = Path(field.storage.location).resolve()
    path = Path(field.path).resolve()
    if root not in path.parents or path.suffix != '.jpg':
        raise Http404
    try:
        body = path.read_bytes()
    except OSError:
        raise Http404
    etag = '"'+hashlib.sha256(body).hexdigest()+'"'
    response = HttpResponseNotModified() if request.headers.get('If-None-Match') == etag else HttpResponse(body, content_type='image/jpeg')
    response['ETag'] = etag
    # Browser may reuse body only after authorization is revalidated; no shared cache.
    response['Cache-Control'] = 'private, no-cache, max-age=0, must-revalidate'
    response['Vary'] = 'Cookie, Authorization'
    response['X-Content-Type-Options'] = 'nosniff'
    response['Content-Security-Policy'] = "default-src 'none'; sandbox"
    return response
