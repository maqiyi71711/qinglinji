from datetime import timedelta
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import F, Q
from django.utils import timezone
from market.models import Product
from .models import Conversation, Message


class ChatConflict(Exception):
    pass


class RateLimited(Exception):
    pass


def conversations_for(user):
    return Conversation.objects.filter(Q(buyer=user) | Q(seller=user)).select_related("product", "seller", "buyer")


def start_conversation(product_id, buyer):
    existing = conversations_for(buyer).filter(product_id=product_id, buyer=buyer).first()
    if existing:
        return existing
    with transaction.atomic():
        # First write serializes creation against reservations and duplicate starts.
        if Product.objects.filter(pk=product_id, status="ON_SALE").exclude(seller=buyer).update(status=F("status")) != 1:
            raise ChatConflict("仅能联系其他用户的在售商品卖家。已有会话请从消息中心进入。")
        product = Product.objects.get(pk=product_id)
        conversation, _ = Conversation.objects.get_or_create(product=product, buyer=buyer, defaults={"seller": product.seller})
        return conversation


def send_message(conversation, user, content, client_id):
    if user.pk not in (conversation.buyer_id, conversation.seller_id):
        raise PermissionDenied
    with transaction.atomic():
        Conversation.objects.filter(pk=conversation.pk).update(updated_at=F("updated_at"))
        existing = Message.objects.filter(conversation=conversation, sender=user, client_id=client_id).first()
        if existing:
            if existing.content != content:
                raise ChatConflict("重复请求标识已用于另一条消息，请重新发送。")
            return existing
        now = timezone.now()
        sent = Message.objects.filter(sender=user)
        if sent.filter(created_at__gte=now-timedelta(seconds=1)).exists() or sent.filter(created_at__gte=now-timedelta(minutes=1)).count() >= 20:
            raise RateLimited
        message = Message.objects.create(conversation=conversation, sender=user, content=content, client_id=client_id)
        Conversation.objects.filter(pk=conversation.pk).update(updated_at=now)
        return message


def unread_for(user):
    return Message.objects.filter(Q(conversation__buyer=user) | Q(conversation__seller=user), read_at__isnull=True).exclude(sender=user)
