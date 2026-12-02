from django.db.models import Exists, F, OuterRef, Q

from .models import Review


def published_reviews():
    """A valid reciprocal submission unlocks each unmoderated review."""
    reciprocal = Review.objects.filter(
        order_id=OuterRef("order_id"),
        author_id=OuterRef("recipient_id"),
        recipient_id=OuterRef("author_id"),
    )
    return Review.objects.filter(hidden=False, order__status="COMPLETED").filter(
        Q(author_id=F("order__buyer_id"), recipient_id=F("order__product__seller_id"))
        | Q(author_id=F("order__product__seller_id"), recipient_id=F("order__buyer_id")),
        Exists(reciprocal),
    )
