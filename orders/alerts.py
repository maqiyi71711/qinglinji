from django.db.models import Q
from django.urls import reverse

from .models import TradeNotice


def notify(order, event, *recipients):
    TradeNotice.objects.bulk_create([
        TradeNotice(order=order, event=event, recipient_id=pk) for pk in set(recipients)
    ], ignore_conflicts=True)


def notices_for(user):
    return TradeNotice.objects.filter(recipient=user).filter(
        Q(order__buyer=user) | Q(order__product__seller=user) |
        Q(conversation__buyer=user) | Q(conversation__seller=user)
    )


def unread_count(user):
    return notices_for(user).filter(read_at__isnull=True).count()


def notice_url(notice):
    if notice.conversation_id:
        return reverse("chat:detail", args=[notice.conversation_id])
    if notice.event == "REVIEW":
        return reverse("orders:review", args=[notice.order_id])
    return reverse("orders:detail", args=[notice.order_id])
