"""Read-only source SQLite snapshot, isolated upgrade/seed/rollback rehearsal.

Run with an explicitly named --source public database and --media directory.
Only a temporary directory is written. Original product changes allowed in the
copy are restricted to filling an empty image on a recognized demo product.
"""
import argparse
from contextlib import ExitStack, closing, redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import secrets
import shutil
import sqlite3
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

PROJECT=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(PROJECT))


def snapshot(db):
    with closing(sqlite3.connect(db)) as sql:
        assert sql.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
        tables=('auth_user','market_product','orders_order','chat_conversation','chat_message')
        # Compare original deployed columns even after additive chat fields appear.
        original_chat='id,content,client_id,created_at,read_at,conversation_id,sender_id'
        return {table:list(sql.execute(f'SELECT {original_chat if table=="chat_message" else "*"} FROM {table} ORDER BY id')) for table in tables}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',type=Path,required=True)
    parser.add_argument('--media',type=Path,required=True)
    args=parser.parse_args()
    assert args.source.is_file() and args.media.is_dir()
    os.environ['DJANGO_SETTINGS_MODULE']='config.public_settings'
    os.environ['QINGLINJI_PUBLIC_ORIGIN']='https://rehearsal.example.test'
    os.environ['QINGLINJI_PUBLIC_SECRET']=secrets.token_urlsafe(64)
    os.environ['QINGLINJI_DEMO_PASSWORD']=secrets.token_urlsafe(24)
    with TemporaryDirectory(prefix='qinglinji_final_rehearsal_') as folder, ExitStack() as cleanup:
        root=Path(folder);private=root/'handoff_local/public_demo';private.mkdir(parents=True)
        db=private/'db.sqlite3'
        with closing(sqlite3.connect(args.source.resolve().as_uri()+'?mode=ro',uri=True)) as source,closing(sqlite3.connect(db)) as target:
            source.backup(target)
        shutil.copytree(args.media,private/'media')
        shutil.copytree(PROJECT/'demo_assets',root/'demo_assets')
        from django.conf import settings
        settings.BASE_DIR=root
        settings.DATABASES['default']['NAME']=str(db)
        settings.MEDIA_ROOT=private/'media';settings.STATIC_ROOT=private/'static'
        import django;django.setup()
        from django.core.management import call_command
        from django.db import connection
        cleanup.callback(connection.close)
        from django.db.migrations.executor import MigrationExecutor
        from market.models import Product
        from qa_tests.seed_demo import seed_demo
        before=snapshot(db)
        executor=MigrationExecutor(connection)
        plan=[(m.app_label,m.name,backwards) for m,backwards in executor.migration_plan(executor.loader.graph.leaf_nodes())]
        self_expected={('market','0002_demoproduct',False),('chat','0002_message_image_message_image_digest_message_kind_and_more',False)}
        assert set(plan)==self_expected,plan
        call_command('migrate',interactive=False,verbosity=0)
        assert snapshot(db)==before
        original_images={p.pk:p.image.name for p in Product.objects.all()}
        with patch('qa_tests.seed_demo.getpass',side_effect=AssertionError('Do not change existing passwords')),redirect_stdout(StringIO()):
            first=seed_demo(public=True)
        after=snapshot(db)
        for table in ('auth_user','orders_order','chat_conversation','chat_message'):
            assert after[table]==before[table],table
        with closing(sqlite3.connect(db)) as sql:
            image_column=[row[1] for row in sql.execute('PRAGMA table_info(market_product)')].index('image')
        indexed={row[0]:row for row in after['market_product']}
        for old in before['market_product']:
            new=indexed[old[0]]
            assert old[:image_column]+old[image_column+1:]==new[:image_column]+new[image_column+1:]
            if original_images[old[0]]:assert old[image_column]==new[image_column]
        files=sorted(str(p.relative_to(settings.MEDIA_ROOT)) for p in settings.MEDIA_ROOT.rglob('*') if p.is_file())
        with patch('qa_tests.seed_demo.getpass',side_effect=AssertionError('Do not reset')),redirect_stdout(StringIO()):
            again=seed_demo(public=True)
        assert snapshot(db)==after
        assert files==sorted(str(p.relative_to(settings.MEDIA_ROOT)) for p in settings.MEDIA_ROOT.rglob('*') if p.is_file())
        assert again['created_products']==again['written_images']==again['created_users']==0
        # Reverse only the new registry table; keep product/order/chat tables.
        MigrationExecutor(connection).migrate([('market','0001_initial')])
        assert snapshot(db)==after
        MigrationExecutor(connection).migrate([('market','0002_demoproduct')])
        with patch('qa_tests.seed_demo.getpass',side_effect=AssertionError('Do not reset')),redirect_stdout(StringIO()):
            restored=seed_demo(public=True)
        assert snapshot(db)==after
        call_command('collectstatic',interactive=False,verbosity=0)
        call_command('check',deploy=True,fail_level='ERROR')
        print(json.dumps({'pending_plan':plan,'before_counts':{k:len(v) for k,v in before.items()},
            'after_counts':{k:len(v) for k,v in after.items()},'first_seed':first,'second_seed':again,
            'rollback_forward_seed':restored,'preserved_original_rows':True,'repeat_no_new_files':True,
            'live_source_open_mode':'read-only','static_build':True},ensure_ascii=False,indent=2))
        connection.close()


if __name__=='__main__':main()
