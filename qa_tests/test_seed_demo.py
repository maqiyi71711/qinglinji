import secrets
from contextlib import redirect_stdout
from datetime import timedelta
from io import StringIO
from unittest.mock import patch
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone
from PIL import Image

from market.models import Product
from orders.models import Order
from qa_tests.seed_demo import LEGACY_PREFIX, seed_demo


class DemoSeedTests(TestCase):
    def setUp(self):
        media = self.enterContext(TemporaryDirectory())
        self.enterContext(override_settings(MEDIA_ROOT=media))

    def test_backfills_legacy_image_without_replacing_existing_image(self):
        User = get_user_model()
        seller = User.objects.create_user(username="seller_demo")
        User.objects.create_user(username="buyer_demo")
        User.objects.create_user(username="buyer_test")
        legacy = Product.objects.create(
            seller=seller, title="高等数学教材", description=LEGACY_PREFIX + "教材笔记少，保存良好",
            category="BOOK", price=20, campus="演示校区", status="SOLD",
        )
        existing = Product.objects.create(
            seller=seller, title="校园帆布包", description=LEGACY_PREFIX + "自定义描述",
            category="OTHER", price=12, campus="演示校区", image="products/existing.png",
        )
        with patch("qa_tests.seed_demo.ensure_local_database"), redirect_stdout(StringIO()):
            seed_demo()
        legacy.refresh_from_db()
        existing.refresh_from_db()
        self.assertEqual(legacy.status, "SOLD")
        self.assertTrue(legacy.image.storage.exists(legacy.image.name))
        self.assertEqual(existing.image.name, "products/existing.png")
        self.assertEqual(existing.description, LEGACY_PREFIX + "自定义描述")

    def test_seed_is_repeatable_and_preserves_passwords_states_and_orders(self):
        password = secrets.token_urlsafe(24)
        # The local-database guard is bypassed only inside this independent test DB.
        with patch("qa_tests.seed_demo.ensure_local_database"), redirect_stdout(StringIO()):
            with patch("qa_tests.seed_demo.getpass", return_value=password):
                seed_demo()
            User = get_user_model()
            self.assertEqual(User.objects.count(), 3)
            self.assertEqual(Product.objects.count(), 30)
            hashes = dict(User.objects.values_list("username", "password"))
            product = Product.objects.first()
            Product.objects.filter(pk=product.pk).update(status="RESERVED")
            order = Order.objects.create(
                product=product, buyer=User.objects.get(username="buyer_demo"), total_price=product.price,
                meetup_location="校园门口", meetup_time=timezone.now() + timedelta(days=1),
            )
            with patch("qa_tests.seed_demo.getpass", side_effect=AssertionError("Existing passwords must not be reset")):
                seed_demo()
        self.assertEqual(dict(User.objects.values_list("username", "password")), hashes)
        self.assertEqual(Product.objects.count(), 30)
        product.refresh_from_db()
        order.refresh_from_db()
        self.assertEqual((product.status, order.status), ("RESERVED", "PENDING"))
        self.assertEqual({
            code: Product.objects.filter(category=code).count() for code, _ in Product.CATEGORY_CHOICES
        }, {"BOOK": 8, "DIGITAL": 8, "DAILY": 8, "OTHER": 6})
        self.assertEqual(len(set(Product.objects.values_list("image", flat=True))), 30)
        for product in Product.objects.all():
            with product.image.open("rb") as source, Image.open(source) as image:
                self.assertEqual(image.size, (880, 660))
                image.verify()
