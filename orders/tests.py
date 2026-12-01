from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal
from threading import Barrier
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import IntegrityError, OperationalError, close_old_connections, connections, transaction
from django.test import Client, TestCase, TransactionTestCase
from django.urls import reverse
from django.utils import timezone

from market.models import Product
from .models import Order
from .services import TradeConflict, reserve
from .quotes import price_quote


class OrderTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.seller = User.objects.create_user(username="order_seller")
        cls.buyer = User.objects.create_user(username="order_buyer")
        cls.stranger = User.objects.create_user(username="order_stranger")
        cls.product = Product.objects.create(seller=cls.seller, title="测试教材", description="保存良好",
                                             price="20.00", campus="东校区", category="BOOK")

    def setUp(self):
        self.client.force_login(self.buyer)
        self.create_url = reverse("orders:create", kwargs={"product_id": self.product.pk})

    def data(self, **extra):
        self.product.refresh_from_db()
        return {"price_quote": price_quote(self.product), "meetup_location": "图书馆门口", "meetup_time": timezone.localtime(
            timezone.now() + timedelta(days=2)).strftime("%Y-%m-%dT%H:%M"), "remark": "谢谢", **extra}

    def book(self):
        self.assertEqual(self.client.post(self.create_url, self.data()).status_code, 302)
        return Order.objects.get(product=self.product)

    def url(self, action, order):
        return reverse(f"orders:{action}", kwargs={"id": order.pk})

    def assert_states(self, order, order_status, product_status):
        order.refresh_from_db()
        self.product.refresh_from_db()
        self.assertEqual((order.status, self.product.status), (order_status, product_status))

    def test_anonymous_requires_login(self):
        self.client.logout()
        for method in (self.client.get, self.client.post):
            self.assertRedirects(method(self.create_url), f"{reverse('accounts:login')}?next={self.create_url}")

    def test_get_form_does_not_reserve(self):
        response = self.client.get(self.create_url)
        self.assertContains(response, "填写面交安排")
        self.assertTemplateUsed(response, "base.html")
        self.assertFalse(Order.objects.exists())

    def test_create_uses_server_price_and_identity(self):
        response = self.client.post(self.create_url, self.data(total_price="0.01", buyer=self.stranger.pk, status="COMPLETED"))
        order = Order.objects.get()
        self.assertRedirects(response, self.url("detail", order))
        self.assertEqual((order.total_price, order.buyer_id), (Decimal("20.00"), self.buyer.pk))
        self.assertTrue(timezone.is_aware(order.meetup_time))
        self.assert_states(order, "PENDING", "RESERVED")

    def test_current_price_is_read_after_claim(self):
        def edited_before_claim(product_id, buyer, data):
            Product.objects.filter(pk=product_id).update(price="27.00")
            return reserve(product_id, buyer, data)

        with patch("orders.views.reserve", side_effect=edited_before_claim):
            response = self.client.post(self.create_url, self.data())
            self.assertEqual(response.status_code, 409)
            self.assertFalse(Order.objects.exists())
        order = self.book()
        self.assertEqual(order.total_price, Decimal("27.00"))

    def test_self_purchase_is_refused_for_get_and_post(self):
        self.client.force_login(self.seller)
        for method in (self.client.get, self.client.post):
            self.assertEqual(method(self.create_url, self.data()).status_code, 409)
        self.assertFalse(Order.objects.exists())

    def test_non_sale_products_are_refused(self):
        for status in ("RESERVED", "SOLD", "OFF_SHELF"):
            with self.subTest(status=status):
                Product.objects.filter(pk=self.product.pk).update(status=status)
                expected = 404 if status == "OFF_SHELF" else 409
                self.assertEqual(self.client.post(self.create_url, self.data()).status_code, expected)
                self.assertEqual(self.client.get(self.create_url).status_code, expected)
        self.assertFalse(Order.objects.exists())

    def test_form_validation(self):
        for extra, field in (({"meetup_location": "   "}, "meetup_location"),
                             ({"meetup_location": "地" * 101}, "meetup_location"),
                             ({"remark": "字" * 1001}, "remark"),
                             ({"meetup_time": "bad"}, "meetup_time"),
                             ({"meetup_time": ""}, "meetup_time"),
                             ({"meetup_time": "2000-01-01T12:00"}, "meetup_time")):
            with self.subTest(extra=field):
                response = self.client.post(self.create_url, self.data(**extra))
                self.assertIn(field, response.context["form"].errors)
        self.assertFalse(Order.objects.exists())

    def test_duplicate_request_and_other_buyer_refused(self):
        order = self.book()
        for user in (self.buyer, self.stranger):
            self.client.force_login(user)
            self.assertEqual(self.client.post(self.create_url, self.data()).status_code, 409)
        self.assertEqual(Order.objects.count(), 1)
        self.assert_states(order, "PENDING", "RESERVED")

    def test_database_active_unique_constraint(self):
        order = self.book()
        for state in ("PENDING", "CONFIRMED"):
            Order.objects.filter(pk=order.pk).update(status=state)
            with self.assertRaises(IntegrityError), transaction.atomic():
                Order.objects.create(product=self.product, buyer=self.stranger, total_price=20,
                                     meetup_location="门口", meetup_time=timezone.now())

    def test_seller_confirm_and_buyer_complete(self):
        order = self.book()
        self.client.force_login(self.seller)
        self.assertRedirects(self.client.post(self.url("confirm", order)), self.url("detail", order))
        self.assert_states(order, "CONFIRMED", "RESERVED")
        self.client.force_login(self.buyer)
        self.assertRedirects(self.client.post(self.url("complete", order)), self.url("detail", order))
        self.assert_states(order, "COMPLETED", "SOLD")
        self.assertContains(self.client.get(self.url("detail", order)), "交易已完成")

    def test_wrong_participant_role_refused(self):
        order = self.book()
        self.assertEqual(self.client.post(self.url("confirm", order)).status_code, 403)
        self.client.force_login(self.seller)
        self.assertEqual(self.client.post(self.url("complete", order)).status_code, 403)
        self.assert_states(order, "PENDING", "RESERVED")

    def test_participants_can_cancel_pending_or_confirmed(self):
        for actor in (self.buyer, self.seller):
            for state in ("PENDING", "CONFIRMED"):
                with self.subTest(actor=actor.username, state=state):
                    self.client.force_login(self.buyer)
                    response = self.client.post(self.create_url, self.data())
                    self.assertEqual(response.status_code, 302)
                    order = Order.objects.filter(status="PENDING").get()
                    Order.objects.filter(pk=order.pk).update(status=state)
                    self.client.force_login(actor)
                    self.assertEqual(self.client.post(self.url("cancel", order)).status_code, 302)
                    self.assert_states(order, "CANCELLED", "ON_SALE")

    def test_illegal_and_duplicate_transitions_refused(self):
        order = self.book()
        self.assertEqual(self.client.post(self.url("complete", order)).status_code, 409)
        self.client.force_login(self.seller)
        self.client.post(self.url("confirm", order))
        self.assertEqual(self.client.post(self.url("confirm", order)).status_code, 409)
        self.client.force_login(self.buyer)
        self.client.post(self.url("complete", order))
        for action in ("complete", "cancel"):
            self.assertEqual(self.client.post(self.url(action, order)).status_code, 409)
        self.assert_states(order, "COMPLETED", "SOLD")

    def test_historical_order_cannot_change_new_reservation(self):
        old = self.book()
        self.client.post(self.url("cancel", old))
        self.client.force_login(self.stranger)
        self.client.post(self.create_url, self.data())
        new = Order.objects.exclude(pk=old.pk).get()
        self.client.force_login(self.buyer)
        self.assertEqual(self.client.post(self.url("cancel", old)).status_code, 409)
        self.client.force_login(self.seller)
        self.assertEqual(self.client.post(self.url("confirm", old)).status_code, 409)
        self.assert_states(new, "PENDING", "RESERVED")

    def test_third_party_cannot_view_or_mutate(self):
        order = self.book()
        self.client.force_login(self.stranger)
        self.assertEqual(self.client.get(self.url("detail", order)).status_code, 404)
        for action in ("confirm", "complete", "cancel"):
            self.assertEqual(self.client.post(self.url(action, order)).status_code, 404)
        self.assertNotContains(self.client.get(reverse("orders:list")), "测试教材")

    def test_state_changes_require_post_login_and_csrf(self):
        order = self.book()
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.seller)
        self.assertEqual(client.post(self.create_url, self.data()).status_code, 403)
        for action in ("confirm", "complete", "cancel"):
            self.assertEqual(client.get(self.url(action, order)).status_code, 405)
            self.assertEqual(client.post(self.url(action, order)).status_code, 403)
        client.get(self.url("detail", order))
        token = client.cookies["csrftoken"].value
        self.assertEqual(client.post(self.url("confirm", order), {"csrfmiddlewaretoken": token}).status_code, 302)
        client.logout()
        client.get(reverse("accounts:login"))
        token = client.cookies["csrftoken"].value
        self.assertEqual(client.post(self.url("cancel", order), {"csrfmiddlewaretoken": token}).status_code, 302)

    def test_create_rolls_back_on_integrity_failure(self):
        with patch("orders.services.Order.objects.create", side_effect=IntegrityError("collision")):
            self.assertEqual(self.client.post(self.create_url, self.data()).status_code, 409)
        self.product.refresh_from_db()
        self.assertEqual(self.product.status, "ON_SALE")
        self.assertFalse(Order.objects.exists())

    def test_lock_conflict_returns_clear_message_and_no_order(self):
        with patch("orders.services.Order.objects.create", side_effect=OperationalError("database is locked")):
            response = self.client.post(self.create_url, self.data())
            self.assertContains(response, "数据库正忙", status_code=409)
        self.product.refresh_from_db()
        self.assertEqual(self.product.status, "ON_SALE")
        self.assertFalse(Order.objects.exists())

    def test_inconsistent_product_state_rolls_back_transition(self):
        order = self.book()
        Product.objects.filter(pk=self.product.pk).update(status="OFF_SHELF")
        self.client.force_login(self.seller)
        self.assertEqual(self.client.post(self.url("confirm", order)).status_code, 409)
        self.assert_states(order, "PENDING", "OFF_SHELF")

    def test_product_write_failure_rolls_back_order_transition(self):
        order = self.book()
        self.client.force_login(self.seller)
        with patch("orders.services.Product.objects.filter") as products:
            products.return_value.update.side_effect = OperationalError("database is locked")
            self.assertEqual(self.client.post(self.url("confirm", order)).status_code, 409)
        self.assert_states(order, "PENDING", "RESERVED")

    def test_existing_active_order_rolls_back_claim_even_if_product_is_on_sale(self):
        order = self.book()
        Product.objects.filter(pk=self.product.pk).update(status="ON_SALE")
        self.client.force_login(self.stranger)
        self.assertEqual(self.client.post(self.create_url, self.data()).status_code, 409)
        self.assertEqual(Order.objects.count(), 1)
        self.assert_states(order, "PENDING", "ON_SALE")

    def test_missing_ids_return_404(self):
        self.assertEqual(self.client.get(reverse("orders:create", args=[99999])).status_code, 404)
        self.assertEqual(self.client.get(reverse("orders:detail", args=[99999])).status_code, 404)

    def test_order_tabs_and_empty_state(self):
        self.assertContains(self.client.get(reverse("orders:list")), "还没有相关订单")
        order = self.book()
        self.assertContains(self.client.get(reverse("orders:list")), "测试教材")
        self.client.force_login(self.seller)
        self.assertContains(self.client.get(reverse("orders:list"), {"tab": "selling"}), "测试教材")
        self.assertContains(self.client.get(self.url("detail", order)), "图书馆门口")


class SQLiteCompetitionTests(TransactionTestCase):
    def test_two_connections_compete_for_same_product(self):
        User = get_user_model()
        seller = User.objects.create_user(username="concurrent_seller")
        buyers = [User.objects.create_user(username=f"concurrent_buyer_{i}") for i in range(2)]
        product = Product.objects.create(seller=seller, title="竞争商品", price=20, campus="校园", description="测试")
        barrier = Barrier(2)
        data = {"meetup_location": "图书馆", "meetup_time": timezone.now() + timedelta(days=1), "remark": ""}

        def worker(buyer):
            close_old_connections()
            try:
                barrier.wait(timeout=10)
                try:
                    return ("created", reserve(product.pk, buyer, data).pk)
                except TradeConflict:
                    return ("conflict", None)
                except OperationalError as exc:
                    if "locked" not in str(exc).lower() and "busy" not in str(exc).lower():
                        raise
                    return ("locked", None)
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(worker, buyers))
        self.assertEqual(sum(state == "created" for state, _ in results), 1, results)
        self.assertEqual(Order.objects.filter(product=product, status="PENDING").count(), 1)
        product.refresh_from_db()
        self.assertEqual(product.status, "RESERVED")
