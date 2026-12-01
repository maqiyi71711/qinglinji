from decimal import Decimal
from getpass import getpass
from hashlib import sha256
import json
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.files import File
from django.db import transaction

from market.models import Product
from qa_tests.demo_products import LEGACY_DESCRIPTIONS, PRODUCTS

DEMO_PREFIX = "【课程演示】"
LEGACY_PREFIX = "【本地演示】"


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
    assets = Path(settings.BASE_DIR) / "demo_assets" / "products"
    legacy_hashes = json.loads(
        (assets.parent / "legacy_illustration_hashes.json").read_text(encoding="utf-8")
    )
    for slug, *_ in PRODUCTS:
        if not (assets / f"{slug}.jpg").is_file():
            raise FileNotFoundError(f"缺少演示图片 {slug}.jpg")


    User = get_user_model()
    names = ("seller_demo", "buyer_demo", "buyer_test")
    existing = set(User.objects.filter(username__in=names).values_list("username", flat=True))
    password = None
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
            print("密码不符合要求：", "；".join(exc.messages))
            return

    count_users = count_products = count_images = 0
    written_files = []
    try:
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
            for slug, title, category, price, description in PRODUCTS:
                matches = Product.objects.filter(seller=seller, title=title)
                product = matches.filter(description__startswith=DEMO_PREFIX).first()
                if product is None:
                    product = matches.filter(description__startswith=LEGACY_PREFIX).first()
                if product is None:
                    if matches.exists():
                        print(f"跳过同名非演示商品：{title}")
                        continue
                    product = Product.objects.create(
                        seller=seller, title=title, category=category, price=Decimal(price),
                        campus="演示校区", description=DEMO_PREFIX + description,
                    )
                    count_products += 1

                changes = {}
                if title in LEGACY_DESCRIPTIONS and product.description == LEGACY_PREFIX + LEGACY_DESCRIPTIONS[title]:
                    changes["description"] = DEMO_PREFIX + description
                replace_illustration = False
                if product.image and product.image.name == f"products/course-demo-{slug}.jpg":
                    try:
                        with product.image.open("rb") as image:
                            replace_illustration = sha256(image.read()).hexdigest() == legacy_hashes[slug]
                    except FileNotFoundError:
                        replace_illustration = True
                if not product.image or replace_illustration:
                    with (assets / f"{slug}.jpg").open("rb") as source:
                        product.image.save(f"course-demo-{slug}.jpg", File(source), save=False)
                    written_files.append((product.image.storage, product.image.name))
                    changes["image"] = product.image.name
                    count_images += 1
                if changes:
                    Product.objects.filter(pk=product.pk).update(**changes)
    except Exception:
        for storage, name in written_files:
            storage.delete(name)
        raise
    print(f"初始化完成：新增账号 {count_users} 个，新增商品 {count_products} 件，写入图片 {count_images} 张。")
