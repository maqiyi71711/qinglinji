from pathlib import Path
from django.core.management.base import BaseCommand, CommandError
from getpass import getpass
from qa_tests.demo_bundle import import_bundle
from qa_tests.seed_demo import ensure_local_database

class Command(BaseCommand):
    help = '安全导入随仓库分发的演示账号、在售商品和授权照片。'
    def add_arguments(self, parser):
        parser.add_argument('--bundle', default='demo_data')
    def handle(self, *args, **options):
        try:
            ensure_local_database()
            result = import_bundle(Path(options['bundle']), getpass, getpass)
        except (RuntimeError, ValueError, OSError) as error:
            raise CommandError(str(error)) from error
        self.stdout.write(self.style.SUCCESS('演示数据已导入：'+str(result)))
