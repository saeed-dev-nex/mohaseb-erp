"""In-app update awareness and approval (superuser-driven updates).

Historically the launchers ran update_project.ps1 at every start, so a
new version landed silently whenever the app restarted. Now the
updater only applies an update that carries the approval flag written
here, and this module lets the superuser see — before anything is
installed — that an update exists and what it changes (parsed from the
release's CHANGELOG.md), then approve it at a quiet moment.

The update CHANNEL is the project's published releases: version tags
(``vX.Y.Z``) on ``main`` in the origin remote. An install never
follows its checked-out branch's tip — commits that land on ``main``
after a release are not offered until they are tagged as a release,
and the approval flag pins the release commit's FULL SHA, which the
updater script verifies and installs exactly (nothing else). The
scripts report each attempt's outcome to ``update-state.json``; the
status below surfaces it as ``last_attempt`` so a failed update is
visible in the app, not only in a log file.

All git work is read-only except ``fetch``. Results are cached in a
small JSON file next to the backend (gitignored) so the layout banner
can poll cheaply; a forced check always fetches.
"""

import json
import logging
import os
import re
import shutil
import subprocess
from datetime import datetime, timedelta, timezone as dt_timezone
from pathlib import Path

from django.conf import settings

logger = logging.getLogger(__name__)

CACHE_FILENAME = '.update_status_cache.json'
FLAG_FILENAME = 'update-approved.flag'
STATE_FILENAME = 'update-state.json'
RELEASE_BRANCH = 'main'
CACHE_MAX_AGE = timedelta(hours=6)
GIT_TIMEOUT = 30


def repo_root():
    return Path(settings.BASE_DIR).parent


_GIT_EXECUTABLE = None


def _windows_git_candidates():
    """Well-known Git for Windows install locations (PATH fallback)."""
    candidates = []
    for env_name in ('ProgramFiles', 'ProgramFiles(x86)'):
        base = os.environ.get(env_name)
        if base:
            candidates.append(str(Path(base) / 'Git' / 'cmd' / 'git.exe'))
            candidates.append(str(Path(base) / 'Git' / 'bin' / 'git.exe'))
    local = os.environ.get('LOCALAPPDATA')
    if local:
        candidates.append(str(Path(local) / 'Programs' / 'Git' / 'cmd' / 'git.exe'))
        candidates.append(str(Path(local) / 'Git' / 'cmd' / 'git.exe'))
    return candidates


def _git_executable():
    """Resolve git even when the server process's PATH does not have it.

    The update check runs inside the server process, whose environment
    can differ from the interactive shell where the launcher's own
    updater works (a restricted PATH, a different Windows account, an
    autostart context). Relying on PATH alone made the status check
    fail on a real install, so on Windows the standard Git install
    locations are probed as a fallback.
    """
    global _GIT_EXECUTABLE
    if _GIT_EXECUTABLE is not None:
        return _GIT_EXECUTABLE
    found = shutil.which('git')
    if not found:
        for candidate in _windows_git_candidates():
            if Path(candidate).is_file():
                found = candidate
                break
    _GIT_EXECUTABLE = found or 'git'
    return _GIT_EXECUTABLE


def _run_git(args, timeout=GIT_TIMEOUT):
    root = str(repo_root())
    # safe.directory: when the server runs under a different Windows
    # account than the user who owns the clone, git refuses every
    # command with "detected dubious ownership" — scope trust to this
    # repo only. GIT_TERMINAL_PROMPT=0 keeps a credential prompt from
    # ever hanging the request; the fetch then fails fast and handled.
    command = [_git_executable(), '-c', f'safe.directory={root}', '-C', root, *args]
    env = {**os.environ, 'GIT_TERMINAL_PROMPT': '0'}
    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            # Decode as UTF-8 explicitly: with text=True alone, Windows
            # decodes git's output with the locale code page (cp1252),
            # and the Persian CHANGELOG's UTF-8 bytes kill the reader
            # thread — subprocess then returns stdout=None and the
            # status check died with AttributeError (the real cause of
            # the 500 on a live install, confirmed by its traceback).
            encoding='utf-8',
            errors='replace',
            timeout=timeout,
            env=env,
        )
    except FileNotFoundError:
        # git is not reachable from the server process at all — turn
        # it into a handled failure instead of a 500.
        raise RuntimeError('git در دسترس نیست (در PATH پروسهٔ سرور پیدا نشد)')
    except PermissionError:
        raise RuntimeError('اجازهٔ اجرای git داده نشد')
    if completed.returncode != 0:
        raise RuntimeError(
            (completed.stderr or completed.stdout or 'git error').strip()
        )
    return (completed.stdout or '').strip()


