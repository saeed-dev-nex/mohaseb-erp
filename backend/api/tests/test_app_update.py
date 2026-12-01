"""In-app update awareness: changelog parsing + real-git status checks."""

import json
import subprocess
import tempfile
from pathlib import Path
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase
from rest_framework.test import APIClient

from .. import app_update

User = get_user_model()

CHANGELOG_V1 = """# تغییرات

## [Unreleased]

## [3.5.0] - 2026-11-01

- قابلیت موجود
"""

CHANGELOG_V2 = """# تغییرات

## [Unreleased]

- یک تغییر در راه

## [3.6.0] - 2026-11-10

- **قابلیت مهم:** اعلان بلادرنگ درخواست ویرایش
  که ادامهٔ همان خط است
- پروفایل عملکرد کاربران

## [3.5.0] - 2026-11-01

- قابلیت موجود
"""


class ChangelogParsingTests(SimpleTestCase):
    def test_changes_since_returns_only_the_latest_update(self):
        # The update page shows ONE update's notes: the newest
        # section newer than the installed version — never the
        # whole history.
        changes = app_update.changes_since(CHANGELOG_V2, '3.5.0')
        versions = [section['version'] for section in changes]
        self.assertEqual(versions, ['Unreleased'])
        self.assertEqual(changes[0]['items'], ['یک تغییر در راه'])

    def test_changes_since_skips_empty_unreleased(self):
        v1_changes = app_update.changes_since(CHANGELOG_V1, '3.4.0')
        self.assertEqual([s['version'] for s in v1_changes], ['3.5.0'])
        self.assertEqual(v1_changes[0]['items'], ['قابلیت موجود'])

    def test_changes_items_fold_continuations_and_strip_emphasis(self):
        changelog = (
            "# تغییرات\n\n## [Unreleased]\n\n## [3.6.0] - 2026-11-10\n\n"
            "- **قابلیت مهم:** اعلان بلادرنگ درخواست ویرایش\n"
            "  که ادامهٔ همان خط است\n"
            "- پروفایل عملکرد کاربران\n"
        )
        changes = app_update.changes_since(changelog, '3.5.0')
        self.assertEqual([s['version'] for s in changes], ['3.6.0'])
        items = changes[0]['items']
        self.assertEqual(len(items), 2)
        self.assertNotIn('**', items[0])
        self.assertIn('ادامهٔ همان خط', items[0])

    def test_changes_since_up_to_date(self):
        self.assertEqual(app_update.changes_since(CHANGELOG_V2, '3.6.0'), [
            {'version': 'Unreleased', 'items': ['یک تغییر در راه']},
        ])


def _git(cwd, *args):
    subprocess.run(
        ['git', '-C', str(cwd), *args],
        check=True, capture_output=True, text=True,
        env={
            'PATH': '/usr/bin:/bin:/usr/local/bin',
            'HOME': str(cwd),
            'GIT_AUTHOR_NAME': 'Test', 'GIT_AUTHOR_EMAIL': 't@example.com',
            'GIT_COMMITTER_NAME': 'Test', 'GIT_COMMITTER_EMAIL': 't@example.com',
        },
    )


