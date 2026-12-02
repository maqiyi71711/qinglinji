"""4 号业务：商品展示（公共首页、商品列表与筛选、商品详情）。

遵循《青邻集七人协作开发指南》第 07 节的约定：
- 只读取 market.Product，不新增模型字段、不写迁移；
- 分类 BOOK / DIGITAL / DAILY / OTHER，状态 ON_SALE / RESERVED / SOLD / OFF_SHELF；
- 公共地址为 /products/、/products/<id>/，首页 / 显示数据库里的真实商品；
- 下单入口交给 5 号：/orders/create/<product_id>/，本模块只负责展示入口按钮。

本文件由 4 号维护，其他模块请勿直接修改；需要联动时先和 4 号确认。
"""

from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_safe

from .models import Product

# 商品状态常量：与 market/models.py 中的 STATUS_CHOICES 取值保持一致。
ON_SALE = "ON_SALE"
RESERVED = "RESERVED"
SOLD = "SOLD"
OFF_SHELF = "OFF_SHELF"

# 列表页默认只展示仍可浏览的商品：在售 + 已预订。
# 已下架（OFF_SHELF）与已售出（SOLD）不进入可购买列表。
LIST_STATUSES = (ON_SALE, RESERVED)

HOME_LATEST_COUNT = 8
HOME_TEXTBOOK_COUNT = 4
LIST_PAGE_SIZE = 12

SORT_CHOICES = (
    ("newest", "最新发布"),
    ("price_asc", "价格从低到高"),
    ("price_desc", "价格从高到低"),
)
SORT_ORDERS = {
    "newest": ("-created_at", "-id"),
    "price_asc": ("price", "-created_at", "-id"),
    "price_desc": ("-price", "-created_at", "-id"),
}

CATEGORY_LABELS = dict(Product.CATEGORY_CHOICES)
TEXTBOOK_CATEGORY = "BOOK"


def _clean_text(value, limit=50):
    """去掉首尾空格并限制长度，避免超长查询串拖慢 SQLite。"""
    return (value or "").strip()[:limit]


def _base_queryset():
    # select_related：列表和详情都要显示卖家用户名，避免 N+1 查询。
    return Product.objects.select_related("seller__account_profile")


def _active_products():
    return _base_queryset().filter(status__in=LIST_STATUSES)


def _campus_choices():
    """校区筛选下拉框的选项直接取自数据库，避免把校区写死在代码里。

    说明书没有限定校区字段的取值，Product.campus 目前是自由文本；
    这里按在售商品的现有取值生成选项，3 号发布新校区后自动出现。
    """
    return (
        _active_products()
        .exclude(campus="")
        .values_list("campus", flat=True)
        .distinct()
        .order_by("campus")
    )


def _filter_products(request, category_override=None):
    """按关键词 / 分类 / 校区筛选并排序，返回 (queryset, filters)。"""
    q = _clean_text(request.GET.get("q"))
    category = category_override or _clean_text(request.GET.get("category"), 20)
    campus = _clean_text(request.GET.get("campus"), 50)
    sort = _clean_text(request.GET.get("sort"), 20) or "newest"

    # 只接受约定内的取值，非法参数当作"未筛选"，避免拼出奇怪的查询。
    if category not in CATEGORY_LABELS:
        category = ""
    if sort not in SORT_ORDERS:
        sort = "newest"

    queryset = _active_products()
    if q:
        queryset = queryset.filter(
            Q(title__icontains=q) | Q(description__icontains=q)
        )
    if category:
        queryset = queryset.filter(category=category)
    if campus:
        queryset = queryset.filter(campus=campus)
    queryset = queryset.order_by(*SORT_ORDERS[sort])

    filters = {"q": q, "category": category, "campus": campus, "sort": sort}
    return queryset, filters


def _render_list(request, category_override=None):
    queryset, filters = _filter_products(request, category_override=category_override)
    paginator = Paginator(queryset, LIST_PAGE_SIZE)
    page_obj = paginator.get_page(request.GET.get("page"))
    return render(
        request,
        "market/list.html",
        {
            "page_obj": page_obj,
            "products": page_obj.object_list,
            "filters": filters,
            "categories": Product.CATEGORY_CHOICES,
            "campuses": _campus_choices(),
            "sort_choices": SORT_CHOICES,
            "result_count": paginator.count,
            "is_textbook_zone": filters["category"] == TEXTBOOK_CATEGORY,
        },
    )


@require_safe
def home(request):
    """首页：用真实商品替换原来的静态介绍页。"""
    active = _active_products().order_by("-created_at", "-id")
    latest_products = list(active.filter(status=ON_SALE)[:HOME_LATEST_COUNT])
    textbook_products = list(
        active.filter(status=ON_SALE, category=TEXTBOOK_CATEGORY)[:HOME_TEXTBOOK_COUNT]
    )

    counts = {
        row["category"]: row["total"]
        for row in active.filter(status=ON_SALE)
        .order_by()
        .values("category")
        .annotate(total=Count("id"))
    }
    category_cards = [
        {"code": code, "label": label, "count": counts.get(code, 0)}
        for code, label in Product.CATEGORY_CHOICES
    ]

    return render(
        request,
        "home.html",
        {
            "latest_products": latest_products,
            "textbook_products": textbook_products,
            "category_cards": category_cards,
            "categories": Product.CATEGORY_CHOICES,
            "total_on_sale": sum(counts.values()),
            "campuses": _campus_choices(),
        },
    )


@require_safe
def product_list(request):
    """商品列表：支持关键词、分类、校区筛选与排序。"""
    return _render_list(request)


@require_safe
def textbook_list(request):
    """教材专区：等价于"分类 = 书籍教材"的列表页。"""
    return _render_list(request, category_override=TEXTBOOK_CATEGORY)


@require_safe
def product_detail(request, pk):
    """商品详情：下架商品对非卖家隐藏，已售出商品保留只读展示。"""
    product = get_object_or_404(_base_queryset(), pk=pk)
    is_owner = request.user.is_authenticated and request.user.pk == product.seller_id

    # 下架商品只有卖家自己还能看到（用于核对自己的商品），其他人一律 404。
    if product.status == SOLD and not product.show_sold_publicly and not is_owner:
        if not request.user.is_authenticated or not product.orders.filter(
            buyer=request.user, status="COMPLETED",
        ).exists():
            raise Http404
    if product.status == OFF_SHELF and not is_owner:
        raise Http404("商品已下架")

    can_order = (
        product.status == ON_SALE
        and request.user.is_authenticated
        and not is_owner
    )

    return render(
        request,
        "market/detail.html",
        {
            "product": product,
            "is_owner": is_owner,
            "can_order": can_order,
        },
    )
