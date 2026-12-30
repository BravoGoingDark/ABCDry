"""Back up the SQLite database while the site is running.

    python manage.py backup_db --to D:\\apwrs-backups --keep 14

Uses SQLite's online backup, so the copy is consistent even if somebody is
saving at that moment (a plain file copy may not be). The copy is checked
before older ones are removed. PostgreSQL installs should use pg_dump.
"""
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

PREFIX = 'apwrs-'


class Command(BaseCommand):
    help = 'Make a checked copy of the SQLite database and keep the newest ones.'

    def add_arguments(self, parser):
        parser.add_argument('--to', required=True, help='Folder that receives the copies')
        parser.add_argument('--keep', type=int, default=14, help='How many copies to keep (default 14)')

    def handle(self, *args, **options):
        db = settings.DATABASES['default']
        if 'sqlite3' not in db['ENGINE']:
            raise CommandError('backup_db only handles SQLite. Use pg_dump for PostgreSQL.')
        if options['keep'] < 1:
            raise CommandError('--keep must be at least 1.')
        source = Path(db['NAME'])
        if not source.is_file():
            raise CommandError(f'Database not found: {source}')
        folder = Path(options['to'])
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / f'{PREFIX}{datetime.now():%Y%m%d-%H%M%S-%f}.sqlite3'
        partial = target.with_suffix('.partial')
        try:
            with closing(sqlite3.connect(source, timeout=30)) as src, closing(sqlite3.connect(partial)) as dst:
                src.backup(dst)
                result = dst.execute('PRAGMA integrity_check').fetchone()[0]
            if result != 'ok':
                raise CommandError(f'The copy failed its check: {result}')
            partial.replace(target)
        finally:
            partial.unlink(missing_ok=True)
        for old in sorted(folder.glob(f'{PREFIX}*.sqlite3'), reverse=True)[options['keep']:]:
            old.unlink()
        self.stdout.write(f'Backup saved: {target}')
