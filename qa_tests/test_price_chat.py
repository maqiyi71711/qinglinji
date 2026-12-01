from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal
from threading import Barrier
from unittest.mock import patch
import uuid
from django.contrib.auth import get_user_model
from django.db import OperationalError, connections
from django.test import Client, TestCase, TransactionTestCase
from django.utils import timezone
from chat.models import Conversation, Message
from chat.services import start_conversation
from market.models import Product
from market.views_price import change_price
from orders.models import Order
from orders.quotes import price_quote
from orders.services import reserve, TradeConflict


class PriceChatTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User=get_user_model()
        cls.seller=User.objects.create_user(username='price_seller')
        cls.buyer=User.objects.create_user(username='price_buyer')
        cls.third=User.objects.create_user(username='price_third')
        cls.product=Product.objects.create(seller=cls.seller,title='蓝牙耳机',price=59,campus='校园',description='九成新')

    def setUp(self):
        self.client.force_login(self.seller)
        self.url=f'/products/{self.product.pk}/price/'

    def booking(self, token=None):
        return {'meetup_location':'图书馆门口','meetup_time':timezone.localtime(timezone.now()+timedelta(days=1)).strftime('%Y-%m-%dT%H:%M'),
                'remark':'','price_quote':token or price_quote(self.product)}

    def test_owner_price_form_post_and_cancel_link(self):
        response=self.client.get(self.url)
        self.assertContains(response,'当前价格');self.assertContains(response,'取消')
        self.product.refresh_from_db();self.assertEqual(self.product.price,Decimal('59'))
        self.assertEqual(self.client.post(self.url,{'price':'49.00'}).status_code,302)
        self.product.refresh_from_db();self.assertEqual(self.product.price,Decimal('49'))
        self.assertContains(self.client.get(f'/products/{self.product.pk}/'),'修改价格')
        self.assertContains(self.client.get('/products/mine/'),'修改价格')

    def test_nonowner_and_anonymous_cannot_change(self):
        self.client.force_login(self.buyer)
        self.assertEqual(self.client.get(self.url).status_code,404)
        self.assertEqual(self.client.post(self.url,{'price':49}).status_code,404)
        self.assertNotContains(self.client.get(f'/products/{self.product.pk}/'),'修改价格')
        self.client.logout();self.assertEqual(self.client.post(self.url,{'price':49}).status_code,302)

    def test_price_validation_and_csrf(self):
        for value in ('-1','0','','NaN','abc','1.001','100000000.00'):
            response=self.client.post(self.url,{'price':value})
            self.assertIn('price',response.context['form'].errors)
        client=Client(enforce_csrf_checks=True);client.force_login(self.seller)
        self.assertEqual(client.post(self.url,{'price':49}).status_code,403)
        self.assertEqual(self.client.put(self.url).status_code,405)

    def test_only_on_sale_without_active_orders(self):
        for state in ('RESERVED','SOLD','OFF_SHELF'):
            Product.objects.filter(pk=self.product.pk).update(status=state)
            self.assertEqual(self.client.post(self.url,{'price':49}).status_code,409)
        Product.objects.filter(pk=self.product.pk).update(status='ON_SALE')
        order=Order.objects.create(product=self.product,buyer=self.buyer,total_price=59,meetup_location='门口',meetup_time=timezone.now())
        for state in ('PENDING','CONFIRMED'):
            Order.objects.filter(pk=order.pk).update(status=state)
            self.assertEqual(self.client.post(self.url,{'price':49}).status_code,409)

    def test_full_editor_cannot_bypass_off_shelf_or_active_order_price_rule(self):
        data={'title':'蓝牙耳机','price':'49','description':'九成新','category':'OTHER','campus':'校园'}
        Product.objects.filter(pk=self.product.pk).update(status='OFF_SHELF')
        self.assertEqual(self.client.post(f'/products/{self.product.pk}/edit/',data).status_code,409)
        Product.objects.filter(pk=self.product.pk).update(status='ON_SALE')
        Order.objects.create(product=self.product,buyer=self.buyer,total_price=59,meetup_location='门口',meetup_time=timezone.now())
        self.assertEqual(self.client.post(f'/products/{self.product.pk}/edit/',data).status_code,409)

    def test_missing_forged_and_old_quote_rejected_then_reconfirm(self):
        self.client.force_login(self.buyer);url=f'/orders/create/{self.product.pk}/';old=price_quote(self.product)
        Product.objects.filter(pk=self.product.pk).update(price=49)
        for token in ('','forged',old):
            data=self.booking(old);data['price_quote']=token
            self.assertEqual(self.client.post(url,data).status_code,409)
        self.assertFalse(Order.objects.exists())
        response=self.client.get(url);new=response.context['price_quote']
        self.assertEqual(self.client.post(url,self.booking(new)).status_code,302)
        self.assertEqual(Order.objects.get().total_price,Decimal('49'))

    def test_cancel_then_change_price_history_snapshot_is_preserved(self):
        self.client.force_login(self.buyer);url=f'/orders/create/{self.product.pk}/'
        self.assertEqual(self.client.post(url,self.booking()).status_code,302)
        old=Order.objects.get();self.client.post(f'/orders/{old.pk}/cancel/')
        self.client.force_login(self.seller)
        self.assertEqual(self.client.post(self.url,{'price':'49'}).status_code,302)
        old.refresh_from_db();self.assertEqual(old.total_price,Decimal('59'))
        self.product.refresh_from_db();self.client.force_login(self.buyer)
        self.assertEqual(self.client.post(url,self.booking()).status_code,302)
        self.assertEqual(Order.objects.exclude(pk=old.pk).get().total_price,Decimal('49'))

    def test_price_change_and_reservation_claim_conflict_rolls_back(self):
        self.client.force_login(self.buyer)
        actual=reserve
        def edited_before_claim(product_id,buyer,data):
            change_price(product_id,self.seller,Decimal('49'))
            return actual(product_id,buyer,data)
        with patch('orders.views.reserve',side_effect=edited_before_claim):
            response=self.client.post(f'/orders/create/{self.product.pk}/',self.booking())
        self.assertEqual(response.status_code,409);self.assertFalse(Order.objects.exists())
        self.product.refresh_from_db();self.assertEqual((self.product.price,self.product.status),(Decimal('49'),'ON_SALE'))

    def test_completed_history_amount_is_never_rewritten(self):
        historical=Order.objects.create(product=self.product,buyer=self.buyer,total_price=Decimal('39.50'),
            status='COMPLETED',meetup_location='门口',meetup_time=timezone.now())
        self.assertEqual(self.client.post(self.url,{'price':'49'}).status_code,302)
        historical.refresh_from_db();self.assertEqual(historical.total_price,Decimal('39.50'))

    def test_quote_for_another_product_or_expired_is_rejected(self):
        from django.core import signing
        from orders.quotes import SALT
        self.client.force_login(self.buyer)
        other=Product.objects.create(seller=self.seller,title='另一商品',price=59,campus='校园',description='测试')
        wrong=price_quote(other)
        with patch('django.core.signing.time.time',return_value=timezone.now().timestamp()-3601):
            expired=signing.dumps({'product':self.product.pk,'price':'59.00'},salt=SALT)
        for token in (wrong,expired):
            self.assertEqual(self.client.post(f'/orders/create/{self.product.pk}/',self.booking(token)).status_code,409)
        self.assertFalse(Order.objects.exists())

    def test_price_sync_mine_and_chat_product_card(self):
        conversation=start_conversation(self.product.pk,self.buyer)
        self.client.post(self.url,{'price':'49'})
        self.assertIn('49.00',self.client.get('/sync/mine/').json()['html'])
        self.client.force_login(self.buyer)
        self.assertEqual(self.client.get(f'/chat/{conversation.pk}/updates/').json()['product']['price'],'49.00')
        self.assertIn('49.00',self.client.get('/sync/products/').json()['html'])

    def test_three_session_chat_negotiate_price_and_complete(self):
        seller,buyer,third=Client(),Client(),Client()
        seller.force_login(self.seller);buyer.force_login(self.buyer);third.force_login(self.third)
        response=buyer.post(f'/chat/start/{self.product.pk}/');self.assertEqual(response.status_code,302)
        conversation=Conversation.objects.get()
        message=buyer.post(f'/chat/{conversation.pk}/send/',{'content':'49元可以吗','client_id':uuid.uuid4()})
        self.assertEqual(message.status_code,200)
        self.assertContains(seller.get('/chat/'),'1 条未读')
        self.assertEqual(third.get(f'/chat/{conversation.pk}/updates/').status_code,404)
        self.assertEqual(seller.post(self.url,{'price':'49'}).status_code,302)
        page=buyer.get(f'/orders/create/{self.product.pk}/')
        self.assertEqual(buyer.post(f'/orders/create/{self.product.pk}/',self.booking(page.context['price_quote'])).status_code,302)
        order=Order.objects.get()
        self.assertEqual(seller.post(f'/orders/{order.pk}/confirm/').status_code,302)
        self.assertEqual(buyer.post(f'/orders/{order.pk}/complete/').status_code,302)
        order.refresh_from_db();self.product.refresh_from_db()
        self.assertEqual((order.total_price,order.status,self.product.status),(Decimal('49'),'COMPLETED','SOLD'))
        self.assertContains(buyer.get(f'/chat/{conversation.pk}/'),'49元可以吗')
        self.assertEqual(Message.objects.filter(kind='TEXT').count(),1)
        self.assertEqual(Message.objects.filter(kind='PRICE_CHANGE',old_price=59,new_price=49).count(),1)
        self.assertEqual(Message.objects.count(),2)


