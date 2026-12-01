from datetime import timedelta
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from market.models import Product
from orders.models import Order


class SyncTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.seller = User.objects.create_user(username="sync_seller")
        cls.buyer = User.objects.create_user(username="sync_buyer")
        cls.other = User.objects.create_user(username="sync_other")
        cls.product = Product.objects.create(seller=cls.seller, title="同步教材", description="测试",
                                             price=20, category="BOOK", campus="东校区")
        cls.order = Order.objects.create(product=cls.product, buyer=cls.buyer, total_price=20,
                                         meetup_location="私人地点", remark="私人备注",
                                         meetup_time=timezone.now() + timedelta(days=1))

    def test_product_latest_price_and_status(self):
        url = f"/sync/product/{self.product.pk}/"
        first = self.client.get(url).json()
        self.assertIn("20.00", first["html"])
        Product.objects.filter(pk=self.product.pk).update(price=25, status="RESERVED")
        new = self.client.get(url, {"revision": first["revision"]}).json()
        self.assertTrue(new["changed"])
        self.assertIn("25.00", new["html"])
        self.assertIn("已被预订", new["html"])

    def test_unchanged_has_small_payload_no_html_even_authenticated_csrf(self):
        self.client.force_login(self.buyer)
        first = self.client.get("/sync/orders/").json()
        response = self.client.get("/sync/orders/", {"revision": first["revision"]})
        self.assertFalse(response.json()["changed"])
        self.assertNotIn("html", response.json())
        self.assertLess(len(response.content), 200)
        self.assertIn("no-store", response["Cache-Control"])

    def test_invisible_product_404_and_sold_readonly(self):
        Product.objects.filter(pk=self.product.pk).update(status="OFF_SHELF")
        url = f"/sync/product/{self.product.pk}/"
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.force_login(self.seller)
        self.assertEqual(self.client.get(url).status_code, 200)
        Product.objects.filter(pk=self.product.pk).update(status="SOLD")
        self.client.force_login(self.buyer)
        html = self.client.get(url).json()["html"]
        self.assertIn("已售出", html)
        self.assertNotIn(f'href="/orders/create/{self.product.pk}/"', html)

    def test_search_filter_sort_and_pagination(self):
        for index in range(14):
            Product.objects.create(seller=self.seller, title=f"分页教材{index}", description="测试",
                                   price=index+1, category="BOOK", campus="东校区")
        data = {"q": "分页", "category": "BOOK", "campus": "东校区", "sort": "price_desc", "page": 2}
        first = self.client.get("/sync/products/", data).json()
        html = first["html"]
        self.assertIn("分页教材0", html)
        self.assertNotIn("分页教材13", html)
        self.assertIn('value="分页"', html)
        unchanged = self.client.get("/sync/products/", {**data, "revision": first["revision"]}).json()
        self.assertFalse(unchanged["changed"])
        self.assertEqual(self.client.get("/sync/textbooks/", data).status_code, 200)
        Product.objects.filter(pk=self.product.pk).update(status="OFF_SHELF")
        self.assertNotIn("同步教材", self.client.get("/sync/products/").json()["html"])

    def test_private_orders_require_login_and_participant(self):
        url = f"/sync/order/{self.order.pk}/"
        self.assertEqual(self.client.get(url).status_code, 401)
        self.assertEqual(self.client.get("/sync/orders/").status_code, 401)
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertNotIn("私人地点", self.client.get("/sync/orders/").json()["html"])
        for user in (self.seller, self.buyer):
            self.client.force_login(user)
            self.assertIn("私人地点", self.client.get(url).json()["html"])

    def test_order_state_refresh_changes_actions(self):
        self.client.force_login(self.buyer)
        url = f"/sync/order/{self.order.pk}/"
        first = self.client.get(url).json()
        self.assertNotIn("确认交易完成</button>", first["html"])
        Order.objects.filter(pk=self.order.pk).update(status="CONFIRMED")
        data = self.client.get(url, {"revision": first["revision"]}).json()
        self.assertTrue(data["changed"])
        self.assertIn("确认交易完成</button>", data["html"])

    def test_read_only_and_xss_escaping(self):
        self.client.force_login(self.buyer)
        for path in ("/sync/home/", "/sync/products/", f"/sync/product/{self.product.pk}/", "/sync/orders/", f"/sync/order/{self.order.pk}/"):
            self.assertEqual(self.client.post(path, {"status": "SOLD"}).status_code, 405)
            self.assertEqual(self.client.get(path).status_code, 200)
        self.product.refresh_from_db()
        self.assertEqual(self.product.status, "ON_SALE")
        Product.objects.filter(pk=self.product.pk).update(title='<script>alert("x")</script>')
        html = self.client.get(f"/sync/product/{self.product.pk}/").json()["html"]
        self.assertNotIn('<script>alert("x")</script>', html)
        self.assertIn("&lt;script&gt;", html)

    def test_only_relevant_pages_have_timer_and_forms_do_not(self):
        self.client.force_login(self.buyer)
        for path in ("/", "/products/", f"/products/{self.product.pk}/", "/orders/"):
            self.assertContains(self.client.get(path), 'data-sync-interval="4"')
        for path in ("/accounts/profile/", "/products/new/", f"/orders/create/{self.product.pk}/"):
            self.assertNotContains(self.client.get(path), 'src="/static/sync/live.js"')