class GitUpdateStatusTests(TestCase):
    """Release-channel status against a real git remote.

    The publisher ships 3.5.0, then 3.6.0 TAGGED as v3.6.0, then one
    more main commit with NO tag — the install must be offered
    exactly the tagged release, never the branch tip.
    """

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.remote = base / 'remote.git'
        self.remote.mkdir()
        _git(self.remote, 'init', '--bare', '-b', 'main')
        publisher = base / 'publisher'
        publisher.mkdir()
        _git(publisher, 'clone', str(self.remote), '.')
        (publisher / 'VERSION').write_text('3.5.0\n', encoding='utf-8')
        (publisher / 'CHANGELOG.md').write_text(CHANGELOG_V1, encoding='utf-8')
        _git(publisher, 'add', '-A')
        _git(publisher, 'commit', '-m', 'v3.5.0')
        _git(publisher, 'push', 'origin', 'main')
        self.install = base / 'install'
        _git(base, 'clone', '-b', 'main', str(self.remote), 'install')
        # The publisher ships 3.6.0 as a tagged release.
        (publisher / 'VERSION').write_text('3.6.0\n', encoding='utf-8')
        (publisher / 'CHANGELOG.md').write_text(CHANGELOG_V2, encoding='utf-8')
        _git(publisher, 'add', '-A')
        _git(publisher, 'commit', '-m', 'v3.6.0')
        _git(publisher, 'tag', 'v3.6.0')
        _git(publisher, 'push', 'origin', 'main')
        _git(publisher, 'push', 'origin', 'v3.6.0')
        self.release_sha = subprocess.run(
            ['git', '-C', str(publisher), 'rev-parse', 'HEAD'],
            check=True, capture_output=True, text=True,
        ).stdout.strip()
        # …and then lands an untagged work-in-progress commit on main.
        (publisher / 'WIP.txt').write_text('not a release\n', encoding='utf-8')
        _git(publisher, 'add', '-A')
        _git(publisher, 'commit', '-m', 'wip')
        _git(publisher, 'push', 'origin', 'main')
        self.publisher = publisher
        root_patch = patch.object(app_update, 'repo_root', return_value=self.install)
        root_patch.start()
        self.addCleanup(root_patch.stop)

    def test_status_reports_the_pending_release(self):
        status = app_update.get_update_status(force=True)
        self.assertTrue(status['available'], status)
        self.assertEqual(status['current_version'], '3.5.0')
        self.assertEqual(status['latest_version'], '3.6.0')
        self.assertEqual(status['release_tag'], 'v3.6.0')
        # Only the tagged commit counts — the untagged WIP commit on
        # main is NOT part of the offer.
        self.assertEqual(status['behind'], 1)
        self.assertEqual(status['remote_sha'], self.release_sha)
        self.assertEqual(len(status['remote_sha']), 40)
        versions = [section['version'] for section in status['changes']]
        self.assertEqual(versions, ['3.6.0'])

    def test_approve_writes_the_flag_with_the_full_pinned_sha(self):
        ok, detail = app_update.approve_update(requested_by='admin')
        self.assertTrue(ok, detail)
        flag = self.install / 'update-approved.flag'
        self.assertTrue(flag.exists())
        data = json.loads(flag.read_text(encoding='utf-8'))
        self.assertEqual(data['latest_version'], '3.6.0')
        self.assertEqual(data['requested_by'], 'admin')
        self.assertEqual(data['release_tag'], 'v3.6.0')
        self.assertEqual(data['target_sha'], self.release_sha)
        self.assertEqual(len(data['target_sha']), 40)

    def test_tag_off_main_is_not_a_release(self):
        _git(self.publisher, 'checkout', '-b', 'side')
        (self.publisher / 'SIDE.txt').write_text('side\n', encoding='utf-8')
        _git(self.publisher, 'add', '-A')
        _git(self.publisher, 'commit', '-m', 'side work')
        _git(self.publisher, 'tag', 'v9.9.9')
        _git(self.publisher, 'push', 'origin', 'side')
        _git(self.publisher, 'push', 'origin', 'v9.9.9')
        _git(self.publisher, 'checkout', 'main')
        status = app_update.get_update_status(force=True)
        self.assertEqual(status['latest_version'], '3.6.0')

    def test_last_attempt_is_surfaced_from_the_state_file(self):
        (self.install / 'update-state.json').write_text(
            json.dumps({
                'state': 'rolled_back', 'step': 'build',
                'from_version': '3.5.0', 'to_version': '3.6.0',
                'at': '2026-12-01T00:00:00Z', 'detail': 'npm failed',
            }),
            encoding='utf-8',
        )
        status = app_update.get_update_status(force=True)
        self.assertEqual(status['last_attempt']['state'], 'rolled_back')
        self.assertEqual(status['last_attempt']['detail'], 'npm failed')
        quick = app_update.quick_update_status()
        self.assertEqual(quick['last_attempt']['state'], 'rolled_back')


