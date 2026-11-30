"""Version consistency guard: the repo-root ``VERSION`` file is the single
source of truth; ``frontend/package.json`` and the lockfile's app entries
must match it (they drifted once before — package.json said 3.0.1 while
VERSION said 0.1.0).
"""

import json
from pathlib import Path

from django.test import SimpleTestCase

REPO_ROOT = Path(__file__).resolve().parents[3]


class VersionConsistencyTests(SimpleTestCase):
    def test_frontend_versions_match_version_file(self):
        version = (REPO_ROOT / 'VERSION').read_text(encoding='utf-8').strip()
        self.assertTrue(version)

        package = json.loads((REPO_ROOT / 'frontend' / 'package.json').read_text(encoding='utf-8'))
        self.assertEqual(package['version'], version)

        lock = json.loads((REPO_ROOT / 'frontend' / 'package-lock.json').read_text(encoding='utf-8'))
        self.assertEqual(lock['version'], version)
        self.assertEqual(lock['packages']['']['version'], version)
