from decimal import Decimal
from django.core import signing

SALT = "qinglinji.booking-price.v1"


def price_quote(product):
    return signing.dumps({"product": product.pk, "price": str(product.price)}, salt=SALT)


def quote_price(token, product_id):
    data = signing.loads(token, salt=SALT, max_age=3600)
    if data["product"] != product_id:
        raise signing.BadSignature("商品不匹配")
    return Decimal(data["price"])
