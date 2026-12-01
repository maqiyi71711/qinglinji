from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
import uuid
from django.contrib.auth import get_user_model
from django.conf import settings
from django.db import IntegrityError, OperationalError, connections, transaction
from django.test import Client, TestCase, TransactionTestCase, override_settings
from django.utils import timezone
from market.models import Product
from .models import Conversation, Message
from .services import start_conversation, unread_for, send_message


class ChatTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.seller = User.objects.create_user(username="chat_seller")
        cls.buyer = User.objects.create_user(username="chat_buyer")
        cls.third = User.objects.create_user(username="chat_third")
        cls.product = Product.objects.create(seller=cls.seller, title="蓝牙耳机", price=59, campus="校园", description="九成新")

    def setUp(self):
        self.client.force_login(self.buyer)

    def start(self, user=None):
        return start_conversation(self.product.pk, user or self.buyer)

    def send(self, conversation, content="你好", client_id=None, **extra):
        return self.client.post(f"/chat/{conversation.pk}/send/", {
            "content": content, "client_id": client_id or uuid.uuid4(), **extra})

    def message(self, conversation, sender=None, **extra):
        return Message.objects.create(conversation=conversation, sender=sender or self.seller,
                                      content="商品还在吗", **extra)

    def test_start_is_post_only_and_idempotent_and_seller_from_product(self):
        path = f"/chat/start/{self.product.pk}/"
        self.assertEqual(self.client.get(path).status_code, 405)
        for _ in range(2):
            self.assertEqual(self.client.post(path, {"seller_id": self.third.pk}).status_code, 302)
        self.assertEqual(Conversation.objects.count(), 1)
        self.assertEqual(Conversation.objects.get().seller_id, self.seller.pk)

    def test_self_and_non_sale_new_chats_refused(self):
        self.client.force_login(self.seller)
        self.assertEqual(self.client.post(f"/chat/start/{self.product.pk}/").status_code, 409)
        self.client.force_login(self.buyer)
        for state in ("RESERVED", "SOLD", "OFF_SHELF"):
            Product.objects.filter(pk=self.product.pk).update(status=state)
            self.assertEqual(self.client.post(f"/chat/start/{self.product.pk}/").status_code, 409)
        self.assertFalse(Conversation.objects.exists())

    def test_different_buyers_get_isolated_conversations(self):
        first, other = self.start(), self.start(self.third)
        self.assertNotEqual(first.pk, other.pk)
        self.assertEqual(self.client.get(f"/chat/{other.pk}/").status_code, 404)
        self.message(other)
        self.assertNotContains(self.client.get("/chat/"), f'href="/chat/{other.pk}/"')

    def test_both_sides_send_and_sender_cannot_be_spoofed(self):
        conversation = self.start()
        response = self.send(conversation, sender_id=self.third.pk)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Message.objects.get().sender_id, self.buyer.pk)
        self.client.force_login(self.seller)
        self.assertEqual(self.send(conversation).status_code, 200)
        self.assertEqual(self.client.get(f"/chat/{conversation.pk}/updates/").json()["messages"][0]["mine"], False)

    def test_anonymous_and_third_party_cannot_read_write_or_mark(self):
        conversation = self.start(); message = self.message(conversation)
        self.client.force_login(self.third)
        for suffix in ("", "updates/"):
            self.assertEqual(self.client.get(f"/chat/{conversation.pk}/{suffix}").status_code, 404)
        for suffix in ("send/", "read/"):
            self.assertEqual(self.client.post(f"/chat/{conversation.pk}/{suffix}", {"through": message.pk}).status_code, 404)
        self.client.logout()
        for suffix in ("", "updates/", "send/", "read/"):
            response = self.client.get(f"/chat/{conversation.pk}/{suffix}")
            self.assertEqual(response.status_code, 302)
            self.assertNotIn(b"content", response.content)
        self.assertEqual(self.client.get('/chat/badge/').status_code, 401)

    def test_blank_long_and_invalid_uuid_refused(self):
        conversation = self.start()
        for content in ("", "   \n", "字"*1001):
            self.assertEqual(self.send(conversation, content).status_code, 400)
        self.assertEqual(self.send(conversation, client_id="bad").status_code, 400)
        self.assertFalse(Message.objects.exists())

    def test_idempotency_and_changed_reused_key(self):
        conversation = self.start(); key = uuid.uuid4()
        first = self.send(conversation, client_id=key).json()
        again = self.send(conversation, client_id=key).json()
        self.assertEqual(first["message"]["id"], again["message"]["id"])
        self.assertEqual(self.send(conversation, "另一内容", key).status_code, 409)
        self.assertEqual(Message.objects.count(), 1)

    def test_rate_limit_is_global_per_sender_and_returns_retry(self):
        conversation = self.start()
        self.assertEqual(self.send(conversation).status_code, 200)
        response = self.send(conversation, "第二条")
        self.assertEqual(response.status_code, 429)
        self.assertIn("Retry-After", response)
        Message.objects.update(created_at=timezone.now()-timedelta(seconds=2))
        Message.objects.bulk_create([Message(conversation=conversation, sender=self.buyer, content=str(i)) for i in range(19)])
        Message.objects.update(created_at=timezone.now()-timedelta(seconds=2))
        self.assertEqual(self.send(conversation).status_code, 429)

    def test_csrf_and_post_only_for_mutations(self):
        conversation = self.start(); self.message(conversation)
        client = Client(enforce_csrf_checks=True); client.force_login(self.buyer)
        for path in (f"/chat/start/{self.product.pk}/", f"/chat/{conversation.pk}/send/", f"/chat/{conversation.pk}/read/"):
            self.assertEqual(client.get(path).status_code, 405)
            self.assertEqual(client.post(path).status_code, 403)
        client.get(f"/chat/{conversation.pk}/")
        token = client.cookies["csrftoken"].value
        self.assertEqual(client.post(f"/chat/{conversation.pk}/send/", {"content":"合法", "client_id":uuid.uuid4(),"csrfmiddlewaretoken":token}).status_code, 200)

    def test_unread_only_recipient_and_only_through_visible_cursor(self):
        conversation = self.start(); incoming = self.message(conversation)
        own = self.message(conversation, self.buyer)
        later = self.message(conversation)
        self.assertEqual(unread_for(self.buyer).count(), 2)
        self.assertEqual(self.client.get('/chat/badge/').json()["unread"], 2)
        before = incoming.read_at
        self.client.get(f"/chat/{conversation.pk}/updates/")
        incoming.refresh_from_db(); self.assertEqual(incoming.read_at, before)
        response = self.client.post(f"/chat/{conversation.pk}/read/", {"through": incoming.pk})
        self.assertEqual(response.json(), {"marked": 1, "unread": 1})
        own.refresh_from_db(); later.refresh_from_db()
        self.assertIsNone(own.read_at); self.assertIsNone(later.read_at)
        self.client.force_login(self.seller)
        self.client.post(f"/chat/{conversation.pk}/read/", {"through": later.pk})
        own.refresh_from_db();later.refresh_from_db()
        self.assertIsNotNone(own.read_at);self.assertIsNone(later.read_at)

    def test_history_and_incremental_cursor_no_duplicates(self):
        conversation = self.start()
        Message.objects.bulk_create([Message(conversation=conversation,sender=self.seller,content=f"消息{i}") for i in range(120)])
        response = self.client.get(f"/chat/{conversation.pk}/")
        self.assertEqual(len(response.context["history"]), 50)
        first = response.context["history"][0].pk
        older = self.client.get(f"/chat/{conversation.pk}/", {"before":first})
        self.assertEqual(len(older.context["history"]), 50)
        self.assertLess(older.context["history"][-1].pk, first)
        cursor = 0; received=[]
        for _ in range(3):
            data=self.client.get(f"/chat/{conversation.pk}/updates/", {"after":cursor}).json()
            received += [m["id"] for m in data["messages"]]
            cursor=received[-1]
        self.assertEqual(len(received), 120);self.assertEqual(len(set(received)), 120)
        self.assertEqual(self.client.get(f"/chat/{conversation.pk}/updates/", {"after":cursor}).json()["messages"], [])

    def test_xss_is_plain_text_and_responses_private(self):
        conversation = self.start(); value='<script>alert("x")</script>'
        self.assertEqual(self.send(conversation, value).json()["message"]["content"], value)
        page=self.client.get(f"/chat/{conversation.pk}/")
        self.assertNotContains(page,value);self.assertContains(page,"&lt;script&gt;")
        self.assertIn("no-store",page["Cache-Control"])
        self.assertIn("no-store",self.client.get(f"/chat/{conversation.pk}/updates/")["Cache-Control"])

    def test_ordering_and_last_message_summary(self):
        first=self.start();other=self.start(self.third)
        Conversation.objects.filter(pk=first.pk).update(updated_at=timezone.now()+timedelta(seconds=1))
        Message.objects.create(conversation=first,sender=self.buyer,content="最新咨询")
        self.client.force_login(self.seller)
        page=self.client.get('/chat/')
        self.assertEqual(page.context["page_obj"].object_list[0].pk,first.pk)
        self.assertContains(page,"最新咨询")

    def test_existing_chat_survives_all_product_states(self):
        conversation=self.start()
        for state in ("RESERVED","OFF_SHELF","SOLD"):
            Product.objects.filter(pk=self.product.pk).update(status=state)
            self.assertEqual(self.start().pk,conversation.pk)
            self.assertEqual(self.client.get(f"/chat/{conversation.pk}/").status_code,200)
        self.assertEqual(self.send(conversation).status_code,200)

    def test_database_uniqueness_and_protect_history(self):
        conversation=self.start();self.message(conversation)
        with self.assertRaises(IntegrityError),transaction.atomic():
            Conversation.objects.create(product=self.product,buyer=self.buyer,seller=self.seller)
        from django.db.models.deletion import ProtectedError
        with self.assertRaises(ProtectedError):self.product.delete()
        with self.assertRaises(ProtectedError):self.buyer.delete()

    def test_local_admin_is_review_only(self):
        from django.contrib import admin
        from django.test import RequestFactory
        request=RequestFactory().get('/admin/')
        request.user=get_user_model().objects.create_superuser(username='chat_auditor',password='test-only-password')
        for model in (Conversation,Message):
            model_admin=admin.site._registry[model]
            self.assertTrue(model_admin.has_view_permission(request))
            self.assertFalse(model_admin.has_add_permission(request))
            self.assertFalse(model_admin.has_change_permission(request))
            self.assertFalse(model_admin.has_delete_permission(request))
            self.assertIsNone(model_admin.actions)

    @override_settings(MIDDLEWARE=['config.public_middleware.DemoAccessMiddleware', *settings.MIDDLEWARE], DEMO_ACCESS_USER='demo', DEMO_ACCESS_PASSWORD='fixture-invitation-only')
    def test_public_invitation_gate_protects_chat(self):
        conversation=self.start()
        for path in ('/chat/',f'/chat/{conversation.pk}/updates/',f'/chat/{conversation.pk}/send/'):
            self.assertEqual(self.client.get(path,secure=True).status_code,401)


