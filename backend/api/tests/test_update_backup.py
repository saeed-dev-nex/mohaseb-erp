"""Pre-update backup / restore commands: the updater's safety net.

The round-trip runs against a throwaway SQLite file (the commands
only read settings.DATABASES + BASE_DIR), proving a backup taken
before an update restores the database byte-content afterwards.
"""

import json
import sqlite3
import tempfile
from io import StringIO
from pathlib import Path

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, override_settings


class UpdateBackupRestoreTests(SimpleTestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.base_dir = root / 'backend'
        self.base_dir.mkdir()
        self.db_file = self.base_dir / 'db.sqlite3'
        self._write_db('original')
        self.databases = {
            'default': {
                'ENGINE': 'django.db.backends.sqlite3',
                'NAME': str(self.db_file),
            },
        }

    def _write_db(self, marker):
        if self.db_file.exists():
            self.db_file.unlink()
        connection = sqlite3.connect(self.db_file)
        connection.execute('CREATE TABLE note (body TEXT)')
        connection.execute('INSERT INTO note VALUES (?)', (marker,))
        connection.commit()
        connection.close()

    def _read_marker(self):
        connection = sqlite3.connect(self.db_file)
        row = connection.execute('SELECT body FROM note').fetchone()
        connection.close()
        return row[0]

    def test_backup_then_restore_roundtrip(self):
        with override_settings(DATABASES=self.databases, BASE_DIR=self.base_dir):
            out = StringIO()
            call_command('update_backup', stdout=out)
            backup_dir = Path(out.getvalue().strip().splitlines()[-1])
            self.assertTrue((backup_dir / 'database.sqlite3').is_file())
            manifest = json.loads(
                (backup_dir / 'manifest.json').read_text(encoding='utf-8')
            )
            self.assertIn('sqlite3', manifest['engine'])
            # The "update" wrecks the database…
            self._write_db('after-update')
            self.assertEqual(self._read_marker(), 'after-update')
            # …and the rollback restore brings the original back.
            call_command('update_restore', str(backup_dir), stdout=StringIO())
        self.assertEqual(self._read_marker(), 'original')

    def test_backup_without_a_database_file_fails_loudly(self):
        self.db_file.unlink()
        with override_settings(DATABASES=self.databases, BASE_DIR=self.base_dir):
            with self.assertRaises(CommandError):
                call_command('update_backup', stdout=StringIO())
