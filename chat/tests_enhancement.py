from contextlib import redirect_stdout
from datetime import timedelta
from decimal import Decimal
from io import BytesIO, StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import uuid

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import transaction
from django.test import Client, TestCase, override_settings
from django.utils import timezone
from PIL import Image

from market.models import Product
from market.views_price import change_price
from orders.models import Order
from .images import PrivateChatStorage, prepare_image
from .models import Conversation, Message
from .services import send_message, start_conversation, unread_for


class EnhancementTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User=get_user_model()
        cls.seller=User.objects.create_user(username='enhance_seller')
        cls.buyer=User.objects.create_user(username='enhance_buyer')
        cls.other=User.objects.create_user(username='enhance_other')
        cls.product=Product.objects.create(seller=cls.seller,title='蓝牙耳机',price=59,campus='校区',description='九成新')

    def setUp(self):
        self.folder=self.enterContext(TemporaryDirectory())
        self.enterContext(override_settings(CHAT_IMAGE_ROOT=Path(self.folder)/'private',MEDIA_ROOT=Path(self.folder)/'media'))
        self.conversation=start_conversation(self.product.pk,self.buyer)
        self.client.force_login(self.buyer)
        self.path=f'/chat/{self.conversation.pk}/'

    def upload(self,name='sample.png',size=(2400,1800),color='green',exif=False):
        image=Image.new('RGB',size,color);stream=BytesIO()
        metadata=Image.Exif();metadata[270]='private EXIF information'
        image.save(stream,format='PNG',**({'exif':metadata} if exif else {}))
        return SimpleUploadedFile(name,stream.getvalue(),content_type='image/png')

    def send(self,content='',image=None,key=None,**extra):
        data={'content':content,'client_id':key or uuid.uuid4(),**extra}
        if image:data['image']=image
        return self.client.post(self.path+'send/',data)

    def age_messages(self):
        Message.objects.update(created_at=timezone.now()-timedelta(seconds=2))

    def test_buyer_image_only_and_seller_image_caption(self):
        result=self.send(image=self.upload())
        self.assertEqual(result.status_code,200)
        message=Message.objects.get();self.assertEqual(message.kind,'IMAGE');self.assertEqual(message.content,'')
        self.assertEqual(unread_for(self.seller).count(),1);self.assertEqual(unread_for(self.buyer).count(),0)
        self.client.force_login(self.seller)
        result=self.send('近照给你',self.upload())
        self.assertEqual(result.status_code,200)
        self.assertEqual(result.json()['message']['content'],'近照给你')
        self.assertEqual(unread_for(self.buyer).count(),1)

    def test_compressed_full_thumbnail_and_no_exif(self):
        source=self.upload(exif=True)
        message=send_message(self.conversation,self.buyer,'',uuid.uuid4(),source)
        self.assertLessEqual(message.image.size,300*1024)
        self.assertLessEqual(message.thumbnail.size,90*1024)
        for field,side in ((message.image,1600),(message.thumbnail,480)):
            with Image.open(field.path) as image:
                self.assertLessEqual(max(image.size),side)
                self.assertAlmostEqual(image.width/image.height,4/3,places=2)
                self.assertFalse(image.getexif());self.assertEqual(image.format,'JPEG')
        self.assertNotIn(str(settings.MEDIA_ROOT),message.image.path)
        with self.assertRaises(ValueError):message.image.url

    def test_image_history_incremental_and_inbox_summary(self):
        message=self.send('图片说明',self.upload()).json()['message']
        page=self.client.get(self.path)
        self.assertContains(page,message['thumbnail']);self.assertContains(page,message['image'])
        self.assertContains(page,'loading="lazy"')
        self.assertContains(self.client.get('/chat/'),'[图片]')
        data=self.client.get(self.path+'updates/?after=0').json()
        self.assertEqual(data['messages'][0]['kind'],'IMAGE')
        self.assertNotIn('base64',str(data))
        self.assertEqual(self.client.get(self.path+f'updates/?after={message["id"]}').json()['messages'],[])
        self.client.logout();self.client.force_login(self.buyer)
        self.assertContains(self.client.get(self.path),message['thumbnail'])
        auditor=get_user_model().objects.create_superuser(username='image_auditor',password='test-fixture-only')
        self.client.force_login(auditor)
        admin_page=self.client.get(f'/admin/chat/message/{message["id"]}/change/')
        self.assertEqual(admin_page.status_code,200)
        self.assertContains(admin_page,'私有图片，仅会话参与者可在聊天中查看。')
        self.assertNotContains(admin_page,'href="'+message['image']+'"')

    def test_duplicate_image_nonce_same_payload_no_duplicate_files(self):
        key=uuid.uuid4()
        first=self.send('说明',self.upload(),key)
        files=list(Path(self.folder).rglob('*.jpg'))
        again=self.send('说明',self.upload(),key)
        self.assertEqual(first.status_code,200);self.assertEqual(again.status_code,200)
        self.assertEqual(first.json()['message']['id'],again.json()['message']['id'])
        self.assertEqual(Message.objects.count(),1);self.assertEqual(list(Path(self.folder).rglob('*.jpg')),files)
        self.assertEqual(self.send('说明',self.upload(color='blue'),key).status_code,409)

    def test_invalid_files_and_size_pixels_dimensions(self):
        values=[SimpleUploadedFile('x.svg',b'<svg/>'),SimpleUploadedFile('x.png',b'broken'),
                self.upload(name='fake.jpg'),SimpleUploadedFile('big.png',b'x'*(5*1024*1024+1)),
                self.upload(size=(5000,4500)),self.upload(size=(8193,1))]
        for value in values:
            with self.subTest(value=value.name):self.assertEqual(self.send(image=value).status_code,400)
        self.assertFalse(Message.objects.exists());self.assertEqual(list(Path(self.folder).rglob('*.jpg')),[])

    def test_privacy_membership_variant_and_public_media_cannot_bypass(self):
        result=self.send(image=self.upload());message=Message.objects.get();url=result.json()['message']['image']
        self.assertEqual(self.client.get(url).status_code,200)
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(url).status_code,404)
        self.assertEqual(self.send(image=self.upload()).status_code,404)
        self.client.logout();self.assertEqual(self.client.get(url).status_code,302)
        self.client.force_login(self.buyer)
        self.assertEqual(self.client.get(url.replace('/full/','/evil/')).status_code,404)
        from config.public_views import product_image
        from django.test import RequestFactory
        from django.http import Http404
        request=RequestFactory().get('/media/'+message.image.name);request.user=self.buyer
        with self.assertRaises(Http404):product_image(request,message.image.name)
        self.assertNotIn(Path(message.image.path).resolve(),list(Path(settings.MEDIA_ROOT).rglob('*')))

    def test_image_cache_revalidates_authorization_before_304(self):
        url=self.send(image=self.upload()).json()['message']['image']
        response=self.client.get(url);etag=response['ETag']
        self.assertIn('private',response['Cache-Control']);self.assertIn('no-cache',response['Cache-Control'])
        self.assertEqual(self.client.get(url,HTTP_IF_NONE_MATCH=etag).status_code,304)
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(url,HTTP_IF_NONE_MATCH=etag).status_code,404)

    def test_image_csrf_invitation_and_sender_spoofing(self):
        client=Client(enforce_csrf_checks=True);client.force_login(self.buyer)
        self.assertEqual(client.post(self.path+'send/',{'image':self.upload(),'client_id':uuid.uuid4()}).status_code,403)
        result=self.send(image=self.upload(),sender_id=self.other.pk,kind='PRICE_CHANGE',old_price=1,new_price=2)
        self.assertEqual(result.status_code,200);self.assertEqual(Message.objects.get().sender_id,self.buyer.pk)
        self.assertEqual(Message.objects.get().kind,'IMAGE')
        with override_settings(MIDDLEWARE=['config.public_middleware.DemoAccessMiddleware',*settings.MIDDLEWARE],
            DEMO_ACCESS_USER='demo',DEMO_ACCESS_PASSWORD='test-invitation-only'):
            self.assertEqual(Client().get(result.json()['message']['image'],secure=True).status_code,401)

    def test_storage_or_database_failure_cleans_new_files(self):
        save=PrivateChatStorage.save;counter=0
        def fail_second(storage,*args,**kwargs):
            nonlocal counter
            counter+=1
            if counter==2:raise OSError('storage failed')
            return save(storage,*args,**kwargs)
        with patch.object(PrivateChatStorage,'save',fail_second):
            self.assertEqual(self.send(image=self.upload()).status_code,503)
        self.assertEqual(list(Path(self.folder).rglob('*.jpg')),[])
        with patch.object(Message,'save',side_effect=RuntimeError('DB failure')),self.assertRaises(RuntimeError):
            send_message(self.conversation,self.buyer,'',uuid.uuid4(),self.upload())
        self.assertFalse(Message.objects.exists());self.assertEqual(list(Path(self.folder).rglob('*.jpg')),[])

    def test_image_rate_limit_does_not_create_orphan(self):
        self.assertEqual(self.send(image=self.upload()).status_code,200)
        count=len(list(Path(self.folder).rglob('*.jpg')))
        self.assertEqual(self.send(image=self.upload()).status_code,429)
        self.assertEqual(len(list(Path(self.folder).rglob('*.jpg'))),count)

    def test_multiple_files_rejected(self):
        self.assertEqual(self.client.post(self.path+'send/',{'client_id':uuid.uuid4(),'image':[self.upload(),self.upload()]}).status_code,400)
        self.assertFalse(Message.objects.exists())

    def test_price_decrease_increase_multiple_conversations_and_unread(self):
        other=start_conversation(self.product.pk,self.other)
        unrelated=Product.objects.create(seller=self.seller,title='别的商品',price=10,campus='校区',description='测试')
        unrelated_chat=start_conversation(unrelated.pk,self.buyer)
        change_price(self.product.pk,self.seller,Decimal('49'))
        self.assertEqual(Message.objects.count(),2)
        first=Message.objects.filter(conversation=self.conversation).get()
        self.assertEqual((first.old_price,first.new_price,first.kind),(Decimal('59'),Decimal('49'),'PRICE_CHANGE'))
        self.assertEqual(unread_for(self.seller).count(),0);self.assertEqual(unread_for(self.buyer).count(),1)
        self.assertEqual(unread_for(self.other).count(),1)
        self.assertFalse(Message.objects.filter(conversation=unrelated_chat).exists())
        change_price(self.product.pk,self.seller,Decimal('65'))
        first.refresh_from_db();self.assertEqual((first.old_price,first.new_price),(Decimal('59'),Decimal('49')))
        page=self.client.get(self.path)
        self.assertContains(page,'商品已降价');self.assertContains(page,'商品价格上涨')
        self.assertContains(page,'<del>原价 ¥59.00</del>',html=True)
        self.assertContains(self.client.get('/chat/'),'[价格变动]')
        self.assertEqual(Conversation.objects.count(),3)

    def test_same_price_repeated_request_no_notification(self):
        change_price(self.product.pk,self.seller,Decimal('59'))
        self.assertFalse(Message.objects.exists())
        change_price(self.product.pk,self.seller,Decimal('49'))
        change_price(self.product.pk,self.seller,Decimal('49'))
        self.assertEqual(Message.objects.count(),1)

    def test_illegal_state_or_user_no_notification(self):
        self.client.force_login(self.other)
        self.assertEqual(self.client.post(f'/products/{self.product.pk}/price/',{'price':'49'}).status_code,404)
        self.client.force_login(self.seller)
        self.assertEqual(self.client.post(f'/products/{self.product.pk}/price/',{'price':'0'}).status_code,200)
        for status in ('RESERVED','SOLD','OFF_SHELF'):
            Product.objects.filter(pk=self.product.pk).update(status=status)
            self.assertEqual(self.client.post(f'/products/{self.product.pk}/price/',{'price':'49'}).status_code,409)
        self.assertFalse(Message.objects.exists())

    def test_active_order_blocks_notifications_and_keeps_snapshot(self):
        order=Order.objects.create(product=self.product,buyer=self.buyer,total_price=59,
            meetup_time=timezone.now()+timedelta(days=1),meetup_location='旧订单')
        with self.assertRaises(ValueError):change_price(self.product.pk,self.seller,Decimal('49'))
        order.refresh_from_db();self.assertEqual(order.total_price,Decimal('59'));self.assertFalse(Message.objects.exists())

    def test_both_edit_routes_notify_but_text_or_image_only_edit_does_not(self):
        self.client.force_login(self.seller)
        data={'title':'蓝牙耳机','price':'49','description':'九成新','category':'DIGITAL','campus':'校区'}
        self.assertEqual(self.client.post(f'/products/{self.product.pk}/edit/',data).status_code,302)
        self.assertEqual(Message.objects.count(),1)
        data['image']=self.upload()
        self.assertEqual(self.client.post(f'/products/{self.product.pk}/edit/',data).status_code,302)
        self.assertEqual(Message.objects.count(),1)
        self.assertEqual(self.client.post(f'/products/{self.product.pk}/price/',{'price':'45'}).status_code,302)
        self.assertEqual(Message.objects.count(),2)

    def test_notification_failure_rolls_back_price_and_any_event(self):
        from .services import notify_price_change
        def fail_after(*args):
            notify_price_change(*args)
            raise RuntimeError('event failure')
        with patch('chat.services.notify_price_change',side_effect=fail_after),self.assertRaises(RuntimeError):
            change_price(self.product.pk,self.seller,Decimal('49'))
        self.product.refresh_from_db();self.assertEqual(self.product.price,Decimal('59'))
        self.assertFalse(Message.objects.exists())
        with self.assertRaises(RuntimeError),transaction.atomic():
            change_price(self.product.pk,self.seller,Decimal('49'))
            raise RuntimeError('outer transaction rolled back')
        self.product.refresh_from_db();self.assertEqual(self.product.price,Decimal('59'));self.assertFalse(Message.objects.exists())

    def test_users_cannot_forge_system_message(self):
        response=self.send('伪造通知',kind='PRICE_CHANGE',old_price='59',new_price='1',price_event=uuid.uuid4())
        self.assertEqual(response.status_code,200)
        message=Message.objects.get();self.assertEqual(message.kind,'TEXT');self.assertIsNone(message.old_price)
        self.product.refresh_from_db();self.assertEqual(self.product.price,Decimal('59'))

    def test_notification_incremental_current_product_link_and_read(self):
        change_price(self.product.pk,self.seller,Decimal('49'))
        message=Message.objects.get()
        data=self.client.get(self.path+'updates/?after=0').json()
        self.assertEqual(data['product']['price'],'49.00')
        self.assertEqual(data['messages'][0]['product_url'],f'/products/{self.product.pk}/')
        self.assertEqual(data['messages'][0]['new_price'],'49.00')
        self.assertEqual(self.client.post(self.path+'read/',{'through':message.pk}).json()['unread'],0)
        change_price(self.product.pk,self.seller,Decimal('60'))
        message.refresh_from_db();self.assertEqual(message.new_price,Decimal('49'))
        self.assertFalse(Order.objects.exists())

    def test_formats_and_path_traversal_name_are_normalized_to_random_jpeg(self):
        for format,suffix in (('JPEG','.jpg'),('WEBP','.webp')):
            stream=BytesIO();Image.new('RGB',(200,100),'orange').save(stream,format=format)
            upload=SimpleUploadedFile('../../escape'+suffix,stream.getvalue(),content_type='application/octet-stream')
            message=send_message(self.conversation,self.buyer,'',uuid.uuid4(),upload)
            self.assertTrue(Path(message.image.path).is_relative_to(Path(settings.CHAT_IMAGE_ROOT)))
            self.assertNotIn('escape',message.image.name)
            self.age_messages()

    def test_seed_never_generates_price_notifications(self):
        from qa_tests.seed_demo import seed_demo
        for username in ('seller_demo','buyer_demo','buyer_test'):
            get_user_model().objects.create_user(username=username)
        with patch('qa_tests.seed_demo.ensure_local_database'),redirect_stdout(StringIO()):seed_demo()
        self.assertFalse(Message.objects.exists())
