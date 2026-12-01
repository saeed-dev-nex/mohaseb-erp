"""Restore a pre-update database backup (updater rollback use).

    python manage.py update_restore <backup_dir>

Replays the physical backup created by ``update_backup`` — the
updater calls this while rolling back a failed update, with the
server stopped. Restoring puts the database back at the exact
pre-update state, including the pre-update migration state.
"""

import json
import shutil
import subprocess
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from .update_backup import _pg_args, _pg_env, _pg_tool


class Command(BaseCommand):
    help = 'Restore a backup made by update_backup (updater rollback use).'

    def add_arguments(self, parser):
        parser.add_argument('backup_dir', help='Directory created by update_backup.')

    def handle(self, *args, **options):
        backup_dir = Path(options['backup_dir'])
        manifest_path = backup_dir / 'manifest.json'
        if not manifest_path.is_file():
            raise CommandError(f'Not an update backup directory: {backup_dir}')
        manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
        engine = manifest.get('engine', '')
        config = settings.DATABASES['default']
        if engine.endswith('sqlite3'):
            target = Path(config['NAME'])
            source = backup_dir / 'database.sqlite3'
            if not source.is_file():
                raise CommandError('Backup database.sqlite3 is missing.')
            for suffix in ('-wal', '-shm'):
                stale = Path(str(target) + suffix)
                if stale.exists():
                    stale.unlink()
            shutil.copy2(source, target)
            for suffix in ('-wal', '-shm'):
                sibling = backup_dir / ('database.sqlite3' + suffix)
                if sibling.is_file():
                    shutil.copy2(sibling, Path(str(target) + suffix))
        elif engine.endswith('postgresql'):
            psql = _pg_tool('psql')
            if not psql:
                raise CommandError('psql پیدا نشد؛ بازگردانی بک‌آپ ممکن نیست.')
            dump_file = backup_dir / 'database.sql'
            if not dump_file.is_file():
                raise CommandError('Backup database.sql is missing.')
            completed = subprocess.run(
                [
                    psql, '-v', 'ON_ERROR_STOP=1', '-f', str(dump_file),
                    *_pg_args(config),
                ],
                capture_output=True, text=True, encoding='utf-8',
                errors='replace', env=_pg_env(config), timeout=1800,
            )
            if completed.returncode != 0:
                raise CommandError(
                    f'psql restore failed: {(completed.stderr or "")[:300]}'
                )
        else:
            raise CommandError(f'Unsupported database engine in backup manifest: {engine}')
        self.stdout.write('OK')
