"""Restore a reviewed portable demo bundle into a local development database only."""
import hashlib
import json
from decimal import Decimal, InvalidOperation
from pathlib import Path, PurePosixPath
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.files import File
from django.db import transaction
from django.db.models import F
from market.models import DemoProduct, Product
from PIL import Image, UnidentifiedImageError

def assert_local_database():
    project=Path(settings.BASE_DIR).resolve()
    database=Path(settings.DATABASES['default']['NAME']).resolve()
    if not settings.DEBUG or settings.DATABASES['default']['ENGINE']!='django.db.backends.sqlite3' or database!=project/'db.sqlite3':
        raise RuntimeError('演示包只能导入当前项目的本地DEBUG SQLite数据库。')
    if Path(settings.MEDIA_ROOT).resolve()!=project/'media':
        raise RuntimeError('MEDIA_ROOT不是当前项目本地media目录，拒绝写入。')

def import_bundle(bundle, prompt, confirm):
    assert_local_database()
    bundle = Path(bundle).resolve(strict=True)
    try:
        manifest = json.loads((bundle/'catalog.json').read_text(encoding='utf-8'))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError('catalog.json缺失或无法读取。') from exc
    if manifest.get('schema') != 1 or (manifest.get('seller'), manifest.get('buyer')) != ('seller_demo','buyer_demo'):
        raise ValueError('演示包版本或账号映射无效。')
    entries = manifest.get('products')
    if not isinstance(entries,list) or not entries:
        raise ValueError('演示包没有商品。')
    verified=[]; keys=set()
    from qa_tests.demo_products import PRODUCTS
    official={row[0]:(row[1],row[2],row[4]) for row in PRODUCTS}
    if len(entries)>len(official): raise ValueError('演示包商品数量超过审核清单。')
    for entry in entries:
        key=entry.get('key','')
        if not key or key in keys: raise ValueError('演示商品key为空或重复。')
        keys.add(key)
        if key not in official or (entry.get('title'),entry.get('category'),entry.get('description')) != official[key]:
            raise ValueError('演示商品文字/分类与仓库审核清单不符：'+key)
        try:
            price=Product._meta.get_field('price').clean(entry.get('price'), None)
        except (KeyError,InvalidOperation,TypeError,ValidationError) as exc:
            raise ValueError('演示商品价格无效：'+key) from exc
        if not price.is_finite() or price<=0 or price.as_tuple().exponent < -2:
            raise ValueError('演示商品价格无效：'+key)
        rel=PurePosixPath(entry.get('image',''))
        if rel.is_absolute() or '..' in rel.parts or rel.parts[:2] != ('images','products'):
            raise ValueError('商品图片必须使用安全相对路径。')
        path=bundle.joinpath(*rel.parts).resolve()
        if bundle not in path.parents or not path.is_file(): raise ValueError('缺少演示图片：'+key)
        if path.stat().st_size > 5*1024*1024 or hashlib.sha256(path.read_bytes()).hexdigest() != entry.get('image_sha256'):
            raise ValueError('演示图片大小或SHA256不匹配：'+key)
        try:
            with Image.open(path) as image:
                if image.format != 'JPEG' or image.width*image.height > 20_000_000: raise ValueError('演示图片格式或像素超限：'+key)
                image.verify()
        except (OSError,UnidentifiedImageError) as exc: raise ValueError('演示图片损坏：'+key) from exc
        if entry.get('seller') != 'seller_demo' or entry.get('status') != 'ON_SALE':
            raise ValueError('仅接受在售演示商品。')
        verified.append((entry,path,price))
    User=get_user_model(); roles=('seller_demo','buyer_demo')
    existing=set(User.objects.filter(username__in=roles).values_list('username',flat=True))
    credentials={}
    # Request all required new credentials before opening a transaction or creating records.
    for username in roles:
        if username in existing: continue
        password=prompt(f'请设置本地演示账号 {username} 的密码（输入时不显示）：')
        if not password or password != confirm(f'请再次输入 {username} 的密码：'):
            raise ValueError(f'{username} 密码为空或两次输入不一致；尚未写入数据。')
        try: validate_password(password,User(username=username))
        except ValidationError as exc: raise ValueError(f'{username} 密码不符合要求：'+'；'.join(exc.messages)) from exc
        credentials[username]=password
    created_users=created_products=written_images=skipped=0; written=[]
    try:
        with transaction.atomic():
            User.objects.filter(username__in=roles).update(is_active=F('is_active'))
            for username in roles:
                user,created=User.objects.get_or_create(username=username)
                if created:
                    user.set_password(credentials[username]); user.save(update_fields=['password']); created_users+=1
            seller=User.objects.get(username='seller_demo')
            for entry,path,price in verified:
                identity=DemoProduct.objects.select_related('product').filter(key=entry['key']).first()
                if identity:
                    if identity.product.seller_id != seller.pk: raise ValueError('已有演示映射卖家不匹配：'+entry['key'])
                    skipped+=1; continue
                # Never adopt or overwrite an ambiguous existing seller listing.
                if Product.objects.filter(seller=seller,title=entry['title']).exists(): skipped+=1; continue
                product=Product.objects.create(seller=seller,title=entry['title'],price=price,
                    category=entry['category'],campus=entry['campus'],description='【课程演示】'+entry['description'],status='ON_SALE')
                DemoProduct.objects.create(key=entry['key'],product=product); created_products+=1
                try:
                    with path.open('rb') as source:
                        product.image.save(path.name,File(source),save=True)
                    written.append((product.image.storage,product.image.name)); written_images+=1
                except Exception:
                    # Account for partial storage writes even when FieldFile.save raises.
                    if product.image.name: written.append((product.image.storage,product.image.name))
                    raise
    except Exception:
        for storage,name in written:
            try: storage.delete(name)
            except OSError: pass
        raise
    return {'created_users':created_users,'created_products':created_products,'written_images':written_images,
            'already_present_or_ambiguous':skipped,'bundle_products':len(entries)}
