import secrets
from contextlib import redirect_stdout
from datetime import timedelta
from io import StringIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from market.models import Product
from orders.models import Order
from qa_tests.seed_demo import seed_demo


class DemoSeedTests(TestCase):
    def test_seed_is_repeatable_and_preserves_passwords_states_and_orders(self):
        password = secrets.token_urlsafe(24)
        # The local-database guard is bypassed only inside this independent test DB.
        with patch("qa_tests.seed_demo.ensure_local_database"), redirect_stdout(StringIO()):
            with patch("qa_tests.seed_demo.getpass", return_value=password):
                seed_demo()
            User = get_user_model()
            self.assertEqual(User.objects.count(), 3)
            self.assertEqual(Product.objects.count(), 8)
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
        self.assertEqual(Product.objects.count(), 8)
        product.refresh_from_db()
        order.refresh_from_db()
        self.assertEqual((product.status, order.status), ("RESERVED", "PENDING"))
