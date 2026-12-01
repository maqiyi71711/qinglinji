# 仅初始化本地开发数据库，不覆盖已有账号、商品，不创建订单。
from decimal import Decimal
from getpass import getpass
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import transaction

from market.models import Product

SAMPLES = [
    ("高等数学教材", "BOOK", "20.00", "教材笔记少，保存良好"),
    ("大学英语教材", "BOOK", "15.00", "适合课程复习"),
    ("蓝牙耳机", "DIGITAL", "59.00", "演示用数码商品"),
    ("无线鼠标", "DIGITAL", "35.00", "办公学习使用"),
    ("宿舍护眼台灯", "DAILY", "35.00", "宿舍学习用品"),
    ("宿舍收纳盒", "DAILY", "10.00", "闲置收纳用品"),
    ("羽毛球拍", "OTHER", "45.00", "校园运动用品"),
    ("校园帆布包", "OTHER", "12.00", "日常出行使用"),
]


def ensure_local_database():
    database = settings.DATABASES["default"]
    if (
        not settings.DEBUG
        or database["ENGINE"] != "django.db.backends.sqlite3"
        or Path(database["NAME"]).resolve() != (Path(settings.BASE_DIR) / "db.sqlite3").resolve()
    ):
        raise RuntimeError("仅允许在本地 DEBUG SQLite 开发数据库中初始化。")


def seed_demo(public=False):
    if public:
        database = settings.DATABASES["default"]
        root = Path(settings.BASE_DIR) / "handoff_local" / "public_demo"
        if settings.DEBUG or database["ENGINE"] != "django.db.backends.sqlite3" or Path(database["NAME"]).resolve() != (root / "db.sqlite3").resolve():
            raise RuntimeError("公网演示初始化仅允许独立 public_demo 数据库。")
    else:
        ensure_local_database()
    User = get_user_model()
    names = ("seller_demo", "buyer_demo", "buyer_test")
    existing = set(User.objects.filter(username__in=names).values_list("username", flat=True))
    if existing:
        print("已有同名账号将保留原密码和权限：", ", ".join(sorted(existing)))
    if len(existing) < len(names):
        password = getpass("请设置本地演示账号密码（输入时不显示）：")
        if password != getpass("请再次输入密码："):
            print("两次密码不一致，未写入数据。")
            return
        try:
            for name in names:
                if name not in existing:
                    validate_password(password, User(username=name))
        except ValidationError as exc:
            print("密码不符合要求：", "; ".join(exc.messages))
            return
    else:
        password = None

    count_users = count_products = 0
    with transaction.atomic():
        for name in names:
            user, created = User.objects.get_or_create(username=name)
            if created:
                if password is None:
                    raise RuntimeError("账号状态发生变化，请重新执行。")
                user.set_password(password)
                user.save(update_fields=["password"])
                count_users += 1
        seller = User.objects.get(username="seller_demo")
        for title, category, price, description in SAMPLES:
            _, created = Product.objects.get_or_create(
                seller=seller, title=title,
                defaults={
                    "description": "【本地演示】" + description,
                    "category": category,
                    "price": Decimal(price),
                    "campus": "演示校区",
                    "status": "ON_SALE",
                },
            )
            count_products += int(created)
    print(f"初始化完成：新增账号 {count_users} 个，新增商品 {count_products} 件。")
    print("已有数据保持不变；未创建管理员或订单。")
