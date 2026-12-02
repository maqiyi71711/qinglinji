
from django.db import models
from django.conf import settings


class Order(models.Model):

    # 订单状态
    STATUS_CHOICES = [
        ('PENDING', '待卖家确认'),
        ('CONFIRMED', '待面交'),
        ('COMPLETED', '已完成'),
        ('CANCELLED', '已取消'),
    ]

    # 订单对应的商品
    product = models.ForeignKey(
        'market.Product',
        on_delete=models.PROTECT,
        related_name='orders',
        verbose_name='商品'
    )

    # 购买者
    buyer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='purchases',
        verbose_name='买家'
    )

    # 订单成交价格（保存下单时的商品价格）
    total_price = models.DecimalField(
        '订单金额',
        max_digits=10,
        decimal_places=2
    )

    # 校园面交预约
    meetup_location = models.CharField(
        '面交地点',
        max_length=100
    )

    meetup_time = models.DateTimeField(
        '预约时间'
    )

    # 买家备注
    remark = models.TextField(
        '订单备注',
        blank=True
    )

    # 订单状态
    status = models.CharField(
        '订单状态',
        max_length=20,
        choices=STATUS_CHOICES,
        default='PENDING'
    )

    # 创建时间
    created_at = models.DateTimeField(
        '创建时间',
        auto_now_add=True
    )

    updated_at = models.DateTimeField(
        '更新时间',
        auto_now=True
    )

    def __str__(self):
        return f'订单{self.id} - {self.product.title}'

    class Meta:
        verbose_name = '订单'
        verbose_name_plural = '订单管理'
        ordering = ['-created_at']

        # 同一件商品不能同时存在多个进行中的订单
        constraints = [
            models.UniqueConstraint(
                fields=['product'],
                condition=models.Q(
                    status__in=['PENDING', 'CONFIRMED']
                ),
                name='unique_active_order_per_product'
            )
        ]

class Review(models.Model):
    order = models.ForeignKey(Order, on_delete=models.PROTECT, related_name="reviews")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="written_reviews")
    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="received_reviews")
    stars = models.PositiveSmallIntegerField("评分", blank=True, null=True)
    body = models.CharField("文字评价", max_length=500, blank=True)
    hidden = models.BooleanField("屏蔽违规评价", default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at", "-pk")
        constraints = [
            models.UniqueConstraint(fields=("order", "author"), name="one_review_per_direction"),
            models.CheckConstraint(condition=~models.Q(author=models.F("recipient")), name="review_distinct_participants"),
            models.CheckConstraint(condition=models.Q(stars__isnull=True) | models.Q(stars__range=(1, 5)), name="valid_review_stars"),
            models.CheckConstraint(condition=models.Q(stars__isnull=False) | ~models.Q(body=""), name="review_has_content"),
        ]


class TradeNotice(models.Model):
    EVENTS = [
        ("CONSULT", "有同学咨询你的商品"),
        ("RESERVE", "收到新的面交预约"),
        ("CONFIRM", "卖家已确认面交预约"),
        ("REJECT", "卖家已拒绝面交预约"),
        ("CANCEL", "对方已取消面交预约"),
        ("COMPLETE", "交易已完成"),
        ("REVIEW", "可以为这笔交易填写评价"),
    ]
    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="trade_notices")
    order = models.ForeignKey(Order, on_delete=models.CASCADE, null=True, blank=True)
    conversation = models.ForeignKey("chat.Conversation", on_delete=models.CASCADE, null=True, blank=True)
    event = models.CharField(max_length=12, choices=EVENTS)
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("-created_at", "-pk")
        indexes = [models.Index(fields=("recipient", "read_at"), name="trade_notice_unread")]
        constraints = [
            models.UniqueConstraint(fields=("recipient", "order", "event"), name="trade_order_notice_once"),
            models.UniqueConstraint(fields=("recipient", "conversation", "event"), name="trade_consult_notice_once"),
            models.CheckConstraint(condition=(
                models.Q(order__isnull=True, conversation__isnull=False, event="CONSULT") |
                (models.Q(order__isnull=False, conversation__isnull=True) & ~models.Q(event="CONSULT"))
            ), name="trade_notice_has_target"),
        ]
