import uuid
from django.conf import settings
from django.db import models


class Conversation(models.Model):
    product = models.ForeignKey("market.Product", on_delete=models.PROTECT, related_name="conversations")
    buyer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="buyer_conversations")
    seller = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="seller_conversations")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ("-updated_at", "-pk")
        constraints = [
            models.UniqueConstraint(fields=("product", "buyer"), name="unique_product_buyer_conversation"),
            models.CheckConstraint(condition=~models.Q(buyer=models.F("seller")), name="chat_distinct_participants"),
        ]

    def __str__(self):
        return f"会话 #{self.pk} · {self.product.title}"


class Message(models.Model):
    conversation = models.ForeignKey(Conversation, on_delete=models.PROTECT, related_name="messages")
    sender = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="chat_messages")
    content = models.CharField(max_length=1000)
    client_id = models.UUIDField(default=uuid.uuid4)
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("id",)
        constraints = [models.UniqueConstraint(fields=("conversation", "sender", "client_id"), name="chat_send_idempotency")]
        indexes = [models.Index(fields=("conversation", "id"), name="chat_conversation_cursor"),
                   models.Index(fields=("sender", "created_at"), name="chat_sender_rate"),
                   models.Index(fields=("conversation", "read_at"), name="chat_unread")]

    def __str__(self):
        return f"消息 #{self.pk} · 会话 #{self.conversation_id}"
