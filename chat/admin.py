from django.contrib import admin
from .models import Conversation, Message


class ReviewOnlyAdmin(admin.ModelAdmin):
    actions = None

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Conversation)
class ConversationAdmin(ReviewOnlyAdmin):
    list_display = ("id", "product", "buyer", "seller", "updated_at")
    list_select_related = ("product", "buyer", "seller")
    search_fields = ("product__title", "buyer__username", "seller__username")
    list_filter = ("created_at",)
    readonly_fields = tuple(f.name for f in Conversation._meta.fields)


@admin.register(Message)
class MessageAdmin(ReviewOnlyAdmin):
    list_display = ("id", "conversation_id", "sender", "kind", "created_at", "read_at")
    list_select_related = ("sender",)
    search_fields = ("=conversation_id", "sender__username")
    list_filter = ("created_at", "read_at")
    readonly_fields = tuple(f.name for f in Message._meta.fields if f.name not in ('image', 'thumbnail')) + ('private_image_summary',)
    fields = readonly_fields

    @admin.display(description='图片附件')
    def private_image_summary(self, obj):
        return '私有图片，仅会话参与者可在聊天中查看。' if obj.image else '无图片'