class UpdateStatusFailureTests(SimpleTestCase):
    """Local failures must degrade to a readable status, never a 500.

    Regression: on a Windows install whose server process could not
    see git on PATH, GET /api/app-update/ returned HTTP 500 because
    FileNotFoundError (an OSError) escaped get_update_status.
    """

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        # A git checkout whose git binary is unreachable (not the
        # docker case, which is detected by the missing .git).
        (base / '.git').mkdir()
        self.cache = base / 'cache.json'
        for target, value in (
            ('repo_root', base),
            ('_cache_path', self.cache),
        ):
            patcher = patch.object(app_update, target, return_value=value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_missing_git_is_a_handled_failure(self):
        with patch.object(
            app_update.subprocess, 'run',
            side_effect=FileNotFoundError(2, 'No such file or directory', 'git'),
        ):
            status = app_update.get_update_status(force=True)
        self.assertFalse(status['available'])
        self.assertIn('بررسی آپدیت انجام نشد', status['reason'])

    def test_naive_cache_timestamp_does_not_crash(self):
        from datetime import datetime

        self.cache.write_text(
            json.dumps({
                'checked_at': datetime.now().isoformat(),  # no timezone
                'available': False,
                'current_version': '3.5.1',
            }),
            encoding='utf-8',
        )
        status = app_update.get_update_status()
        self.assertEqual(status['current_version'], '3.5.1')
        quick = app_update.quick_update_status()
        self.assertEqual(quick['current_version'], '3.5.1')


class GitResolutionTests(SimpleTestCase):
    """The update check must find and drive git from inside the server
    process, whose PATH can differ from the interactive shell."""

    def setUp(self):
        cache_patcher = patch.object(app_update, '_GIT_EXECUTABLE', None)
        cache_patcher.start()
        self.addCleanup(cache_patcher.stop)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root_patcher = patch.object(
            app_update, 'repo_root', return_value=Path(self.tmp.name)
        )
        root_patcher.start()
        self.addCleanup(root_patcher.stop)

    def test_fallback_probes_standard_locations_when_path_lacks_git(self):
        import shutil as shutil_module

        real_git = shutil_module.which('git')
        self.assertIsNotNone(real_git)
        with patch.object(app_update.shutil, 'which', return_value=None), patch.object(
            app_update, '_windows_git_candidates', return_value=[real_git]
        ):
            self.assertEqual(app_update._git_executable(), real_git)

    def test_run_git_scopes_trust_and_disables_prompts(self):
        captured = {}

        class Done:
            returncode = 0
            stdout = 'ok\n'
            stderr = ''

        def fake_run(command, **kwargs):
            captured['command'] = command
            captured['kwargs'] = kwargs
            return Done()

        with patch.object(app_update.subprocess, 'run', fake_run):
            self.assertEqual(app_update._run_git(['status']), 'ok')
        self.assertIn(
            f'safe.directory={Path(self.tmp.name)}', captured['command']
        )
        self.assertEqual(captured['kwargs']['env']['GIT_TERMINAL_PROMPT'], '0')

    def test_run_git_decodes_output_as_utf8(self):
        captured = {}

        class Done:
            returncode = 0
            stdout = 'ok\n'
            stderr = ''

        def fake_run(command, **kwargs):
            captured.update(kwargs)
            return Done()

        with patch.object(app_update.subprocess, 'run', fake_run):
            app_update._run_git(['status'])
        # Locale decoding (cp1252 on the user's Windows install) is
        # what killed the real check — never leave it to the locale.
        self.assertEqual(captured['encoding'], 'utf-8')
        self.assertEqual(captured['errors'], 'replace')

    def test_run_git_survives_none_stdout(self):
        # When the decode reader thread dies, subprocess hands back
        # stdout=None; the live install crashed on .strip() of None.
        class Done:
            returncode = 0
            stdout = None
            stderr = None

        with patch.object(app_update.subprocess, 'run', return_value=Done()):
            self.assertEqual(app_update._run_git(['status']), '')

        class Failed:
            returncode = 1
            stdout = None
            stderr = None

        with patch.object(app_update.subprocess, 'run', return_value=Failed()):
            with self.assertRaises(RuntimeError):
                app_update._run_git(['status'])


class AppUpdateApiTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser(username='upd-admin', password='admin' + '-pass-12345')
        self.operator = User.objects.create_user(username='upd-op', password='op' + '-pass-12345')
        self.client = APIClient()

    def test_superuser_only(self):
        self.client.force_authenticate(self.operator)
        self.assertEqual(self.client.get('/api/app-update/?quick=1').status_code, 403)
        self.assertEqual(self.client.post('/api/app-update/check/', {}, format='json').status_code, 403)

    def test_quick_status_for_superuser(self):
        self.client.force_authenticate(self.admin)
        response = self.client.get('/api/app-update/?quick=1')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertIn('current_version', response.data)


class StaleCacheAfterUpdateTests(GitUpdateStatusTests):
    """Regression: after an update was applied, the pre-update cache
    kept announcing that same update (the banner appeared AFTER
    updating). A cache whose HEAD has moved is stale and must not
    be served."""

    def test_quick_status_goes_quiet_once_head_moves(self):
        cache_file = Path(self.tmp.name) / 'status-cache.json'
        with patch.object(app_update, '_cache_path', return_value=cache_file):
            status = app_update.get_update_status(force=True)
            self.assertEqual(status['behind'], 1)
            quick = app_update.quick_update_status()
            self.assertEqual(quick['behind'], 1)
            # The update lands: HEAD fast-forwards to the remote.
            _git(self.install, 'reset', '--hard', 'origin/main')
            quick = app_update.quick_update_status()
            self.assertFalse(quick['available'])
            self.assertEqual(quick['behind'], 0)
            fresh = app_update.get_update_status()
            self.assertEqual(fresh['behind'], 0)


class ReleaseBranchGuardTests(GitUpdateStatusTests):
    """An install sitting on a non-release branch is shown the
    release but cannot approve it — updates only run on main."""

    def test_approve_refused_off_the_release_branch(self):
        _git(self.install, 'checkout', '-b', 'beta')
        status = app_update.get_update_status(force=True)
        self.assertEqual(status['branch'], 'beta')
        self.assertFalse(status['on_release_branch'])
        self.assertEqual(status['behind'], 1)
        self.assertTrue(status['reason'])
        ok, detail = app_update.approve_update(requested_by='admin')
        self.assertFalse(ok)
        self.assertFalse((self.install / 'update-approved.flag').exists())


class AppUpdateApplyAuditTests(GitUpdateStatusTests):
    """Approving an update through the API leaves an AuditLog record
    (the approval replaces the running code — it must be traceable
    after the flag file itself is consumed)."""

    def test_apply_records_an_audit_event(self):
        from ..models import AuditLog

        admin = User.objects.create_superuser(
            username='audit-admin', password='<redacted>',
        )
        client = APIClient()
        client.force_authenticate(admin)
        response = client.post('/api/app-update/apply/', {}, format='json')
        self.assertEqual(response.status_code, 200, response.content)
        entry = AuditLog.objects.filter(action='approval', user=admin).first()
        self.assertIsNotNone(entry)
        after = (entry.changes or {}).get('after') or {}
        self.assertEqual(after.get('event'), 'app_update_approved')
        self.assertEqual(after.get('latest_version'), '3.6.0')
        self.assertEqual(after.get('target_sha'), self.release_sha)


class DockerInstallUpdateTests(SimpleTestCase):
    """A container install has no git checkout: the status must say
    so plainly (host-side script), never fail or pretend."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        (base / 'VERSION').write_text('0.1.0\n', encoding='utf-8')
        for target, value in (
            ('repo_root', base),
            ('_cache_path', base / 'cache.json'),
        ):
            patcher = patch.object(app_update, target, return_value=value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_status_reports_docker_environment(self):
        status = app_update.get_update_status(force=True)
        self.assertEqual(status['environment'], 'docker')
        self.assertFalse(status['available'])
        self.assertIn('داکر', status['reason'])

    def test_approve_is_refused_with_guidance(self):
        ok, detail = app_update.approve_update(requested_by='admin')
        self.assertFalse(ok)
        self.assertIn('داکر', detail['detail'])
