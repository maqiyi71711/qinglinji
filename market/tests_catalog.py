"""4 号商品展示模块的自动化测试。

覆盖必做功能的验收点：
- 首页展示数据库真实商品，且不展示已下架 / 已售出商品；
- 商品列表的关键词、分类、校区筛选与排序；
- 教材专区只包含 BOOK 分类；
- 商品详情的可见性与下单入口权限（本人、买家、游客、下架、已售出、已预订）。
"""

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import Product

LIST_URL = reverse("catalog:product_list")
TEXTBOOK_URL = reverse("catalog:textbook_list")


def detail_url(product):
    return reverse("catalog:product_detail", args=[product.pk])


class CatalogTestBase(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.seller = User.objects.create_user(
            username="seller4", password="test-pass-4"
        )
        cls.other_seller = User.objects.create_user(
            username="seller4b", password="test-pass-4"
        )
        cls.buyer = User.objects.create_user(
            username="buyer4", password="test-pass-4"
        )

        cls.math_book = Product.objects.create(
            seller=cls.seller,
            title="高等数学教材",
            description="上册，笔记很少，考完就出",
            price="20.00",
            category="BOOK",
            campus="东校区",
            status="ON_SALE",
        )
        cls.linear_book = Product.objects.create(
            seller=cls.other_seller,
            title="线性代数教材",
            description="全新未拆封",
            price="12.00",
            category="BOOK",
            campus="西校区",
            status="ON_SALE",
        )
        cls.headphone = Product.objects.create(
            seller=cls.other_seller,
            title="蓝牙耳机",
            description="用了半年，音质很好",
            price="59.00",
            category="DIGITAL",
            campus="东校区",
            status="RESERVED",
        )
        cls.lamp = Product.objects.create(
            seller=cls.seller,
            title="护眼台灯",
            description="宿舍用，九成新",
            price="35.00",
            category="DAILY",
            campus="东校区",
            status="OFF_SHELF",
        )
        cls.keyboard = Product.objects.create(
            seller=cls.seller,
            title="机械键盘",
            description="青轴，已售出",
            price="80.00",
            category="DIGITAL",
            campus="东校区",
            status="SOLD",
        )


class HomePageTests(CatalogTestBase):
    def test_home_shows_products_from_database(self):
        response = self.client.get(reverse("home"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "home.html")
        self.assertContains(response, "高等数学教材")
        self.assertContains(response, "线性代数教材")

    def test_home_hides_off_shelf_and_sold_products(self):
        response = self.client.get(reverse("home"))
        self.assertNotContains(response, "护眼台灯")
        self.assertNotContains(response, "机械键盘")

    def test_home_shows_on_sale_count(self):
        response = self.client.get(reverse("home"))
        self.assertContains(response, "当前有 2 件商品在售")

    def test_home_links_textbook_zone(self):
        response = self.client.get(reverse("home"))
        self.assertContains(response, reverse("catalog:textbook_list"))


class ProductListTests(CatalogTestBase):
    def test_list_shows_active_products_only(self):
        response = self.client.get(LIST_URL)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "高等数学教材")
        self.assertContains(response, "蓝牙耳机")  # 已预订仍可浏览
        self.assertNotContains(response, "护眼台灯")  # 已下架
        self.assertNotContains(response, "机械键盘")  # 已售出

    def test_search_matches_title(self):
        response = self.client.get(LIST_URL, {"q": "数学"})
        self.assertContains(response, "高等数学教材")
        self.assertNotContains(response, "蓝牙耳机")

    def test_search_matches_description(self):
        response = self.client.get(LIST_URL, {"q": "未拆封"})
        self.assertContains(response, "线性代数教材")
        self.assertNotContains(response, "高等数学教材")

    def test_filter_by_category(self):
        response = self.client.get(LIST_URL, {"category": "DIGITAL"})
        self.assertContains(response, "蓝牙耳机")
        self.assertNotContains(response, "高等数学教材")

    def test_filter_by_campus(self):
        response = self.client.get(LIST_URL, {"campus": "西校区"})
        self.assertContains(response, "线性代数教材")
        self.assertNotContains(response, "高等数学教材")

    def test_invalid_category_falls_back_to_all_products(self):
        response = self.client.get(LIST_URL, {"category": "NOT_A_CATEGORY"})
        self.assertContains(response, "高等数学教材")
        self.assertContains(response, "蓝牙耳机")

    def test_sort_by_price_ascending(self):
        response = self.client.get(LIST_URL, {"sort": "price_asc"})
        prices = [product.price for product in response.context["products"]]
        self.assertEqual(prices, sorted(prices))

    def test_sort_by_price_descending(self):
        response = self.client.get(LIST_URL, {"sort": "price_desc"})
        prices = [product.price for product in response.context["products"]]
        self.assertEqual(prices, sorted(prices, reverse=True))

    def test_empty_result_shows_empty_state(self):
        response = self.client.get(LIST_URL, {"q": "根本不存在的商品"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "没有找到符合条件的商品")

    def test_pagination_splits_long_list(self):
        for index in range(10):
            Product.objects.create(
                seller=self.seller,
                title=f"分页测试商品{index}",
                description="用于验证分页",
                price="1.00",
                category="OTHER",
                campus="东校区",
                status="ON_SALE",
            )

        first_page = self.client.get(LIST_URL)
        self.assertEqual(len(first_page.context["products"]), 12)
        self.assertTrue(first_page.context["page_obj"].has_next())

        second_page = self.client.get(LIST_URL, {"page": 2})
        self.assertEqual(len(second_page.context["products"]), 1)


class TextbookZoneTests(CatalogTestBase):
    def test_textbook_zone_only_contains_book_category(self):
        response = self.client.get(TEXTBOOK_URL)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "教材专区")
        self.assertContains(response, "高等数学教材")
        self.assertContains(response, "线性代数教材")
        self.assertNotContains(response, "蓝牙耳机")

    def test_textbook_zone_ignores_other_category_param(self):
        response = self.client.get(TEXTBOOK_URL, {"category": "DIGITAL"})
        self.assertContains(response, "高等数学教材")
        self.assertNotContains(response, "蓝牙耳机")


class ProductDetailTests(CatalogTestBase):
    def test_detail_shows_product_information(self):
        response = self.client.get(detail_url(self.math_book))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "高等数学教材")
        self.assertContains(response, "¥20.00")
        self.assertContains(response, "东校区")
        self.assertContains(response, "seller4")
        self.assertContains(response, reverse("accounts:public", args=[self.math_book.seller_id]))
        self.assertContains(response, "笔记很少")

    def test_off_shelf_detail_hidden_from_visitors(self):
        response = self.client.get(detail_url(self.lamp))
        self.assertEqual(response.status_code, 404)

    def test_off_shelf_detail_hidden_from_other_buyer(self):
        self.client.force_login(self.buyer)
        response = self.client.get(detail_url(self.lamp))
        self.assertEqual(response.status_code, 404)

    def test_off_shelf_detail_visible_to_owner(self):
        self.client.force_login(self.seller)
        response = self.client.get(detail_url(self.lamp))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "已下架")
        self.assertContains(response, "管理我的商品")

    def test_anonymous_sees_login_link_instead_of_order_button(self):
        response = self.client.get(detail_url(self.math_book))
        self.assertContains(response, "/accounts/login/?next=")
        self.assertNotContains(response, "/orders/create/")

    def test_buyer_sees_order_entry(self):
        self.client.force_login(self.buyer)
        response = self.client.get(detail_url(self.math_book))
        self.assertContains(response, "预约面交")
        self.assertContains(response, f"/orders/create/{self.math_book.pk}/")

    def test_owner_does_not_see_order_entry(self):
        self.client.force_login(self.seller)
        response = self.client.get(detail_url(self.math_book))
        self.assertNotContains(response, "/orders/create/")
        self.assertContains(response, "管理我的商品")

    def test_reserved_product_has_no_order_entry(self):
        self.client.force_login(self.buyer)
        response = self.client.get(detail_url(self.headphone))
        self.assertContains(response, "已被预订")
        self.assertNotContains(response, "/orders/create/")

    def test_sold_product_has_no_order_entry(self):
        self.client.force_login(self.buyer)
        response = self.client.get(detail_url(self.keyboard))
        self.assertContains(response, "已售出")
        self.assertNotContains(response, "/orders/create/")

    def test_missing_product_returns_404(self):
        response = self.client.get(
            reverse("catalog:product_detail", args=[999999])
        )
        self.assertEqual(response.status_code, 404)