def _read_version(root):
    try:
        return (root / 'VERSION').read_text(encoding='utf-8').strip()
    except OSError:
        return ''


def _version_tuple(text):
    match = re.match(r'(\d+)\.(\d+)\.(\d+)', (text or '').strip())
    if not match:
        return None
    return tuple(int(part) for part in match.groups())


def parse_changelog_sections(text):
    """Split CHANGELOG.md into [{version, items}] in file order.

    Items are the top-level ``- `` bullets of each ``## [x.y.z]`` /
    ``## [Unreleased]`` section, with markdown emphasis stripped.
    """
    sections = []
    current = None
    for line in (text or '').splitlines():
        heading = re.match(r'##\s+\[([^\]]+)\]', line)
        if heading:
            current = {'version': heading.group(1).strip(), 'items': []}
            sections.append(current)
            continue
        if current is None:
            continue
        if line.startswith('- '):
            item = line[2:].strip().replace('**', '')
            if item:
                current['items'].append(item)
        elif line.startswith('  ') and line.strip() and current['items']:
            # Wrapped continuation of the previous bullet (the repo's
            # changelog style) — fold it into that item.
            current['items'][-1] += ' ' + line.strip().replace('**', '')
    return [section for section in sections if section['items']]


def changes_since(changelog_text, current_version):
    """The LATEST update's notes only: the first changelog section
    that is newer than ``current_version`` (Unreleased counts as
    newest). Older sections — including history inherited from
    another product — are never part of an update's notes.
    """
    current_tuple = _version_tuple(current_version)
    for section in parse_changelog_sections(changelog_text):
        if section['version'].lower() == 'unreleased':
            return [section]
        section_tuple = _version_tuple(section['version'])
        if section_tuple is not None and (
            current_tuple is None or section_tuple > current_tuple
        ):
            return [section]
    return []


def changes_between(changelog_text, current_version, latest_version):
    """Release notes for every version in (current, latest], newest
    first — what the update page shows for a release update, which
    may span several published versions."""
    current_tuple = _version_tuple(current_version)
    latest_tuple = _version_tuple(latest_version)
    sections = []
    for section in parse_changelog_sections(changelog_text):
        section_tuple = _version_tuple(section['version'])
        if section_tuple is None:
            continue
        if current_tuple is not None and section_tuple <= current_tuple:
            continue
        if latest_tuple is not None and section_tuple > latest_tuple:
            continue
        sections.append(section)
    return sections


def _parse_release_tags(ls_remote_output):
    """Parse `git ls-remote --tags` output into {version_tuple: sha}.

    Annotated tags appear twice: the tag object and its ``^{}``
    dereference to the commit — the commit wins. Lightweight tags
    point straight at a commit.
    """
    tags = {}
    for line in (ls_remote_output or '').splitlines():
        parts = line.split()
        if len(parts) != 2:
            continue
        sha, ref = parts
        match = re.fullmatch(r'refs/tags/v(\d+)\.(\d+)\.(\d+)(\^\{\})?', ref)
        if not match:
            continue
        version = tuple(int(part) for part in match.groups()[:3])
        is_commit = bool(match.group(4)) or version not in tags
        if is_commit:
            tags[version] = sha
    return tags


