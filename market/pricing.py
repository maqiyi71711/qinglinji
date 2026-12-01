from django.db import transaction
from django.db.models import F, Q
from django.utils import timezone
from orders.models import Order
from .models import Product


def update_product(product_id, seller, values, version=None, price_only=False):
    """Serialize SQLite writes before reading old price and writing event snapshots."""
    with transaction.atomic():
        products = Product.objects.filter(pk=product_id, seller=seller,
            status__in=('ON_SALE',) if price_only else ('ON_SALE', 'OFF_SHELF')).exclude(
            pk__in=Order.objects.filter(status__in=('PENDING', 'CONFIRMED')).values('product_id'))
        if version is not None:
            products = products.filter(updated_at=version)
        if 'price' in values:
            products = products.filter(Q(price=values['price']) | Q(status='ON_SALE'))
        if products.update(updated_at=F('updated_at')) != 1:
            raise ValueError('商品状态或内容已变化，只有无有效预约的在售商品可以改价。请重新打开页面。')
        product = Product.objects.get(pk=product_id)
        old_price = product.price
        products.update(**values, updated_at=timezone.now())
        product.refresh_from_db()
        from chat.services import notify_price_change
        notify_price_change(product, old_price, product.price)
        return product
