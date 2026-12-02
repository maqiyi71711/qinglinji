from unittest.mock import patch

from django.contrib.auth.models import User
from django.db import OperationalError, transaction
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import Profile
from chat.models import Conversation, Message
from market.models import Product
from orders.models import Order, Review


class ReviewVisibilityTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.seller = User.objects.create_user("seller")
        cls.buyer = User.objects.create_user("buyer")
        cls.stranger = User.objects.create_user("stranger")
        cls.product = Product.objects.create(seller=cls.seller, title="历史台灯", price=15, status="SOLD")
        cls.conversation = Conversation.objects.create(product=cls.product, buyer=cls.buyer, seller=cls.seller)
        cls.order = cls.make_order(cls.product, cls.buyer)

    @staticmethod
    def make_order(product, buyer, status="COMPLETED"):
        return Order.objects.create(product=product, buyer=buyer, status=status, total_price=product.price,
                                    meetup_location="图书馆", meetup_time=timezone.now())

    def setUp(self):
        self.buyer_client, self.seller_client = Client(), Client()
        self.buyer_client.force_login(self.buyer)
        self.seller_client.force_login(self.seller)
        self.detail = reverse("chat:detail", args=[self.conversation.pk])
        self.updates = reverse("chat:updates", args=[self.conversation.pk])
        self.review_url = reverse("orders:review", args=[self.order.pk])
        self.profile = reverse("accounts:profile")

    @staticmethod
    def pair(order, buyer_body="买家留言", seller_body="卖家留言", buyer_stars=5, seller_stars=3):
        seller = order.product.seller
        Review.objects.bulk_create([
            Review(order=order, author=order.buyer, recipient=seller, stars=buyer_stars, body=buyer_body),
            Review(order=order, author=seller, recipient=order.buyer, stars=seller_stars, body=seller_body),
        ])

    def assert_unpublished(self, score, body):
        for client, member in ((self.buyer_client, self.buyer), (self.seller_client, self.seller)):
            detail = client.get(self.detail)
            self.assertNotContains(detail, "交易双方已完成互评")
            self.assertEqual(client.get(self.updates).json()["reviews"]["html"], "")
            profile = client.get(self.profile)
            self.assertNotContains(profile, body)
            self.assertEqual(profile.context["page_obj"].paginator.count, 0)
            self.assertIsNone(profile.context["rating"])
            public = client.get(reverse("accounts:public", args=[member.pk]))
            self.assertNotContains(public, body)
            self.assertIsNone(public.context["member"].rating)
            self.assertEqual(public.context["member"].score_count, 0)
            search = client.get(reverse("accounts:search"), {"q": member.username})
            self.assertEqual(search.context["page_obj"][0].score_count, 0)
            for page in (reverse("chat:inbox"), reverse("orders:detail", args=[self.order.pk])):
                self.assertNotContains(client.get(page), body)
            self.assertNotContains(detail, f"★ {score} / 5")

    def test_unreviewed_and_buyer_only_are_private(self):
        self.assert_unpublished(5, "买家保密正文")
        self.assertEqual(self.buyer_client.post(self.review_url, {"stars": 5, "body": "买家保密正文"}).status_code, 302)
        self.assertTrue(Review.objects.filter(order=self.order, stars=5).exists())
        self.assertContains(self.seller_client.get(self.review_url), "提交评价")
        self.assert_unpublished(5, "买家保密正文")

    def test_seller_only_is_private(self):
        self.assertEqual(self.seller_client.post(self.review_url, {"stars": 4, "body": "卖家保密正文"}).status_code, 302)
        self.assertContains(self.buyer_client.get(self.review_url), "提交评价")
        self.assert_unpublished(4, "卖家保密正文")

    def test_two_submissions_publish_corresponding_scores_and_escape_html(self):
        initial = self.buyer_client.get(self.updates).json()["reviews"]
        self.buyer_client.post(self.review_url, {"stars": 2, "body": '<b title="文字">买家留言</b>'})
        self.assertNotIn("reviews", self.buyer_client.get(self.updates, {"reviews": initial["version"]}).json())
        self.seller_client.post(self.review_url, {"stars": 5, "body": "卖家留言"})
        update = self.buyer_client.get(self.updates, {"reviews": initial["version"]}).json()["reviews"]
        marker = f'data-review-order="{self.order.pk}"'
        self.assertEqual(update["html"].count(marker), 1)
        self.assertRegex(update["html"], r"(?s)买家对卖家的评价.*?★ 2 / 5.*?&lt;b title=&quot;文字&quot;&gt;买家留言&lt;/b&gt;")
        self.assertRegex(update["html"], r"(?s)卖家对买家的评价.*?★ 5 / 5.*?卖家留言.*?<time datetime=")
        self.assertNotIn("<b title=", update["html"])
        for client in (self.buyer_client, self.seller_client):
            client.post(self.review_url, {"stars": 1})
            self.assertContains(client.get(self.detail), marker, count=1)
            self.assertContains(client.get(self.detail), "卖家留言", count=1)
            self.assertNotIn("reviews", client.get(self.updates, {"reviews": update["version"]}).json())
        self.assertEqual(Review.objects.count(), 2)
        self.assertEqual(Message.objects.count(), 0)

    def test_message_pagination_includes_one_review_per_order_and_preserves_cursor(self):
        self.pair(self.order)
        Message.objects.bulk_create([
            Message(conversation=self.conversation, sender=self.buyer, content=f"聊天 {i}") for i in range(51)
        ])
        current = self.seller_client.get(self.detail)
        oldest_on_current = current.context["history"][0].pk
        history = self.seller_client.get(self.detail, {"before": oldest_on_current})
        for response in (current, history):
            self.assertContains(response, "交易双方已完成互评", count=1)
        self.assertEqual(len(history.context["history"]), 1)
        first_batch = self.seller_client.get(self.updates).json()
        self.assertTrue(first_batch["more"])
        self.assertEqual(len(first_batch["messages"]), 50)
        second_batch = self.seller_client.get(self.updates, {
            "after": first_batch["messages"][-1]["id"], "reviews": first_batch["reviews"]["version"],
        }).json()
        self.assertEqual(len(second_batch["messages"]), 1)
        self.assertFalse(second_batch["more"])
        self.assertNotIn("reviews", second_batch)

    def test_conversation_uses_product_and_participants_but_review_pairs_use_order(self):
        self.pair(self.order)
        second = self.make_order(self.product, self.buyer)
        self.pair(second, buyer_body="第二笔历史订单")
        cancelled = self.make_order(self.product, self.buyer, "CANCELLED")
        self.pair(cancelled, buyer_body="取消订单保密")
        alone = self.make_order(self.product, self.buyer)
        Review.objects.create(order=alone, author=self.buyer, recipient=self.seller, body="第三笔单方")
        invalid = self.make_order(self.product, self.buyer)
        Review.objects.create(order=invalid, author=self.buyer, recipient=self.stranger, body="无效参与者")
        Review.objects.create(order=invalid, author=self.stranger, recipient=self.buyer, body="非订单参与者")
        self.pair(self.make_order(self.product, self.stranger), buyer_body="其他买家评价")
        other_product = Product.objects.create(seller=self.seller, title="另一件商品", price=10)
        other_order = self.make_order(other_product, self.buyer)
        self.pair(other_order, buyer_body="其他商品评价")
        response = self.seller_client.get(self.detail)
        for order in (self.order, second):
            self.assertContains(response, f'data-review-order="{order.pk}"', count=1)
        for body in ("取消订单保密", "第三笔单方", "无效参与者", "非订单参与者", "其他买家评价", "其他商品评价"):
            self.assertNotContains(response, body)
        self.assertFalse(other_product.conversations.exists())
        profile = self.seller_client.get(self.profile)
        self.assertContains(profile, "其他商品评价")
        self.assertNotContains(profile, "取消订单保密")

    def test_third_party_chat_access_and_review_of_unfinished_order_are_denied(self):
        self.pair(self.order)
        stranger = Client()
        stranger.force_login(self.stranger)
        for url in (self.detail, self.updates):
            self.assertEqual(stranger.get(url).status_code, 404)
        self.assertEqual(stranger.post(self.review_url, {"stars": 5}).status_code, 404)
        for status in ("PENDING", "CONFIRMED", "CANCELLED"):
            pending = self.make_order(self.product, self.buyer, status)
            self.assertEqual(self.buyer_client.post(reverse("orders:review", args=[pending.pk]),
                                                   {"stars": 5}).status_code, 404)
            pending.status = "CANCELLED"
            pending.save(update_fields=["status"])

    def test_invalid_submission_busy_database_and_rollback_leave_reviews_private(self):
        self.buyer_client.post(self.review_url, {"stars": 5})
        self.assertEqual(self.seller_client.post(self.review_url, {"stars": 6}).status_code, 200)
        with patch.object(Review.objects, "get_or_create", side_effect=OperationalError("database is locked")):
            response = self.seller_client.post(self.review_url, {"body": "先保留这段输入"})
        self.assertContains(response, "先保留这段输入", status_code=409)
        with transaction.atomic():
            self.seller_client.post(self.review_url, {"stars": 3})
            transaction.set_rollback(True)
        self.assertEqual(Review.objects.count(), 1)
        self.assertEqual(self.seller_client.get(self.updates).json()["reviews"]["html"], "")
        self.assertFalse(Message.objects.exists())

    def test_moderation_removes_only_the_hidden_review_from_all_surfaces(self):
        self.pair(self.order)
        before = self.buyer_client.get(self.updates).json()["reviews"]
        Review.objects.filter(author=self.seller).update(hidden=True)
        html = self.buyer_client.get(self.updates, {"reviews": before["version"]}).json()["reviews"]["html"]
        self.assertNotIn("卖家留言", html)
        self.assertIn("此评价已屏蔽", html)
        self.assertIn("买家留言", html)
        self.assertIsNone(self.buyer_client.get(self.profile).context["rating"])
        self.assertEqual(self.seller_client.get(self.profile).context["rating"], 5)

    def test_profile_counts_rated_and_text_only_reviews_across_both_roles(self):
        self.pair(self.order, buyer_body="收到的卖家评价测试文案", seller_body="自己写的评价")
        second = Product.objects.create(seller=self.buyer, title="隐藏售出的教材", price=10, status="SOLD",
                                        show_sold_publicly=False, image="products/private-test.jpg")
        self.pair(self.make_order(second, self.seller), seller_body="收到的买家评价测试文案", seller_stars=3)
        self.pair(self.make_order(second, self.seller), seller_body="只有文字的评价", seller_stars=None)
        Profile.objects.create(user=self.buyer, nickname="审核用同学", college="未公开学院", public_fields=[])
        response = self.seller_client.get(self.profile)
        self.assertEqual(response.context["page_obj"].paginator.count, 3)
        self.assertEqual(response.context["rating"], 4)
        for value in ("我收到的评价", "★ 4.0 / 5", "我的身份：买家", "我的身份：卖家", "历史台灯",
                      "隐藏售出的教材", "只有文字的评价", "审核用同学"):
            self.assertContains(response, value)
        for value in ("未公开学院", "private-test.jpg", "我的交易", "自己写的评价"):
            self.assertNotContains(response, value)
        self.assertEqual(self.seller_client.get(reverse("orders:list")).status_code, 200)

    def test_profile_empty_then_paginated_with_stable_totals(self):
        self.assertContains(self.seller_client.get(self.profile), "暂无收到的评价")
        for index in range(13):
            self.pair(self.make_order(self.product, self.buyer), buyer_body=f"第{index:02d}条评价")
        first = self.seller_client.get(self.profile)
        last = self.seller_client.get(self.profile, {"page": 2})
        self.assertEqual(len(first.context["page_obj"]), 12)
        self.assertEqual(len(last.context["page_obj"]), 1)
        for page in (first, last):
            self.assertContains(page, "13 条评价")
            self.assertEqual(page.context["rating"], 5)
        self.assertContains(last, "第00条评价")
        self.assertNotContains(first, "第00条评价")
