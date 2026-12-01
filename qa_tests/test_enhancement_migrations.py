from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier

from django.contrib.auth import get_user_model
from django.db import connection, connections, OperationalError
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase
from market.models import Product
from market.views_price import change_price
from chat.models import Conversation, Message
from chat.services import start_conversation


class EnhancementMigrationTests(TransactionTestCase):
    def test_legacy_text_upgrade_and_schema_rollback_preserve_original_data(self):
        User=get_user_model();seller=User.objects.create_user(username='upgrade_seller');buyer=User.objects.create_user(username='upgrade_buyer')
        product=Product.objects.create(seller=seller,title='旧商品',price=59,campus='校区',description='原记录')
        try:
            MigrationExecutor(connection).migrate([('chat','0001_initial')])
            apps=MigrationExecutor(connection).loader.project_state([('chat','0001_initial')]).apps
            old_chat=apps.get_model('chat','Conversation').objects.create(product_id=product.pk,buyer_id=buyer.pk,seller_id=seller.pk)
            old=apps.get_model('chat','Message').objects.create(conversation_id=old_chat.pk,sender_id=buyer.pk,content='旧文字历史')
            executor=MigrationExecutor(connection);executor.migrate(executor.loader.graph.leaf_nodes())
            message=Message.objects.get(pk=old.pk)
            self.assertEqual((message.kind,message.content,message.sender_id),('TEXT','旧文字历史',buyer.pk))
            self.assertFalse(message.image);self.assertIsNone(message.new_price)
            MigrationExecutor(connection).migrate([('chat','0001_initial')])
            self.assertEqual(apps.get_model('chat','Message').objects.get(pk=old.pk).content,'旧文字历史')
            self.assertEqual(User.objects.count(),2);self.assertEqual(Product.objects.count(),1)
        finally:
            executor=MigrationExecutor(connection);executor.migrate(executor.loader.graph.leaf_nodes())


class NotificationCompetitionTests(TransactionTestCase):
    def test_concurrent_same_target_price_creates_one_event_per_conversation(self):
        User=get_user_model();seller=User.objects.create_user(username='notify_race_seller');buyer=User.objects.create_user(username='notify_race_buyer')
        product=Product.objects.create(seller=seller,title='并发改价',price=59,campus='校区',description='测试')
        chat=start_conversation(product.pk,buyer);barrier=Barrier(2)
        def worker(_):
            try:
                barrier.wait(timeout=10)
                try:change_price(product.pk,seller,Decimal('49'));return 'ok'
                except OperationalError as exc:
                    if 'locked' not in str(exc).lower():raise
                    return 'locked'
            finally:connections.close_all()
        with ThreadPoolExecutor(max_workers=2) as pool:result=list(pool.map(worker,range(2)))
        self.assertIn('ok',result);product.refresh_from_db();self.assertEqual(product.price,Decimal('49'))
        self.assertEqual(Message.objects.filter(conversation=chat,kind='PRICE_CHANGE',old_price=59,new_price=49).count(),1)