def _latest_release(current_version):
    """Newest published release newer than ``current_version``.

    Returns {'version', 'tag', 'target_sha', 'behind', 'changes'} or
    None. A tag only counts as a release when its commit is an
    ancestor of origin/main (i.e. it really is a release of the
    product, not a stray tag on some branch).
    """
    current_tuple = _version_tuple(current_version)
    remote_tags = _parse_release_tags(
        _run_git(['ls-remote', '--tags', 'origin'], timeout=60)
    )
    candidates = [
        version for version in remote_tags
        if current_tuple is None or version > current_tuple
    ]
    if not candidates:
        return None
    _run_git(['fetch', 'origin', RELEASE_BRANCH, '--tags'], timeout=60)
    main_ref = f'origin/{RELEASE_BRANCH}'
    for version in sorted(candidates, reverse=True):
        version_text = '.'.join(str(part) for part in version)
        tag = f'v{version_text}'
        try:
            target_sha = _run_git(['rev-parse', f'{tag}^{{commit}}'])
            _run_git(['merge-base', '--is-ancestor', target_sha, main_ref])
        except RuntimeError:
            continue
        behind = int(_run_git(['rev-list', '--count', f'HEAD..{target_sha}']) or 0)
        if behind <= 0:
            return None
        changelog = _run_git(['show', f'{target_sha}:CHANGELOG.md'])
        return {
            'version': version_text,
            'tag': tag,
            'target_sha': target_sha,
            'behind': behind,
            'changes': changes_between(changelog, current_version, version_text),
        }
    return None


def _state_path():
    return repo_root() / STATE_FILENAME


def read_last_attempt():
    """The updater scripts' last-attempt record (update-state.json).

    Written by update_project.ps1 / apply_update.ps1 as the attempt
    progresses (applying → applied → succeeded, or failed /
    rolled_back with the step that broke), so the outcome is visible
    in the app instead of only in logs/update-apply.log.
    """
    try:
        data = json.loads(_state_path().read_text(encoding='utf-8-sig'))
        if not isinstance(data, dict):
            return None
        return {
            'state': str(data.get('state') or ''),
            'step': str(data.get('step') or ''),
            'from_version': str(data.get('from_version') or ''),
            'to_version': str(data.get('to_version') or ''),
            'at': str(data.get('at') or ''),
            'detail': str(data.get('detail') or ''),
        }
    except (OSError, ValueError):
        return None


def _cache_path():
    return Path(settings.BASE_DIR) / CACHE_FILENAME


def _read_cache():
    try:
        data = json.loads(_cache_path().read_text(encoding='utf-8'))
        checked_at = datetime.fromisoformat(data['checked_at'])
        if checked_at.tzinfo is None:
            # A cache written without a timezone must not crash the
            # freshness subtraction below — read it as UTC.
            checked_at = checked_at.replace(tzinfo=dt_timezone.utc)
        if datetime.now(dt_timezone.utc) - checked_at > CACHE_MAX_AGE:
            return None
        return data
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _write_cache(status):
    try:
        _cache_path().write_text(json.dumps(status, ensure_ascii=False), encoding='utf-8')
    except OSError:
        logger.exception('Could not write the update status cache')


def _live_head_sha():
    """The checkout's current HEAD (local git, no network)."""
    try:
        return _run_git(['rev-parse', 'HEAD'])[:12]
    except Exception:
        return ''


def _cache_is_stale(data):
    """A cached status describes the code it was computed for: once
    HEAD moves (an update was applied), the cache must not keep
    announcing that same update — the phantom «update available»
    banner after a successful update came from exactly this.
    """
    cached_sha = (data or {}).get('current_sha') or ''
    if not cached_sha:
        return False
    live = _live_head_sha()
    return bool(live) and live != cached_sha


def _is_git_checkout(root):
    return (root / '.git').exists()


DOCKER_UPDATE_REASON = (
    'این نصب داخل داکر اجرا می‌شود و به‌روزرسانی از داخل برنامه ممکن نیست؛ '
    'روی سیستم میزبان، اسکریپت update_docker (در پوشهٔ برنامه) را اجرا کنید '
    'تا نسخهٔ تازه دریافت و سرویس‌ها به‌صورت خودکار بازسازی و راه‌اندازی شوند.'
)