class ConversationCompetitionTests(TransactionTestCase):
    def test_two_connections_same_message_nonce(self):
        User=get_user_model();seller=User.objects.create_user(username='send_race_seller');buyer=User.objects.create_user(username='send_race_buyer')
        product=Product.objects.create(seller=seller,title='发送去重',price=59,campus='校园',description='测试')
        conversation=start_conversation(product.pk,buyer);key=uuid.uuid4();barrier=Barrier(2)
        def worker(_):
            try:
                barrier.wait(timeout=10)
                try:return send_message(conversation,buyer,'同一条消息',key).pk
                except OperationalError as exc:
                    if 'locked' not in str(exc).lower():raise
                    return None
            finally:connections.close_all()
        with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(worker,range(2)))
        self.assertTrue(any(results));self.assertEqual(Message.objects.count(),1)

    def test_two_connections_start_same_chat(self):
        User=get_user_model();seller=User.objects.create_user(username='race_seller');buyer=User.objects.create_user(username='race_buyer')
        product=Product.objects.create(seller=seller,title='竞争聊天',price=59,campus='校园',description='测试')
        barrier=Barrier(2)
        def worker(_):
            try:
                barrier.wait(timeout=10)
                try:return start_conversation(product.pk,buyer).pk
                except OperationalError as exc:
                    if 'locked' not in str(exc).lower():raise
                    return None
            finally:connections.close_all()
        with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(worker,range(2)))
        self.assertTrue(any(results));self.assertEqual(Conversation.objects.count(),1)
