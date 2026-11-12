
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