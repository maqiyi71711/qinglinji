from datetime import timedelta
from io import BytesIO
from tempfile import TemporaryDirectory
from uuid import uuid4

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from accounts.models import Profile
from chat.services import start_conversation
from market.models import Product
from orders.models import Review, TradeNotice
from orders.services import reserve, transition


class CommunityTests(TestCase):
    def setUp(self):
        self.seller = User.objects.create_user("seller")
        self.buyer = User.objects.create_user("buyer")
        self.stranger = User.objects.create_user("stranger")
        self.product = Product.objects.create(seller=self.seller, title="课程笔记", price=15, campus="东校区")
        self.client.force_login(self.buyer)

    def reservation(self):
        return reserve(self.product.pk, self.buyer, {
            "meetup_location": "图书馆", "meetup_time": timezone.now() + timedelta(days=1),
        })

    def test_consultation_and_order_notices_are_scoped_and_idempotent(self):
        start_conversation(self.product.pk, self.buyer)
        start_conversation(self.product.pk, self.buyer)
        order = self.reservation()
        self.client.force_login(self.seller)
        self.assertContains(self.client.get(reverse("chat:inbox")), "收到新的面交预约")
        self.assertEqual(self.client.get(reverse("chat:badge")).json()["trade_unread"], 2)
        alert = TradeNotice.objects.get(event="RESERVE")
        url = reverse("chat:open_notice", args=[alert.pk])
        self.assertEqual(self.client.get(url).status_code, 405)
        self.assertRedirects(self.client.post(url), reverse("orders:detail", args=[order.pk]))
        self.assertEqual(self.client.get(reverse("chat:badge")).json()["trade_unread"], 1)
        self.client.force_login(self.stranger)
        self.assertEqual(self.client.post(url).status_code, 404)

    def test_confirmation_completion_and_rejection_notify_participants(self):
        order = self.reservation()
        transition(order, self.seller, "confirm")
        transition(order, self.buyer, "complete")
        self.assertEqual(TradeNotice.objects.filter(order=order, recipient=self.buyer, event="CONFIRM").count(), 1)
        self.assertEqual(TradeNotice.objects.filter(order=order, event="COMPLETE").count(), 2)
        self.assertEqual(TradeNotice.objects.filter(order=order, event="REVIEW").count(), 2)
        Product.objects.filter(pk=self.product.pk).update(status="ON_SALE")
        second = self.reservation()
        transition(second, self.seller, "reject")
        self.assertTrue(TradeNotice.objects.filter(order=second, recipient=self.buyer, event="REJECT").exists())

    def test_reviews_optional_unique_bidirectional_and_moderated(self):
        order = self.reservation()
        url = reverse("orders:review", args=[order.pk])
        self.assertEqual(self.client.post(url, {"stars": 5}).status_code, 404)
        transition(order, self.seller, "confirm")
        transition(order, self.buyer, "complete")
        self.assertEqual(self.client.post(url, {"body": " "}).status_code, 302)
        self.assertFalse(Review.objects.exists())
        self.assertEqual(self.client.post(url, {"stars": 5, "recipient": self.stranger.pk}).status_code, 302)
        self.client.post(url, {"stars": 1})
        self.assertEqual(Review.objects.get(author=self.buyer).stars, 5)
        self.client.force_login(self.seller)
        self.client.post(url, {"body": "沟通顺利"})
        self.assertEqual(Review.objects.count(), 2)
        self.client.force_login(self.stranger)
        self.assertEqual(self.client.post(url, {"stars": 2}).status_code, 404)
        seller = self.client.get(reverse("accounts:public", args=[self.seller.pk]))
        self.assertEqual(seller.context["member"].rating, 5)
        self.assertEqual(seller.context["member"].trade_count, 1)
        buyer = self.client.get(reverse("accounts:public", args=[self.buyer.pk]))
        self.assertContains(buyer, "沟通顺利")
        self.assertContains(buyer, "暂无评分")
        Review.objects.filter(author=self.seller).update(hidden=True)
        self.assertNotContains(self.client.get(reverse("accounts:public", args=[self.buyer.pk])), "沟通顺利")

    def test_profile_privacy_search_and_avatar(self):
        media = self.enterContext(TemporaryDirectory())
        self.enterContext(override_settings(MEDIA_ROOT=media))
        with BytesIO() as buffer:
            Image.new("RGB", (24, 32)).save(buffer, "PNG")
            avatar = SimpleUploadedFile("avatar.png", buffer.getvalue(), content_type="image/png")
        response = self.client.post(reverse("accounts:profile_edit"), {
            "first_name": "非公开姓名", "email": "private@example.invalid", "nickname": "校园小树",
            "major": "计算机", "college": "隐藏学院", "public_fields": ["major"], "avatar": avatar,
        })
        self.assertRedirects(response, reverse("accounts:profile"))
        with Profile.objects.get(user=self.buyer).avatar.open("rb") as file, Image.open(file) as image:
            self.assertEqual((image.format, image.size), ("WEBP", (384, 384)))
        self.client.logout()
        page = self.client.get(reverse("accounts:public", args=[self.buyer.pk]))
        self.assertContains(page, "计算机")
        for value in ("非公开姓名", "隐藏学院", "private@example.invalid"):
            self.assertNotContains(page, value)
        search = reverse("accounts:search")
        self.assertContains(self.client.get(search, {"q": "校园小树"}), "校园小树")
        self.assertEqual(self.client.get(search, {"q": "非公开姓名"}).context["page_obj"].paginator.count, 0)

    def test_hidden_sold_listing_is_private_but_order_and_review_remain(self):
        order = self.reservation()
        transition(order, self.seller, "confirm")
        transition(order, self.buyer, "complete")
        self.product.refresh_from_db()
        self.client.post(reverse("orders:review", args=[order.pk]), {"stars": 5})
        route = reverse("catalog:sold_visibility", args=[self.product.pk])
        self.assertEqual(self.client.post(route, {"visible": "0"}).status_code, 404)
        self.assertContains(self.client.get(reverse("orders:list"), {"tab": "buying"}), self.product.title)
        self.client.force_login(self.seller)
        self.assertEqual(self.client.post(route, {"visible": "0"}).status_code, 302)
        self.assertContains(self.client.get(reverse("orders:list"), {"tab": "sold"}), self.product.title)
        self.client.force_login(self.stranger)
        self.assertNotContains(self.client.get(reverse("accounts:public", args=[self.seller.pk])), self.product.title)
        detail = reverse("catalog:product_detail", args=[self.product.pk])
        self.assertEqual(self.client.get(detail).status_code, 404)
        self.client.force_login(self.buyer)
        self.assertEqual(self.client.get(detail).status_code, 200)
        self.assertEqual(self.client.get(reverse("orders:detail", args=[order.pk])).status_code, 200)
        self.assertEqual(Review.objects.count(), 1)
        order.refresh_from_db()
        self.assertEqual(str(order.total_price), "15.00")

    def test_two_clients_complete_community_flow(self):
        from orders.quotes import price_quote

        seller, buyer = Client(), Client()
        media = self.enterContext(TemporaryDirectory())
        self.enterContext(override_settings(MEDIA_ROOT=media))
        for client, name in ((seller, "flow_seller"), (buyer, "flow_buyer")):
            password = "Community-test-82!"
            self.assertRedirects(client.post(reverse("accounts:register"), {
                "username": name, "password1": password, "password2": password,
            }), reverse("accounts:profile"))
            client.post(reverse("accounts:logout"))
            self.assertRedirects(client.post(reverse("accounts:login"), {
                "username": name, "password": password,
            }), reverse("home"))

        with BytesIO() as buffer:
            Image.new("RGB", (30, 30)).save(buffer, "PNG")
            avatar = SimpleUploadedFile("flow.png", buffer.getvalue(), content_type="image/png")
        self.assertRedirects(seller.post(reverse("accounts:profile_edit"), {
            "nickname": "校内卖家", "avatar": avatar,
        }), reverse("accounts:profile"))
        self.assertEqual(seller.post(reverse("catalog:product_create"), {
            "title": "端到端课程教材", "description": "复习用教材", "price": "12.50",
            "category": "BOOK", "campus": "东校区",
        }).status_code, 302)
        item = Product.objects.get(title="端到端课程教材")
        self.assertContains(buyer.get(reverse("accounts:search"), {"q": "校内卖家"}), "校内卖家")
        self.assertContains(buyer.get(reverse("catalog:product_detail", args=[item.pk])), "校内卖家")
        self.assertEqual(buyer.post(reverse("chat:start", args=[item.pk])).status_code, 302)
        conversation = item.conversations.get()
        self.assertEqual(buyer.post(reverse("chat:send", args=[conversation.pk]), {
            "client_id": uuid4(), "content": "可以在图书馆面交吗？",
        }).status_code, 200)
        self.assertEqual(seller.get(reverse("chat:badge")).json()["unread"], 1)
        self.assertEqual(buyer.post(reverse("orders:create", args=[item.pk]), {
            "meetup_location": "图书馆", "price_quote": price_quote(item),
            "meetup_time": timezone.localtime(timezone.now() + timedelta(days=1)).strftime("%Y-%m-%dT%H:%M"),
        }).status_code, 302)
        order = item.orders.get()
        self.assertContains(seller.get(reverse("chat:inbox")), "收到新的面交预约")
        self.assertEqual(seller.post(reverse("orders:confirm", args=[order.pk])).status_code, 302)
        self.assertEqual(buyer.post(reverse("orders:complete", args=[order.pk])).status_code, 302)
        review_url = reverse("orders:review", args=[order.pk])
        self.assertEqual(buyer.post(review_url, {"stars": 5}).status_code, 302)
        self.assertEqual(seller.post(review_url, {"body": "守时"}).status_code, 302)
        public = reverse("accounts:public", args=[item.seller_id])
        self.assertContains(buyer.get(public), "条评分")
        self.assertEqual(seller.post(reverse("catalog:sold_visibility", args=[item.pk]), {
            "visible": "0",
        }).status_code, 302)
        self.assertNotContains(Client().get(public), item.title)