class PriceReservationCompetitionTests(TransactionTestCase):
    def test_two_connections_change_price_and_book(self):
        User=get_user_model();seller=User.objects.create_user(username='price_race_seller');buyer=User.objects.create_user(username='price_race_buyer')
        product=Product.objects.create(seller=seller,title='竞争改价',price=59,campus='校园',description='测试')
        barrier=Barrier(2)
        data={'meetup_location':'门口','meetup_time':timezone.now()+timedelta(days=1),'remark':'','_expected_price':Decimal('59')}
        def worker(action):
            try:
                barrier.wait(timeout=10)
                try:
                    if action=='price':change_price(product.pk,seller,Decimal('49'))
                    else:reserve(product.pk,buyer,data)
                    return action
                except (ValueError,TradeConflict):return 'conflict'
                except OperationalError as exc:
                    if 'locked' not in str(exc).lower():raise
                    return 'locked'
            finally:connections.close_all()
        with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(worker,('price','book')))
        product.refresh_from_db();orders=list(Order.objects.all())
        self.assertTrue('price' in results or 'book' in results,results)
        if orders:
            self.assertEqual(len(orders),1);self.assertEqual(product.status,'RESERVED')
            self.assertEqual(product.price,orders[0].total_price);self.assertEqual(product.price,Decimal('59'))
        else:self.assertEqual((product.price,product.status),(Decimal('49'),'ON_SALE'))
