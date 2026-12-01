from decimal import Decimal
from io import BytesIO
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.http import HttpResponse
from django.test import Client, TestCase, override_settings
from django.urls import path, reverse
from PIL import Image

from qa_tests.urls_without_orders import urlpatterns as project_patterns

from .forms import MAX_IMAGE_BYTES, ProductForm
from .models import Product

User = get_user_model()


def order_stub(request, product_id=None):
    return HttpResponse()


urlpatterns = [
    path("orders/", order_stub),
    path("orders/create/<int:product_id>/", order_stub),
    *project_patterns,
]


@override_settings(ROOT_URLCONF="qa_tests.urls_without_orders")
class ProductManagementTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.seller = User.objects.create_user(username="seller_a")
        cls.buyer = User.objects.create_user(username="buyer_a")
        cls.product = Product.objects.create(
            seller=cls.seller, title="二手教材", price="20.00", category="BOOK",
            campus="东校区", description="保存良好",
        )

    def setUp(self):
        temporary_media = TemporaryDirectory()
        self.addCleanup(temporary_media.cleanup)
        self.enterContext(override_settings(MEDIA_ROOT=temporary_media.name))
        self.client.force_login(self.seller)
        self.create_url = reverse("catalog:product_create")
        self.mine_url = reverse("catalog:product_mine")

    def url(self, action):
        return reverse(f"catalog:product_{action}", args=[self.product.pk])

    def data(self, **changes):
        return {
            "title": "闲置钢笔", "description": "墨囊齐全", "price": "12.50",
            "category": "DAILY", "campus": "西校区", **changes,
        }

    def image(self, name="photo.png"):
        with BytesIO() as buffer:
            Image.new("RGB", (24, 16), "green").save(buffer, format="PNG")
            return SimpleUploadedFile(name, buffer.getvalue(), content_type="image/png")

    def test_publish_ignores_client_seller_and_state_and_is_searchable(self):
        response = self.client.post(self.create_url, self.data(seller=self.buyer.pk, status="SOLD"))
        product = Product.objects.get(title="闲置钢笔")
        self.assertRedirects(response, reverse("catalog:product_detail", args=[product.pk]))
        self.assertEqual(product.seller, self.seller)
        self.assertEqual(product.status, "ON_SALE")
        self.assertEqual(product.price, Decimal("12.50"))
        self.client.logout()
        self.assertContains(self.client.get(reverse("home")), product.title)
        listing = self.client.get(reverse("catalog:product_list"), {
            "q": "墨囊", "category": "DAILY", "campus": "西校区",
        })
        self.assertEqual(list(listing.context["products"]), [product])

    def test_image_is_saved_and_can_be_cleared(self):
        self.client.post(self.create_url, self.data(image=self.image()))
        product = Product.objects.get(title="闲置钢笔")
        self.assertTrue(product.image.storage.exists(product.image.name))
        self.assertContains(self.client.get(reverse("catalog:product_detail", args=[product.pk])), product.image.url)
        edit = reverse("catalog:product_edit", args=[product.pk])
        self.assertRedirects(self.client.post(edit, self.data(**{"image-clear": "on"})), self.mine_url)
        product.refresh_from_db()
        self.assertFalse(product.image)

    def test_edit_retains_existing_image_then_accepts_replacement(self):
        self.client.post(self.create_url, self.data(image=self.image()))
        product = Product.objects.get(title="闲置钢笔")
        original = product.image.name
        edit = reverse("catalog:product_edit", args=[product.pk])
        self.assertContains(self.client.get(edit), product.image.url)
        self.assertRedirects(self.client.post(edit, self.data()), self.mine_url)
        product.refresh_from_db()
        self.assertEqual(product.image.name, original)
        self.assertRedirects(
            self.client.post(edit, self.data(image=self.image("replacement.png"))), self.mine_url,
        )
        product.refresh_from_db()
        self.assertNotEqual(product.image.name, original)
        self.assertTrue(product.image.storage.exists(product.image.name))

    def test_image_rejects_corrupt_mismatched_and_oversized_files(self):
        for image in (
            SimpleUploadedFile("broken.png", b"not an image"),
            self.image("wrong.jpg"),
            SimpleUploadedFile("large.png", b"0" * (MAX_IMAGE_BYTES + 1)),
        ):
            with self.subTest(name=image.name):
                response = self.client.post(self.create_url, self.data(image=image))
                self.assertIn("image", response.context["form"].errors)
        self.assertEqual(Product.objects.count(), 1)

    def test_invalid_prices_are_rejected(self):
        for price in ("-1", "not-a-number", "NaN", "0.001", "100000000.00"):
            with self.subTest(price=price):
                response = self.client.post(self.create_url, self.data(price=price))
                self.assertIn("price", response.context["form"].errors)
        self.assertEqual(Product.objects.count(), 1)

    def test_owner_can_edit_and_change_visibility(self):
        self.assertRedirects(self.client.post(self.url("edit"), self.data()), self.mine_url)
        self.product.refresh_from_db()
        self.assertEqual(self.product.title, "闲置钢笔")
        self.assertRedirects(self.client.post(self.url("off_shelf")), self.mine_url)
        self.product.refresh_from_db()
        self.assertEqual(self.product.status, "OFF_SHELF")
        self.assertNotContains(self.client.get(reverse("catalog:product_list")), self.product.title)
        self.assertContains(self.client.get(self.mine_url), self.product.title)
        self.assertRedirects(self.client.post(self.url("relist")), self.mine_url)
        self.product.refresh_from_db()
        self.assertEqual(self.product.status, "ON_SALE")

    def test_non_owner_cannot_edit_or_change_status(self):
        self.client.force_login(self.buyer)
        self.assertEqual(self.client.get(self.url("edit")).status_code, 404)
        for action in ("edit", "off_shelf", "relist"):
            with self.subTest(action=action):
                self.assertEqual(self.client.post(self.url(action), self.data()).status_code, 404)
        self.assertNotContains(self.client.get(self.mine_url), self.product.title)

    def test_reserved_and_sold_products_cannot_be_changed(self):
        for status in ("RESERVED", "SOLD"):
            Product.objects.filter(pk=self.product.pk).update(status=status)
            for action in ("edit", "off_shelf", "relist"):
                with self.subTest(status=status, action=action):
                    self.assertEqual(self.client.post(self.url(action), self.data()).status_code, 409)
        self.product.refresh_from_db()
        self.assertEqual((self.product.status, self.product.price), ("SOLD", Decimal("20.00")))

    def test_edit_does_not_overwrite_reservation_after_validation(self):
        save = ProductForm.save

        def reserve_then_save(form, **kwargs):
            Product.objects.filter(pk=self.product.pk).update(status="RESERVED")
            return save(form, **kwargs)

        with patch.object(ProductForm, "save", reserve_then_save):
            self.assertEqual(self.client.post(self.url("edit"), self.data()).status_code, 409)
        self.product.refresh_from_db()
        self.assertEqual((self.product.status, self.product.price), ("RESERVED", Decimal("20.00")))

    def test_status_mutations_are_post_only_and_csrf_protected(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.seller)
        for action in ("off_shelf", "relist"):
            self.assertEqual(client.get(self.url(action)).status_code, 405)
            self.assertEqual(client.post(self.url(action)).status_code, 403)
        self.assertEqual(client.post(self.create_url, self.data()).status_code, 403)
        self.assertEqual(client.post(self.url("edit"), self.data()).status_code, 403)

    def test_anonymous_is_redirected_to_login_and_returns_to_publish(self):
        self.client.logout()
        login_url = reverse("accounts:login")
        self.assertRedirects(self.client.get(self.create_url), f"{login_url}?next={self.create_url}")

    @override_settings(ROOT_URLCONF="qa_tests.urls_without_orders")
    def test_buyer_sees_placeholder_when_orders_are_absent(self):
        self.client.force_login(self.buyer)
        response = self.client.get(reverse("catalog:product_detail", args=[self.product.pk]))
        self.assertContains(response, "预约面交暂未开放")
        self.assertNotContains(response, 'href="/orders/create/')

    @override_settings(ROOT_URLCONF=__name__)
    def test_agreed_order_routes_appear_for_buyer(self):
        self.client.force_login(self.buyer)
        response = self.client.get(reverse("catalog:product_detail", args=[self.product.pk]))
        self.assertContains(response, f'href="/orders/create/{self.product.pk}/"')
        self.assertContains(response, 'href="/orders/"')