def get_update_status(force=False):
    """Current vs latest-release state; cached unless ``force``."""
    if not force:
        cached = _read_cache()
        if cached is not None and not _cache_is_stale(cached):
            cached['last_attempt'] = read_last_attempt()
            return cached
    root = repo_root()
    status = {
        'available': False,
        'reason': '',
        'environment': 'git' if _is_git_checkout(root) else 'docker',
        'channel': 'release',
        'current_version': _read_version(root),
        'branch': '',
        'on_release_branch': False,
        'current_sha': '',
        'remote_sha': '',
        'release_tag': '',
        'behind': 0,
        'latest_version': '',
        'changes': [],
        'checked_at': datetime.now(dt_timezone.utc).isoformat(),
        'approved_pending': (root / FLAG_FILENAME).exists(),
        'last_attempt': read_last_attempt(),
    }
    if status['environment'] == 'docker':
        status['reason'] = DOCKER_UPDATE_REASON
        _write_cache(status)
        return status
    try:
        status['branch'] = _run_git(['rev-parse', '--abbrev-ref', 'HEAD'])
        status['on_release_branch'] = status['branch'] == RELEASE_BRANCH
        status['current_sha'] = _run_git(['rev-parse', 'HEAD'])[:12]
        status['available'] = True
        release = _latest_release(status['current_version'])
        if release is not None:
            status['remote_sha'] = release['target_sha']
            status['release_tag'] = release['tag']
            status['behind'] = release['behind']
            status['latest_version'] = release['version']
            status['changes'] = release['changes']
            if not status['on_release_branch']:
                status['reason'] = (
                    f"این نصب روی شاخهٔ «{status['branch']}» است، نه شاخهٔ انتشار "
                    f"({RELEASE_BRANCH})؛ به‌روزرسانی از داخل برنامه فقط برای "
                    'نصب‌های روی شاخهٔ انتشار انجام می‌شود.'
                )
    except (RuntimeError, subprocess.SubprocessError, ValueError, OSError) as error:
        status['available'] = False
        status['reason'] = f'بررسی آپدیت انجام نشد: {str(error)[:200]}'
        logger.warning('Update check failed: %s', error)
    _write_cache(status)
    return status


def quick_update_status():
    """Cache-only status for cheap polling (never touches the network)."""
    cached = _read_cache()
    if cached is not None and not _cache_is_stale(cached):
        cached['last_attempt'] = read_last_attempt()
        return cached
    root = repo_root()
    return {
        'available': False,
        'reason': 'هنوز بررسی نشده است.',
        'environment': 'git' if _is_git_checkout(root) else 'docker',
        'channel': 'release',
        'current_version': _read_version(root),
        'branch': '',
        'on_release_branch': False,
        'current_sha': '',
        'remote_sha': '',
        'release_tag': '',
        'behind': 0,
        'latest_version': '',
        'changes': [],
        'checked_at': '',
        'approved_pending': (root / FLAG_FILENAME).exists(),
        'last_attempt': read_last_attempt(),
    }


def approve_update(requested_by=''):
    """Stage an approved update: write the flag the updater requires.

    On Windows the detached apply helper is spawned too: it stops the
    server, runs the (forced) updater and relaunches the app, so the
    superuser's click is the only manual step. On other platforms the
    flag alone is written and the next launcher start applies it.
    Returns (ok, detail_dict).
    """
    status = get_update_status(force=True)
    if status.get('environment') == 'docker':
        return False, {'detail': DOCKER_UPDATE_REASON}
    if not status['available']:
        return False, {'detail': status['reason'] or 'بررسی آپدیت انجام نشد.'}
    if status['behind'] <= 0:
        return False, {'detail': 'نسخهٔ جدیدی برای نصب وجود ندارد.'}
    if not status['on_release_branch']:
        return False, {'detail': status['reason'] or 'این نصب روی شاخهٔ انتشار نیست.'}
    root = repo_root()
    flag = {
        'target_sha': status['remote_sha'],
        'release_tag': status['release_tag'],
        'latest_version': status['latest_version'],
        'requested_by': requested_by,
        'at': datetime.now(dt_timezone.utc).isoformat(),
    }
    try:
        (root / FLAG_FILENAME).write_text(json.dumps(flag, ensure_ascii=False), encoding='utf-8')
    except OSError:
        logger.exception('Could not write the update approval flag')
        return False, {'detail': 'نوشتن فایل تأیید آپدیت انجام نشد.'}
    spawned = False
    if os.name == 'nt':
        helper = root / 'apply_update.ps1'
        if helper.exists():
            try:
                subprocess.Popen(
                    [
                        'powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass',
                        '-File', str(helper), '-RepoRoot', str(root),
                    ],
                    creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP,
                    close_fds=True,
                )
                spawned = True
            except OSError:
                logger.exception('Could not spawn apply_update.ps1')
    return True, {
        'staged': True,
        'spawned': spawned,
        'latest_version': status['latest_version'],
        'release_tag': status['release_tag'],
        'target_sha': status['remote_sha'],
    }
