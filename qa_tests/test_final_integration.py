import secrets
import hashlib
import json
from contextlib import redirect_stdout
from datetime import timedelta
from decimal import Decimal
from io import BytesIO, StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.utils import timezone
from PIL import Image

from chat.models import Conversation, Message
from market.models import DemoProduct, Product
from orders.models import Order
from qa_tests.demo_products import LEGACY_DESCRIPTIONS, PRODUCTS
from qa_tests.seed_demo import DEMO_PREFIX, LEGACY_PREFIX, seed_demo


class SafeCatalogTests(TestCase):
    def setUp(self):
        self.media = self.enterContext(TemporaryDirectory())
        self.enterContext(override_settings(MEDIA_ROOT=self.media))
        self.enterContext(patch('qa_tests.seed_demo.ensure_local_database'))
        self.enterContext(redirect_stdout(StringIO()))
        User = get_user_model()
        self.seller = User.objects.create_user(username='seller_demo')
        self.buyer = User.objects.create_user(username='buyer_demo')
        User.objects.create_user(username='buyer_test')

    def files(self):
        return sorted(str(p.relative_to(self.media)) for p in Path(self.media).rglob('*') if p.is_file())

    def test_thirty_assets_match_catalog_and_have_credits(self):
        credits = (Path(settings.BASE_DIR)/'static/market/demo-photo-credits.html').read_text(encoding='utf-8')
        slugs = [row[0] for row in PRODUCTS]
        manifest={row['file']:row for row in json.loads((Path(settings.BASE_DIR)/'demo_assets/manifest.json').read_text(encoding='utf-8'))}
        self.assertEqual(len(slugs),30)
        self.assertEqual(len(set(slugs)),30)
        self.assertEqual(len(list((Path(settings.BASE_DIR)/'demo_assets/products').glob('*.jpg'))),30)
        for slug in slugs:
            image = Path(settings.BASE_DIR)/'demo_assets/products'/f'{slug}.jpg'
            self.assertIn(f'{slug}.jpg',credits)
            self.assertLess(image.stat().st_size,300*1024)
            self.assertEqual(hashlib.sha256(image.read_bytes()).hexdigest(),manifest[image.name]['sha256'])
            with Image.open(image) as opened:
                self.assertEqual(opened.size,(880,660));opened.verify()

    def test_stable_identity_survives_renaming_and_preserves_custom_image(self):
        seed_demo();identity=DemoProduct.objects.get(key='bluetooth-earbuds');product=identity.product
        product.title='我改过的标题';product.price=Decimal('49');product.description='自定义说明'
        product.image='products/user-selected.webp';product.status='SOLD';product.save()
        before=self.files();hashes=dict(get_user_model().objects.values_list('pk','password'))
        with patch('qa_tests.seed_demo.getpass',side_effect=AssertionError('Must not ask/reset')):
            seed_demo();seed_demo()
        product.refresh_from_db()
        self.assertEqual((product.title,product.price,product.description,product.status,product.image.name),
            ('我改过的标题',Decimal('49'),'自定义说明','SOLD','products/user-selected.webp'))
        self.assertEqual(Product.objects.count(),30);self.assertEqual(DemoProduct.objects.count(),30)
        self.assertEqual(self.files(),before)
        self.assertEqual(dict(get_user_model().objects.values_list('pk','password')),hashes)

    def test_legacy_eight_adopted_with_status_price_order_and_chat_preserved(self):
        for slug,title,category,price,description in PRODUCTS:
            if title in LEGACY_DESCRIPTIONS:
                Product.objects.create(seller=self.seller,title=title,category=category,price=price,
                    description=LEGACY_PREFIX+LEGACY_DESCRIPTIONS[title],campus='演示校区')
        product=Product.objects.get(title='蓝牙耳机');product.price=Decimal('49');product.status='SOLD';product.save()
        order=Order.objects.create(product=product,buyer=self.buyer,total_price=Decimal('59'),status='COMPLETED',
            meetup_time=timezone.now()+timedelta(days=1),meetup_location='旧交易')
        conversation=Conversation.objects.create(product=product,buyer=self.buyer,seller=self.seller)
        message=Message.objects.create(conversation=conversation,sender=self.buyer,content='旧聊天')
        old_fields={k:v for k,v in Product.objects.filter(pk=product.pk).values().get().items() if k!='image'}
        report=seed_demo()
        product.refresh_from_db();order.refresh_from_db();message.refresh_from_db()
        self.assertEqual(report['created_products'],22);self.assertEqual(report['target_products'],30)
        self.assertEqual(report['sold'],1);self.assertEqual(report['with_images'],30)
        self.assertEqual({k:v for k,v in Product.objects.filter(pk=product.pk).values().get().items() if k!='image'},old_fields)
        self.assertEqual((order.status,order.total_price,message.content),('COMPLETED',Decimal('59'),'旧聊天'))
        self.assertTrue(product.image.storage.exists(product.image.name))

    def test_ambiguous_and_user_owned_products_are_not_overwritten(self):
        for description in (DEMO_PREFIX+PRODUCTS[0][4],LEGACY_PREFIX+LEGACY_DESCRIPTIONS['高等数学教材']):
            Product.objects.create(seller=self.seller,title='高等数学教材',price=99,category='BOOK',
                description=description,campus='演示校区')
        custom=Product.objects.create(seller=self.seller,title='校园帆布包',price=19,description='我的东西',campus='校区')
        other=Product.objects.create(seller=self.buyer,title='蓝牙耳机',price=66,description='用户自建',campus='校区')
        snapshot=list(Product.objects.order_by('pk').values())
        report=seed_demo()
        self.assertEqual(set(report['skipped']),{'calculus','tote'})
        self.assertFalse(DemoProduct.objects.filter(key__in=('calculus','tote')).exists())
        for row in snapshot:self.assertEqual(Product.objects.filter(pk=row['id']).values().get(),row)
        self.assertEqual(report['other_products'],4)

    def test_failed_copy_rolls_back_db_and_removes_only_new_files(self):
        sentinel=Path(self.media)/'untouched.txt';sentinel.write_text('preserve')
        from django.db.models.fields.files import FieldFile
        original=FieldFile.save;calls=0
        def fail_second(field,*args,**kwargs):
            nonlocal calls
            calls+=1
            if calls==2:raise OSError('simulated storage failure')
            return original(field,*args,**kwargs)
        with patch.object(FieldFile,'save',fail_second),self.assertRaises(OSError):seed_demo()
        self.assertFalse(Product.objects.exists());self.assertFalse(DemoProduct.objects.exists())
        self.assertEqual(self.files(),['untouched.txt'])

    def test_public_seed_rejects_wrong_db_or_media(self):
        with override_settings(DEBUG=False),self.assertRaises(RuntimeError):seed_demo(public=True)
        expected=Path(settings.BASE_DIR)/'handoff_local/public_demo/db.sqlite3'
        # Inspect guard without opening or creating any public database.
        with patch.dict(settings.DATABASES['default'],NAME=str(expected)),override_settings(DEBUG=False),self.assertRaises(RuntimeError):
            seed_demo(public=True)


