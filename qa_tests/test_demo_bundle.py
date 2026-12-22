import hashlib
import json
import shutil
from decimal import Decimal
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.core.management import call_command
from market.models import DemoProduct, Product
from orders.models import Order
from django.utils import timezone

from qa_tests.demo_bundle import import_bundle


class PortableDemoBundleTests(TestCase):
    def setUp(self):
        self.media=TemporaryDirectory()
        self.enterContext(self.media)
        self.enterContext(override_settings(MEDIA_ROOT=self.media.name))
        self.enterContext(patch('qa_tests.demo_bundle.assert_local_database'))
        self.bundle=Path(settings.BASE_DIR)/'demo_data'

    def names(self):
        return sorted(str(p.relative_to(self.media.name)) for p in Path(self.media.name).rglob('*') if p.is_file())

    def password(self,username):return 'Larch!Garden-2026'
    def confirm_password(self,username):return 'Larch!Garden-2026'

    def test_import_creates_two_roles_29_open_products_and_valid_relative_images(self):
        result=import_bundle(self.bundle,self.password,self.confirm_password)
        self.assertEqual((result['created_users'],result['created_products'],result['written_images']),(2,29,29))
        self.assertEqual(set(get_user_model().objects.values_list('username',flat=True)),{'seller_demo','buyer_demo'})
        self.assertEqual(Product.objects.count(),29)
        self.assertEqual(DemoProduct.objects.count(),29)
        self.assertEqual(Product.objects.filter(status='ON_SALE').count(),29)
        for product in Product.objects.select_related('seller'):
            self.assertEqual(product.seller.username,'seller_demo')
            self.assertTrue(product.image.storage.exists(product.image.name))
            self.assertTrue(product.image.name.startswith('products/'))
            self.assertTrue(Path(product.image.path).is_relative_to(Path(self.media.name)))
            self.assertTrue(product.description.startswith('【课程演示】'))

    def test_repeat_keeps_password_products_and_files(self):
        import_bundle(self.bundle,self.password,self.confirm_password)
        User=get_user_model();hashes=dict(User.objects.values_list('username','password'))
        snapshot=list(Product.objects.order_by('pk').values_list('pk','title','price','status','image'))
        files=self.names()
        result=import_bundle(self.bundle,self.password,self.confirm_password)
        self.assertEqual((result['created_users'],result['created_products'],result['written_images']),(0,0,0))
        self.assertEqual(dict(User.objects.values_list('username','password')),hashes)
        self.assertEqual(list(Product.objects.order_by('pk').values_list('pk','title','price','status','image')),snapshot)
        self.assertEqual(self.names(),files)

    def test_existing_local_users_keep_passwords_and_user_product_is_not_overwritten(self):
        User=get_user_model();seller=User.objects.create_user(username='seller_demo',password='Old-Seller-password-44')
        buyer=User.objects.create_user(username='buyer_demo',password='Old-Buyer-password-44')
        Product.objects.create(seller=seller,title='蓝牙耳机',price=Decimal('777'),category='OTHER',campus='个人校区',
            description='私人商品说明',status='OFF_SHELF')
        seller_hash=seller.password;buyer_hash=buyer.password
        result=import_bundle(self.bundle,self.password,self.confirm_password)
        self.assertEqual((result['created_users'],result['created_products']),(0,28))
        seller.refresh_from_db();buyer.refresh_from_db()
        self.assertEqual((seller.password,buyer.password),(seller_hash,buyer_hash))
        existing=Product.objects.get(title='蓝牙耳机')
        self.assertEqual((existing.price,existing.category,existing.campus,existing.description,existing.status),
            (Decimal('777'),'OTHER','个人校区','私人商品说明','OFF_SHELF'))
        self.assertFalse(DemoProduct.objects.filter(product=existing).exists())

    def test_preserves_existing_transactions_reviews_and_chat(self):
        User=get_user_model();seller=User.objects.create_user(username='seller_demo',password='Old-Seller-password-44')
        buyer=User.objects.create_user(username='buyer_demo',password='Old-Buyer-password-44')
        product=Product.objects.create(seller=seller,title='既有私人商品',price=42,campus='校区',description='已有数据')
        order=Order.objects.create(product=product,buyer=buyer,total_price=42,status='COMPLETED',
            meetup_location='原面交地点',meetup_time=timezone.now())
        from chat.models import Conversation,Message
        conversation=Conversation.objects.create(product=product,buyer=buyer,seller=seller)
        message=Message.objects.create(conversation=conversation,sender=buyer,content='原消息')
        import_bundle(self.bundle,self.password,self.confirm_password)
        order.refresh_from_db();message.refresh_from_db();product.refresh_from_db()
        self.assertEqual((order.total_price,order.status,product.status,message.content),(Decimal('42'),'COMPLETED','ON_SALE','原消息'))
        self.assertEqual(Order.objects.count(),1);self.assertEqual(Message.objects.count(),1)

    def test_bad_path_hash_and_image_are_rejected_before_database_write(self):
        with TemporaryDirectory() as folder:
            copy=Path(folder)/'bundle';shutil.copytree(self.bundle,copy)
            catalog_path=copy/'catalog.json';catalog=json.loads(catalog_path.read_text(encoding='utf-8'))
            catalog['products'][0]['image']='images/products/../../escape.jpg'
            catalog_path.write_text(json.dumps(catalog),encoding='utf-8')
            with self.assertRaises(ValueError):import_bundle(copy,self.password,self.confirm_password)
        self.assertFalse(get_user_model().objects.exists());self.assertFalse(Product.objects.exists())
        with TemporaryDirectory() as folder:
            copy=Path(folder)/'bundle';shutil.copytree(self.bundle,copy)
            image=copy/'images/products'/json.loads((copy/'catalog.json').read_text(encoding='utf-8'))['products'][0]['image'].split('/')[-1]
            image.write_bytes(b'<script>not image</script>')
            with self.assertRaises(ValueError):import_bundle(copy,self.password,self.confirm_password)
        self.assertFalse(get_user_model().objects.exists());self.assertFalse(Product.objects.exists())

    def test_password_mismatch_does_not_create_users_or_products(self):
        with self.assertRaises(ValueError):import_bundle(self.bundle,lambda _: 'first',lambda _: 'second')
        self.assertFalse(get_user_model().objects.exists());self.assertFalse(Product.objects.exists())

    def test_invalid_price_precision_is_rejected_before_any_user_is_created(self):
        with TemporaryDirectory() as folder:
            copy=Path(folder)/'bundle';shutil.copytree(self.bundle,copy)
            path=copy/'catalog.json';catalog=json.loads(path.read_text(encoding='utf-8'))
            catalog['products'][0]['price']='12.345';path.write_text(json.dumps(catalog),encoding='utf-8')
            with self.assertRaises(ValueError):import_bundle(copy,self.password,self.confirm_password)
        self.assertFalse(get_user_model().objects.exists());self.assertFalse(Product.objects.exists())

    def test_each_product_keeps_its_public_price_snapshot(self):
        import_bundle(self.bundle,self.password,self.confirm_password)
        expected={item['key']:Decimal(item['price']) for item in json.loads((self.bundle/'catalog.json').read_text(encoding='utf-8'))['products']}
        for identity in DemoProduct.objects.select_related('product'):
            self.assertEqual(identity.product.price,expected[identity.key],identity.key)

    def test_documented_management_command_runs_the_bundle_importer(self):
        with patch('accounts.management.commands.import_demo_bundle.ensure_local_database'), \
             patch('accounts.management.commands.import_demo_bundle.getpass',side_effect=self.password):
            output=StringIO()
            call_command('import_demo_bundle',bundle=str(self.bundle),stdout=output)
        self.assertIn("'created_products': 29",output.getvalue())
        self.assertEqual(Product.objects.count(),29)
