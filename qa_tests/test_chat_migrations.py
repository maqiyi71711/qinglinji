from datetime import timedelta
from django.contrib.auth import get_user_model
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase
from django.utils import timezone
from market.models import Product
from orders.models import Order


class ChatMigrationTests(TransactionTestCase):
    def test_forward_backward_preserves_existing_users_products_orders(self):
        User=get_user_model()
        seller=User.objects.create_user(username='migration_seller')
        buyer=User.objects.create_user(username='migration_buyer')
        product=Product.objects.create(seller=seller,title='迁移前商品',price=59,campus='校园',description='保留')
        order=Order.objects.create(product=product,buyer=buyer,total_price=59,meetup_location='门口',meetup_time=timezone.now()+timedelta(days=1))
        expected=(User.objects.count(),Product.objects.count(),Order.objects.count(),order.total_price)
        try:
            MigrationExecutor(connection).migrate([('chat',None)])
            self.assertNotIn('chat_message',connection.introspection.table_names())
            MigrationExecutor(connection).migrate([('chat','0001_initial')])
            self.assertIn('chat_message',connection.introspection.table_names())
            self.assertIn('chat_conversation',connection.introspection.table_names())
            order.refresh_from_db()
            self.assertEqual((User.objects.count(),Product.objects.count(),Order.objects.count(),order.total_price),expected)
            historical=MigrationExecutor(connection).loader.project_state([('chat','0001_initial')]).apps
            Conversation=historical.get_model('chat','Conversation');Message=historical.get_model('chat','Message')
            conversation=Conversation.objects.create(product_id=product.pk,buyer_id=buyer.pk,seller_id=seller.pk)
            Message.objects.create(conversation=conversation,sender_id=buyer.pk,content='迁移后消息')
            MigrationExecutor(connection).migrate([('chat',None)])
            order.refresh_from_db()
            self.assertEqual((User.objects.count(),Product.objects.count(),Order.objects.count(),order.total_price),expected)
        finally:
            executor=MigrationExecutor(connection)
            executor.migrate(executor.loader.graph.leaf_nodes())
