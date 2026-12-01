"""Physical pre-update database backup (used by the in-app updater).

    python manage.py update_backup

Creates ``<repo>/backups/pre-update-<timestamp>/`` holding a physical
copy of the database the updater can restore verbatim if an update
fails after migrations ran:

- SQLite: a straight file copy (the updater runs with the server
  stopped, so the file is consistent), including -wal/-shm siblings.
- PostgreSQL: a ``pg_dump --clean --if-exists`` plain-SQL dump, so
  ``update_restore`` can replay it over a half-migrated database.

The backup directory path is printed as the LAST stdout line; the
updater script treats any failure here as "do not start the update".
"""

import glob
import json
import os
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError


def _pg_tool(name):
    found = shutil.which(name)
    if found:
        return found
    for base in (
        os.environ.get('ProgramFiles'),
        os.environ.get('ProgramFiles(x86)'),
    ):
        if not base:
            continue
        for candidate in sorted(
            glob.glob(str(Path(base) / 'PostgreSQL' / '*' / 'bin' / f'{name}.exe')),
            reverse=True,
        ):
            return candidate
    return None


def _pg_env(config):
    env = {**os.environ}
    if config.get('PASSWORD'):
        env['PGPASSWORD'] = str(config['PASSWORD'])
    return env


def _pg_args(config):
    args = []
    if config.get('HOST'):
        args += ['-h', str(config['HOST'])]
    if config.get('PORT'):
        args += ['-p', str(config['PORT'])]
    if config.get('USER'):
        args += ['-U', str(config['USER'])]
    args += ['-d', str(config.get('NAME') or '')]
    return args


class Command(BaseCommand):
    help = 'Create the physical pre-update database backup (updater use).'

    def handle(self, *args, **options):
        config = settings.DATABASES['default']
        engine = config.get('ENGINE', '')
        root = Path(settings.BASE_DIR).parent
        stamp = datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')
        backup_dir = root / 'backups' / f'pre-update-{stamp}'
        backup_dir.mkdir(parents=True, exist_ok=False)
        manifest = {'engine': engine, 'created_at': stamp, 'files': []}
        if engine.endswith('sqlite3'):
            source = Path(config['NAME'])
            if not source.is_file():
                raise CommandError(f'SQLite database file not found: {source}')
            for suffix in ('', '-wal', '-shm'):
                sibling = Path(str(source) + suffix)
                if sibling.is_file():
                    target_name = 'database.sqlite3' + suffix
                    shutil.copy2(sibling, backup_dir / target_name)
                    manifest['files'].append(target_name)
        elif engine.endswith('postgresql'):
            pg_dump = _pg_tool('pg_dump')
            if not pg_dump:
                raise CommandError(
                    'pg_dump پیدا نشد؛ بک‌آپ پیش از آپدیت ممکن نیست و آپدیت متوقف می‌شود.'
                )
            dump_file = backup_dir / 'database.sql'
            completed = subprocess.run(
                [
                    pg_dump, '--clean', '--if-exists', '--no-owner',
                    '-f', str(dump_file), *_pg_args(config),
                ],
                capture_output=True, text=True, encoding='utf-8',
                errors='replace', env=_pg_env(config), timeout=1800,
            )
            if completed.returncode != 0:
                raise CommandError(
                    f'pg_dump failed: {(completed.stderr or "")[:300]}'
                )
            manifest['files'].append('database.sql')
        else:
            raise CommandError(f'Unsupported database engine for update backup: {engine}')
        (backup_dir / 'manifest.json').write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8',
        )
        self.stdout.write(str(backup_dir))
