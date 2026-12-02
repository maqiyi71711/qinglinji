
from django.db import models
from django.conf import settings


class Product(models.Model):

    # 商品分类
    CATEGORY_CHOICES = [
        ('BOOK', '书籍教材'),
        ('DIGITAL', '数码电子'),
        ('DAILY', '生活用品'),
        ('OTHER', '其他'),
    ]

    # 商品状态
    STATUS_CHOICES = [
        ('ON_SALE', '在售'),
        ('RESERVED', '已预订'),
        ('SOLD', '已售出'),
        ('OFF_SHELF', '已下架'),
    ]

    # 商品所属卖家
    seller = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='products',
        verbose_name='卖家'
    )

    # 商品信息
    title = models.CharField('商品名称', max_length=100)

    description = models.TextField('商品描述')

    price = models.DecimalField(
        '商品价格',
        max_digits=10,
        decimal_places=2
    )

    category = models.CharField(
        '商品分类',
        max_length=20,
        choices=CATEGORY_CHOICES,
        default='OTHER'
    )

    # 校园特色
    campus = models.CharField(
        '所在校区',
        max_length=50
    )

    # 商品图片
    image = models.ImageField(
        '商品图片',
        upload_to='products/',
        blank=True,
        null=True
    )

    # 商品状态
    status = models.CharField(
        '商品状态',
        max_length=20,
        choices=STATUS_CHOICES,
        default='ON_SALE'
    )

    show_sold_publicly = models.BooleanField("公开已售记录", default=True)

    # 发布时间
    created_at = models.DateTimeField(
        '发布时间',
        auto_now_add=True
    )

    updated_at = models.DateTimeField(
        '更新时间',
        auto_now=True
    )

    def __str__(self):
        return self.title

    class Meta:
        verbose_name = '商品'
        verbose_name_plural = '商品管理'
        ordering = ['-created_at']


class DemoProduct(models.Model):
    """Stable catalog identity; never inferred from a changed title after adoption."""
    key = models.SlugField(max_length=64, unique=True)
    product = models.OneToOneField(Product, on_delete=models.PROTECT, related_name="demo_identity")
