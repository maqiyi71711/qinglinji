from django.contrib.auth.models import User
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from orders.models import Order

from .models import Product


class SellingTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.seller = User.objects.create_user("seller")
        cls.buyer = User.objects.create_user("buyer")
        cls.sale = cls.product(cls.seller, "在售台灯", "ON_SALE")
        cls.reserved = cls.product(cls.seller, "已约球拍", "RESERVED")
        cls.sold = cls.product(cls.seller, "已售书籍", "SOLD")
        cls.off_shelf = cls.product(cls.seller, "下架文具", "OFF_SHELF")
        cls.other = cls.product(cls.buyer, "他人的背包", "ON_SALE")
        cls.order = Order.objects.create(product=cls.reserved, buyer=cls.buyer, total_price=15,
                                         meetup_location="图书馆", meetup_time=timezone.now())

    @staticmethod
    def product(owner, title, status):
        return Product.objects.create(seller=owner, title=title, status=status, price=15, campus="东校区")

    def setUp(self):
        self.client.force_login(self.seller)
        self.url = reverse("catalog:product_selling")

    def test_independent_template_scopes_products_counts_and_links(self):
        self.assertEqual(self.url, "/products/selling/")
        self.assertEqual(Client().get(self.url).status_code, 302)
        response = self.client.get(self.url)
        self.assertTemplateUsed(response, "market/manage/selling.html")
        self.assertEqual({product.pk for product in response.context["page_obj"]}, {self.sale.pk, self.reserved.pk})
        self.assertContains(response, "在售 · 1")
        self.assertContains(response, "已预约 · 1")
        self.assertContains(response, reverse("catalog:product_price", args=[self.sale.pk]))
        self.assertContains(response, reverse("orders:detail", args=[self.order.pk]))
        for route in ("product_price", "product_edit", "product_off_shelf"):
            self.assertNotContains(response, reverse(f"catalog:{route}", args=[self.reserved.pk]))
        for item in (self.sold, self.off_shelf, self.other):
            self.assertNotContains(response, item.title)
        self.assertContains(self.client.get(reverse("accounts:profile")), self.url)
        self.assertContains(self.client.get(reverse("orders:list")), self.url)
        mine = self.client.get(reverse("catalog:product_mine"))
        self.assertTemplateUsed(mine, "market/manage/mine.html")
        self.assertContains(mine, self.off_shelf.title)

    def test_filter_pagination_keeps_state_and_totals(self):
        for i in range(12):
            self.product(self.seller, f"出售商品 {i}", "ON_SALE")
        first = self.client.get(self.url, {"state": "on-sale"})
        second = self.client.get(self.url, {"state": "on-sale", "page": 2})
        self.assertEqual(len(first.context["page_obj"]), 12)
        self.assertEqual([p.pk for p in second.context["page_obj"]], [self.sale.pk])
        self.assertContains(first, "?state=on-sale&amp;page=2")
        self.assertContains(second, "在售 · 13")
        self.assertContains(second, "已预约 · 1")
        reserved = self.client.get(self.url, {"state": "reserved"})
        self.assertEqual([p.pk for p in reserved.context["page_obj"]], [self.reserved.pk])
        self.assertEqual(self.client.get(self.url, {"state": "invalid"}).context["page_obj"].paginator.count, 14)

    def test_selling_sync_preserves_filter_and_seller_scope(self):
        url = reverse("sync-page", kwargs={"kind": "selling"})
        self.assertEqual(Client().get(url).status_code, 401)
        first = self.client.get(url, {"state": "reserved"}).json()
        self.assertIn(self.reserved.title, first["html"])
        self.assertNotIn(self.sale.title, first["html"])
        self.assertNotIn(self.other.title, first["html"])
        self.assertFalse(self.client.get(url, {
            "state": "reserved", "revision": first["revision"],
        }).json()["changed"])
        self.client.force_login(self.buyer)
        self.assertNotIn(self.reserved.title, self.client.get(url).json()["html"])

    def test_reserved_and_foreign_products_reject_forged_mutations(self):
        fields = {"title": "篡改商品", "price": "10", "campus": "东校区", "category": "BOOK"}
        for product, expected in ((self.reserved, 409), (self.other, 404)):
            for route in ("product_price", "product_edit", "product_off_shelf"):
                url = reverse(f"catalog:{route}", args=[product.pk])
                self.assertEqual(self.client.post(url, fields).status_code, expected)
            product.refresh_from_db()
            self.assertEqual(product.price, 15)
            self.assertNotEqual(product.title, fields["title"])
        self.assertEqual(self.reserved.status, "RESERVED")
        self.assertEqual(self.other.status, "ON_SALE")

    def test_valid_sale_operations_and_off_shelf_csrf(self):
        price = reverse("catalog:product_price", args=[self.sale.pk])
        self.assertEqual(self.client.get(price).status_code, 200)
        self.assertEqual(self.client.post(price, {"price": "12.00"}).status_code, 302)
        off_shelf = reverse("catalog:product_off_shelf", args=[self.sale.pk])
        self.assertEqual(self.client.get(off_shelf).status_code, 405)
        secure = Client(enforce_csrf_checks=True)
        secure.force_login(self.seller)
        self.assertEqual(secure.post(off_shelf).status_code, 403)
        page = secure.get(self.url)
        self.assertRedirects(secure.post(off_shelf, {
            "return_to": "selling", "csrfmiddlewaretoken": page.cookies["csrftoken"].value,
        }), self.url)
        self.sale.refresh_from_db()
        self.assertEqual(self.sale.price, 12)
        self.assertEqual(self.sale.status, "OFF_SHELF")
        self.assertNotContains(secure.get(self.url), self.sale.title)
