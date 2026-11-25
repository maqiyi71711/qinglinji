from decimal import Decimal
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from market.models import Product
from orders.models import Order


class ModelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.seller = User.objects.create_user(username="qa_seller")
        cls.buyer = User.objects.create_user(username="qa_buyer")
        cls.other_buyer = User.objects.create_user(username="qa_other_buyer")
        cls.product = Product.objects.create(
            seller=cls.seller, title="测试教材", description="仅用于自动化测试",
            price=Decimal("20.00"), category="BOOK", campus="测试校区",
        )

    def create_order(self, buyer=None, **extra):
        data = {
            "product": self.product,
            "buyer": buyer or self.buyer,
            "total_price": Decimal("20.00"),
            "meetup_location": "测试面交点",
            "meetup_time": timezone.now() + timedelta(days=1),
        }
        data.update(extra)
        return Order.objects.create(**data)

    def test_product_defaults_and_persistence(self):
        product = Product.objects.get(pk=self.product.pk)
        self.assertEqual(product.status, "ON_SALE")
        self.assertEqual(product.price, Decimal("20.00"))
        self.assertEqual(product.seller, self.seller)
        self.assertEqual(product.category, "BOOK")

    def test_order_defaults_and_persistence(self):
        order = self.create_order()
        order.refresh_from_db()
        self.assertEqual(order.status, "PENDING")
        self.assertEqual(order.product, self.product)
        self.assertEqual(order.buyer, self.buyer)
        self.assertEqual(order.total_price, Decimal("20.00"))
        self.assertEqual(order.meetup_location, "测试面交点")

    def test_pending_order_blocks_second_active_order(self):
        self.create_order()
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.create_order(buyer=self.other_buyer)

    def test_confirmed_order_blocks_second_active_order(self):
        self.create_order(status="CONFIRMED")
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.create_order(buyer=self.other_buyer)

    def test_cancelled_order_does_not_block_new_active_order(self):
        self.create_order(status="CANCELLED")
        order = self.create_order(buyer=self.other_buyer)
        self.assertEqual(order.status, "PENDING")
