from datetime import timedelta
import uuid
from django.core.exceptions import PermissionDenied
from django.core.files.base import ContentFile
from django.db import transaction
from django.db.models import F, Q
from django.utils import timezone
from market.models import Product
from orders.models import TradeNotice
from .models import Conversation, Message
from .images import prepare_image


class ChatConflict(Exception):
    pass


class RateLimited(Exception):
    pass


def conversations_for(user):
    return Conversation.objects.filter(Q(buyer=user) | Q(seller=user)).select_related("product", "seller__account_profile", "buyer__account_profile")


def start_conversation(product_id, buyer):
    existing = conversations_for(buyer).filter(product_id=product_id, buyer=buyer).first()
    if existing:
        return existing
    with transaction.atomic():
        # First write serializes creation against reservations and duplicate starts.
        if Product.objects.filter(pk=product_id, status="ON_SALE").exclude(seller=buyer).update(status=F("status")) != 1:
            raise ChatConflict("仅能联系其他用户的在售商品卖家。已有会话请从消息中心进入。")
        product = Product.objects.get(pk=product_id)
        conversation, created = Conversation.objects.get_or_create(product=product, buyer=buyer, defaults={"seller": product.seller})
        if created:
            TradeNotice.objects.create(conversation=conversation, recipient=product.seller, event="CONSULT")
        return conversation


def send_message(conversation, user, content, client_id, image=None):
    if user.pk not in (conversation.buyer_id, conversation.seller_id):
        raise PermissionDenied
    prepared = prepare_image(image) if image else None
    written = []
    try:
        with transaction.atomic():
            Conversation.objects.filter(pk=conversation.pk).update(updated_at=F("updated_at"))
            existing = Message.objects.filter(conversation=conversation, sender=user, client_id=client_id).first()
            digest = prepared.digest if prepared else ''
            if existing:
                if existing.kind == 'PRICE_CHANGE' or existing.content != content or existing.image_digest != digest:
                    raise ChatConflict("重复请求标识已用于另一条消息，请重新发送。")
                return existing
            now = timezone.now()
            sent = Message.objects.filter(sender=user).exclude(kind='PRICE_CHANGE')
            if sent.filter(created_at__gte=now-timedelta(seconds=1)).exists() or sent.filter(created_at__gte=now-timedelta(minutes=1)).count() >= 20:
                raise RateLimited
            message = Message(conversation=conversation, sender=user, content=content, client_id=client_id,
                              kind='IMAGE' if prepared else 'TEXT', image_digest=digest)
            if prepared:
                name = uuid.uuid4().hex
                for field, data, suffix in ((message.image, prepared.full, 'full'), (message.thumbnail, prepared.thumbnail, 'thumb')):
                    field.save(f'{name}-{suffix}.jpg', ContentFile(data), save=False)
                    written.append((field.storage, field.name))
            message.save(force_insert=True)
            Conversation.objects.filter(pk=conversation.pk).update(updated_at=now)
            return message
    except Exception:
        for storage, name in written:
            storage.delete(name)
        raise


def notify_price_change(product, old_price, new_price):
    """Caller holds the product write transaction; never call from demo seeding."""
    if old_price == new_price:
        return
    if not transaction.get_connection().in_atomic_block:
        raise RuntimeError('Price notifications require the product transaction.')
    conversations = list(Conversation.objects.filter(product=product, seller_id=product.seller_id).exclude(buyer_id=product.seller_id))
    event = uuid.uuid4()
    Message.objects.bulk_create([Message(conversation=c, sender_id=product.seller_id, kind='PRICE_CHANGE',
        content='商品价格已更新', product_title=product.title, old_price=old_price, new_price=new_price, price_event=event)
        for c in conversations])
    if conversations:
        Conversation.objects.filter(pk__in=[c.pk for c in conversations]).update(updated_at=timezone.now())


def unread_for(user):
    return Message.objects.filter(Q(conversation__buyer=user) | Q(conversation__seller=user), read_at__isnull=True).exclude(sender=user)
