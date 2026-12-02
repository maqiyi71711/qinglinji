"""Conditional writes and atomic state transitions, including SQLite."""
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.utils import timezone
from market.models import Product
from .models import Order
from .alerts import notify

ACTIVE = ("PENDING", "CONFIRMED")


class TradeConflict(Exception):
    pass


def reserve(product_id, buyer, data):
    data = data.copy()
    expected_price = data.pop("_expected_price", None)
    with transaction.atomic():
        # First SQL is a conditional write. Read the price only after claiming
        # the product, so a concurrent seller edit cannot create a stale snapshot.
        available = Product.objects.filter(pk=product_id, status="ON_SALE")
        if expected_price is not None:
            available = available.filter(price=expected_price)
        claimed = available.exclude(
            seller=buyer,
        ).update(status="RESERVED", updated_at=timezone.now())
        if claimed != 1:
            raise TradeConflict("商品价格或状态已变化，请核对最新价格后重新确认预约。")
        product = Product.objects.get(pk=product_id)
        if Order.objects.filter(product=product, status__in=ACTIVE).exists():
            raise TradeConflict("此商品已有进行中的订单，不能重复预约。")
        if data["meetup_time"] <= timezone.now():
            raise TradeConflict("面交时间已过，请重新选择未来时间。")
        order = Order.objects.create(product=product, buyer=buyer,
                                     total_price=product.price, status="PENDING", **data)
        notify(order, "RESERVE", product.seller_id)
        return order


def transition(order, actor, action):
    rules = {
        "confirm": (("PENDING",), "CONFIRMED", "RESERVED", order.product.seller_id),
        "complete": (("CONFIRMED",), "COMPLETED", "SOLD", order.buyer_id),
        "cancel": (ACTIVE, "CANCELLED", "ON_SALE", None),
        "reject": (("PENDING",), "CANCELLED", "ON_SALE", order.product.seller_id),
    }
    previous, target, product_target, required_actor = rules[action]
    if actor.pk not in (order.buyer_id, order.product.seller_id):
        raise PermissionDenied("你无权操作此订单。")
    if required_actor is not None and actor.pk != required_actor:
        raise PermissionDenied("当前身份不能执行此操作。")
    with transaction.atomic():
        # First write serializes competing transitions. Subsequent failures roll
        # back both this order write and any product change.
        if Order.objects.filter(pk=order.pk, status__in=previous).update(
            status=target, updated_at=timezone.now(),
        ) != 1:
            raise TradeConflict("订单状态已变化，不能重复操作或跳过交易步骤。")
        if Order.objects.filter(product_id=order.product_id, status__in=ACTIVE).exclude(pk=order.pk).exists():
            raise TradeConflict("商品的有效订单关系异常，请联系管理员核查。")
        if Product.objects.filter(pk=order.product_id, status="RESERVED").update(
            status=product_target, updated_at=timezone.now(),
        ) != 1:
            raise TradeConflict("商品当前状态与订单不一致，本次操作已撤销，请联系管理员。")

        participants = {order.buyer_id, order.product.seller_id}
        if action == "complete":
            notify(order, "COMPLETE", *participants)
            notify(order, "REVIEW", *participants)
        else:
            notify(order, action.upper(), *(participants - {actor.pk}))