class FinalUIAndImageTests(TestCase):
    def setUp(self):
        self.media=self.enterContext(TemporaryDirectory())
        self.enterContext(override_settings(MEDIA_ROOT=self.media))
        self.seller=get_user_model().objects.create_user(username='final_seller')
        self.buyer=get_user_model().objects.create_user(username='final_buyer')
        self.product=Product.objects.create(seller=self.seller,title='测试耳机',price=59,campus='校区',description='图片换新')
        self.client.force_login(self.seller)

    def image(self,name='replace.png'):
        output=BytesIO();Image.new('RGB',(80,60),'green').save(output,format='PNG')
        return SimpleUploadedFile(name,output.getvalue(),content_type='image/png')

    def data(self,**extra):
        return dict(title='测试耳机',price='59.00',category='DIGITAL',campus='校区',description='图片换新',**extra)

    def test_navigation_detail_and_form_integrate_both_modules(self):
        page=self.client.get(f'/products/{self.product.pk}/')
        for text in ('修改价格','消息中心','演示照片来源'):self.assertContains(page,text)
        self.assertContains(page,'data-sync-url=')
        form=self.client.get(f'/products/{self.product.pk}/edit/')
        for marker in ('data-image-input','data-image-dropzone','data-image-preview','image-preview.js'):
            self.assertContains(form,marker)
        self.client.force_login(self.buyer)
        page=self.client.get(f'/products/{self.product.pk}/')
        self.assertContains(page,'联系卖家');self.assertContains(page,'预约面交')
        self.assertNotContains(page,'修改价格')

    def test_replace_image_keeps_old_file_and_third_party_cannot_replace(self):
        self.product.image.save('original.png',self.image(),save=True);old=self.product.image.path
        self.assertEqual(self.client.post(f'/products/{self.product.pk}/edit/',self.data(image=self.image())).status_code,302)
        self.product.refresh_from_db();self.assertNotEqual(self.product.image.path,old)
        self.assertTrue(Path(old).is_file());self.assertTrue(Path(self.product.image.path).is_file())
        current=self.product.image.name;self.client.force_login(self.buyer)
        self.assertEqual(self.client.post(f'/products/{self.product.pk}/edit/',self.data(image=self.image())).status_code,404)
        self.product.refresh_from_db();self.assertEqual(self.product.image.name,current)

    def test_bad_image_and_reserved_image_change_are_rejected(self):
        bad=SimpleUploadedFile('attack.png',b'<script>bad</script>',content_type='image/png')
        result=self.client.post(f'/products/{self.product.pk}/edit/',self.data(image=bad))
        self.assertIn('image',result.context['form'].errors)
        Product.objects.filter(pk=self.product.pk).update(status='RESERVED')
        self.assertEqual(self.client.post(f'/products/{self.product.pk}/edit/',self.data(image=self.image())).status_code,409)
        self.assertEqual(list(Path(self.media).rglob('*.png')),[])

    def test_off_shelf_image_change_allowed_but_price_change_is_not(self):
        Product.objects.filter(pk=self.product.pk).update(status='OFF_SHELF')
        self.assertEqual(self.client.post(f'/products/{self.product.pk}/edit/',self.data(image=self.image())).status_code,302)
        data=self.data(image=self.image());data['price']='49'
        self.assertEqual(self.client.post(f'/products/{self.product.pk}/edit/',data).status_code,409)
        self.product.refresh_from_db();self.assertEqual(self.product.price,Decimal('59'))
