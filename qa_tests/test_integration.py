from datetime import timedelta
from decimal import Decimal
from io import BytesIO
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.urls import resolve, reverse
from django.utils import timezone
from PIL import Image

from market.models import Product
from orders.models import Order
from orders.quotes import price_quote


class IntegratedFlowTests(TestCase):
    def setUp(self):
        temporary_media = TemporaryDirectory()
        self.addCleanup(temporary_media.cleanup)
        self.enterContext(override_settings(MEDIA_ROOT=temporary_media.name))

    def register(self, client, username):
        password = "Fixture-Only!4827"
        response = client.post(reverse("accounts:register"), {
            "username": username, "password1": password, "password2": password,
        })
        self.assertRedirects(response, reverse("accounts:profile"))
        client.post(reverse("accounts:logout"))
        self.assertRedirects(client.post(reverse("accounts:login"), {
            "username": username, "password": password,
        }), reverse("home"))

    def test_register_publish_search_reserve_confirm_complete(self):
        seller, buyer = Client(), Client()
        self.register(seller, "flow_seller")
        self.register(buyer, "flow_buyer")
        with BytesIO() as buffer:
            Image.new("RGB", (30, 20), "green").save(buffer, format="PNG")
            photo = SimpleUploadedFile("flow.png", buffer.getvalue(), content_type="image/png")
        response = seller.post(reverse("market:publish"), {
            "title": "联调教材", "description": "带笔记", "price": "18.50", "category": "BOOK",
            "campus": "东校区", "image": photo,
        })
        product = Product.objects.get(title="联调教材")
        self.assertRedirects(response, reverse("catalog:product_detail", args=[product.pk]))
        self.assertTrue(product.image.storage.exists(product.image.name))
        self.assertContains(buyer.get(reverse("market:list"), {"q": "联调", "campus": "东校区"}), "联调教材")
        create_url = reverse("orders:create", kwargs={"product_id": product.pk})
        self.assertContains(buyer.get(reverse("market:detail", kwargs={"id": product.pk})), f'href="{create_url}"')
        self.assertContains(buyer.get(create_url), "填写面交安排")
        response = buyer.post(create_url, {
            "price_quote": price_quote(product),
            "meetup_location": "图书馆门口", "meetup_time": timezone.localtime(
                timezone.now() + timedelta(days=1)).strftime("%Y-%m-%dT%H:%M"), "remark": "下课后见",
        })
        order = Order.objects.get()
        self.assertRedirects(response, reverse("orders:detail", args=[order.pk]))
        self.assertEqual(order.total_price, Decimal("18.50"))
        for action in ("edit", "off_shelf", "relist"):
            self.assertEqual(seller.post(reverse(f"market:{action}", kwargs={"id": product.pk})).status_code, 409)
        self.assertEqual(seller.post(reverse("orders:confirm", args=[order.pk])).status_code, 302)
        self.assertEqual(buyer.post(reverse("orders:complete", args=[order.pk])).status_code, 302)
        product.refresh_from_db()
        order.refresh_from_db()
        self.assertEqual((order.status, product.status), ("COMPLETED", "SOLD"))
        self.assertContains(buyer.get(reverse("orders:detail", args=[order.pk])), "交易已完成")

    def test_market_aliases_resolve_to_real_A_views(self):
        from market import views_manage
        for name, args, view in (
            ("publish", {}, views_manage.product_create), ("mine", {}, views_manage.product_mine),
            ("edit", {"id": 1}, views_manage.product_edit),
            ("off_shelf", {"id": 1}, views_manage.product_off_shelf),
            ("relist", {"id": 1}, views_manage.product_relist),
        ):
            with self.subTest(name=name):
                self.assertIs(resolve(reverse(f"market:{name}", kwargs=args)).func, view)

    def test_navigation_keeps_order_center_after_profile_redesign(self):
        user = get_user_model().objects.create_user(username="nav_user")
        self.client.force_login(user)
        profile = self.client.get(reverse("accounts:profile"))
        self.assertContains(profile, f'href="{reverse("orders:list")}"', count=1)
        self.assertNotContains(profile, "我的交易")
        self.assertContains(profile, "我收到的评价")


class AdminSafetyTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.staff = User.objects.create_superuser(username="fixture_admin", email="fixture@example.test")
        cls.seller = User.objects.create_user(username="admin_seller")
        cls.buyer = User.objects.create_user(username="admin_buyer")

    def setUp(self):
        self.client.force_login(self.staff)
        self.product = Product.objects.create(seller=self.seller, title="后台商品", price=20, campus="东校区", description="测试")

    def order(self):
        return Order.objects.create(product=self.product, buyer=self.buyer, total_price=20,
                                    meetup_location="门口", meetup_time=timezone.now() + timedelta(days=1))

    def off_shelf(self):
        return self.client.post(reverse("admin:market_product_changelist"), {
            "action": "safe_off_shelf", "_selected_action": [self.product.pk],
        })

    def test_safe_off_shelf_only_available_without_active_order(self):
        self.assertEqual(self.off_shelf().status_code, 302)
        self.product.refresh_from_db()
        self.assertEqual(self.product.status, "OFF_SHELF")
        for state in ("RESERVED", "SOLD", "OFF_SHELF"):
            Product.objects.filter(pk=self.product.pk).update(status=state)
            self.off_shelf()
            self.product.refresh_from_db()
            self.assertEqual(self.product.status, state)

    def test_active_order_blocks_even_inconsistent_on_sale_product(self):
        self.order()
        self.off_shelf()
        self.product.refresh_from_db()
        self.assertEqual(self.product.status, "ON_SALE")

    def test_order_admin_cannot_add_change_delete_or_bulk_delete(self):
        order = self.order()
        url = reverse("admin:orders_order_change", args=[order.pk])
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertEqual(self.client.post(url, {"status": "COMPLETED", "buyer": self.staff.pk}).status_code, 403)
        self.assertEqual(self.client.get(reverse("admin:orders_order_add")).status_code, 403)
        self.assertEqual(self.client.post(reverse("admin:orders_order_delete", args=[order.pk]), {"post": "yes"}).status_code, 403)
        self.client.post(reverse("admin:orders_order_changelist"), {
            "action": "delete_selected", "_selected_action": [order.pk], "post": "yes",
        })
        order.refresh_from_db()
        self.assertEqual((order.status, order.buyer_id), ("PENDING", self.buyer.pk))

    def test_product_admin_readonly_and_no_delete(self):
        url = reverse("admin:market_product_change", args=[self.product.pk])
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertEqual(self.client.post(url, {
            "status": "SOLD", "seller": self.buyer.pk, "price": "0.01", "_save": "保存",
        }).status_code, 403)
        self.product.refresh_from_db()
        self.assertEqual((self.product.status, self.product.seller_id, self.product.price), ("ON_SALE", self.seller.pk, Decimal("20")))
        self.assertEqual(self.client.post(reverse("admin:market_product_delete", args=[self.product.pk]), {"post": "yes"}).status_code, 403)

    def test_admin_search_and_filters(self):
        order = self.order()
        self.assertContains(self.client.get(reverse("admin:market_product_changelist"), {
            "q": "后台", "category__exact": "OTHER", "status__exact": "ON_SALE", "campus": "东校区",
        }), "后台商品")
        self.assertContains(self.client.get(reverse("admin:orders_order_changelist"), {
            "q": "admin_buyer", "status__exact": "PENDING",
        }), f"{order.total_price:.2f}")

    def test_regular_user_cannot_access_admin_or_execute_action(self):
        self.client.force_login(self.seller)
        for url in (reverse("admin:index"), reverse("admin:market_product_changelist"), reverse("admin:orders_order_changelist")):
            self.assertEqual(self.client.get(url).status_code, 302)
        self.assertEqual(self.off_shelf().status_code, 302)
        self.product.refresh_from_db()
        self.assertEqual(self.product.status, "ON_SALE")
