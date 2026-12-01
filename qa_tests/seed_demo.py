from decimal import Decimal
from getpass import getpass
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.files import File
from django.db import transaction
from django.db.models import F

from market.models import DemoProduct, Product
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
        if (settings.DEBUG or database["ENGINE"] != "django.db.backends.sqlite3"
            or Path(database["NAME"]).resolve() != (root / "db.sqlite3").resolve()
            or Path(settings.MEDIA_ROOT).resolve() != (root / "media").resolve()):
            raise RuntimeError("公网演示初始化仅允许独立 public_demo 数据库。")
    else:
        ensure_local_database()
    assets = Path(settings.BASE_DIR) / "demo_assets" / "products"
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
    skipped = []
    written_files = []
    try:
        with transaction.atomic():
            # SQLite first-write serialization also protects the read/attach sequence.
            User.objects.filter(username__in=names).update(is_active=F("is_active"))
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
                identity = DemoProduct.objects.select_related("product").filter(key=slug).first()
                if identity:
                    product = identity.product
                    if product.seller_id != seller.pk:
                        skipped.append(slug)
                        print(f"归属不符，保留并跳过：{slug}")
                        continue
                else:
                    matches = list(Product.objects.filter(seller=seller, title=title))
                    known_descriptions = {DEMO_PREFIX + description}
                    if title in LEGACY_DESCRIPTIONS:
                        known_descriptions.add(LEGACY_PREFIX + LEGACY_DESCRIPTIONS[title])
                    if matches:
                        if (len(matches) != 1 or matches[0].description not in known_descriptions
                            or matches[0].category != category or matches[0].campus != "演示校区"
                            or DemoProduct.objects.filter(product=matches[0]).exists()):
                            skipped.append(slug)
                            print(f"同名或归属有歧义，保留并跳过：{slug}")
                            continue
                        product = matches[0]
                    else:
                        product = Product.objects.create(
                            seller=seller, title=title, category=category, price=Decimal(price),
                            campus="演示校区", description=DEMO_PREFIX + description,
                        )
                        count_products += 1
                    DemoProduct.objects.create(key=slug, product=product)

                # Never overwrite an existing image, price, status, description or title.
                if not product.image:
                    with (assets / f"{slug}.jpg").open("rb") as source:
                        product.image.save(f"course-demo-{slug}.jpg", File(source), save=False)
                    written_files.append((product.image.storage, product.image.name))
                    if Product.objects.filter(pk=product.pk, image__in=("",)).update(image=product.image.name) != 1:
                        if Product.objects.filter(pk=product.pk, image__isnull=True).update(image=product.image.name) != 1:
                            raise RuntimeError("商品图片已变化，本次初始化撤销。")
                    count_images += 1
    except Exception:
        for storage, name in written_files:
            storage.delete(name)
        raise
    print(f"初始化完成：新增账号 {count_users} 个，新增商品 {count_products} 件，写入图片 {count_images} 张。")
    report = demo_report()
    report.update(created_users=count_users, created_products=count_products, written_images=count_images, skipped=skipped)
    print(f"演示目录统计：{report}")
    return report


def demo_report():
    targets = Product.objects.filter(demo_identity__key__in=[row[0] for row in PRODUCTS])
    return {
        "target_products": targets.count(),
        "with_images": sum(bool(p.image) and p.image.storage.exists(p.image.name) for p in targets),
        "on_sale": targets.filter(status="ON_SALE").count(),
        "reserved": targets.filter(status="RESERVED").count(),
        "sold": targets.filter(status="SOLD").count(),
        "off_shelf": targets.filter(status="OFF_SHELF").count(),
        "other_products": Product.objects.exclude(pk__in=targets.values("pk")).count(),
        "total_products": Product.objects.count(),
    }
