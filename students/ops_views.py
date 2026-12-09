"""Owner-facing guides and the in-app data-backup page.

Two audiences, one module:

* ``usage_guide`` — the Bengali, phone-first guide linked from the sidebar.
  Teachers see how to work on a mobile; staff/superusers additionally see
  the admin setup tutorial (which department/permission to give whom).
* ``backup_home`` / ``backup_download`` — superuser-only web front-end over
  the existing ``backup_data`` tooling (``students.backup_utils``): create a
  backup now, see whether the newest one verifies, and download it as a ZIP
  to keep off the server (own computer / Google Drive). Restoring stays a
  deliberate CLI operation — see ``docs/BACKUP_TUTORIAL_BN.md``.
"""
import io
import json
import re
import tempfile
import zipfile
from pathlib import Path

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.management import call_command
from django.http import Http404, StreamingHttpResponse
from django.shortcuts import render

from . import backup_utils as bak

_BACKUP_NAME_RE = re.compile(r'backup-[A-Za-z0-9_-]+\Z')


@login_required
def usage_guide(request):
    """Teacher mobile guide for everyone signed in; admin setup for staff."""
    return render(request, 'students/usage_guide.html', {})


def _backup_rows():
    """Newest-first list of backup folders with a manifest/SHA health flag."""
    root = bak.backup_root()
    rows = []
    if not root.is_dir():
        return rows
    for folder in sorted(root.iterdir(), key=lambda p: p.name, reverse=True):
        if not folder.is_dir() or not _BACKUP_NAME_RE.match(folder.name):
            continue
        files = [p for p in folder.iterdir() if p.is_file()]
        size = sum(p.stat().st_size for p in files)
        manifest = {}
        manifest_path = folder / 'manifest.json'
        if manifest_path.is_file():
            try:
                manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
            except (OSError, ValueError):
                manifest = {}
        healthy = False
        db_file = manifest.get('db_file')
        if db_file and manifest.get('db_sha256'):
            artifact = folder / Path(db_file).name
            if artifact.is_file():
                try:
                    healthy = bak.sha256(artifact) == manifest['db_sha256']
                except OSError:
                    healthy = False
        rows.append({
            'name': folder.name,
            'created': manifest.get('created_utc') or folder.name.removeprefix('backup-'),
            'engine': manifest.get('engine') or '—',
            'encryption': manifest.get('encryption'),
            'media_count': manifest.get('media_file_count'),
            'size_bytes': size,
            'healthy': healthy,
        })
    return rows


@login_required
def backup_home(request):
    """Superuser-only: create, verify-at-a-glance and download backups."""
    if not request.user.is_superuser:
        raise PermissionDenied('Backup is available to the super administrator only.')
    if request.method == 'POST':
        output = io.StringIO()
        try:
            call_command('backup_data', stdout=output)
        except Exception as exc:  # noqa: BLE001 - shown to the owner, not hidden
            messages.warning(
                request,
                'ব্যাকআপ তৈরি শেষ হয়নি বা অফ-সার্ভার কপি ব্যর্থ হয়েছে: '
                f'{exc} নিচের তালিকায় নতুন ব্যাকআপ দেখালে সেটি সার্ভারে তৈরি আছে।'
            )
        else:
            messages.success(
                request,
                'ব্যাকআপ তৈরি হয়েছে। এবার Download ZIP চেপে নিজের কম্পিউটারে রাখুন।'
            )
        return render(request, 'students/backup_home.html', {
            'rows': _backup_rows(),
            'backup_root_name': bak.backup_root().name,
        })
    return render(request, 'students/backup_home.html', {
        'rows': _backup_rows(),
        'backup_root_name': bak.backup_root().name,
    })


@login_required
def backup_download(request, name):
    """Download one backup folder as a ZIP (superuser only, traversal-safe)."""
    if not request.user.is_superuser:
        raise PermissionDenied('Backup is available to the super administrator only.')
    if not _BACKUP_NAME_RE.match(name or ''):
        raise Http404('Backup not found.')
    root = bak.backup_root().resolve()
    folder = (root / name).resolve()
    if folder.parent != root or not folder.is_dir():
        raise Http404('Backup not found.')

    fd, tmp_name = tempfile.mkstemp(suffix='.zip', prefix='sms-backup-')
    import os
    os.close(fd)
    tmp_path = Path(tmp_name)
    with zipfile.ZipFile(tmp_path, 'w', zipfile.ZIP_DEFLATED) as archive:
        for artifact in sorted(folder.iterdir()):
            if artifact.is_file():
                archive.write(artifact, arcname=f'{folder.name}/{artifact.name}')

    def _stream_and_cleanup():
        try:
            with open(tmp_path, 'rb') as handle:
                for chunk in iter(lambda: handle.read(64 * 1024), b''):
                    yield chunk
        finally:
            tmp_path.unlink(missing_ok=True)

    response = StreamingHttpResponse(_stream_and_cleanup(), content_type='application/zip')
    response['Content-Disposition'] = f'attachment; filename="{folder.name}.zip"'
    response['Content-Length'] = str(tmp_path.stat().st_size)
    return response


# ---------------------------------------------------------------------------
# Offline shell (docs/OFFLINE_LOCAL_SERVER_BN.md)
# ---------------------------------------------------------------------------
# What this deliberately is NOT: an offline copy of the application. The school
# data lives in one database on one server; a page opened from a browser cache
# would be a second, diverging copy, which is exactly what
# docs/DATA_SAFETY_STATUS.md §2 forbids. So the service worker caches ONE static
# page and nothing else — no student records, no HTML pages, no form data — and
# the page it shows says plainly that work has to wait for the server.

#: Bump when the offline page or the worker's logic changes, so open browsers
#: drop the old cache on their next visit.
OFFLINE_CACHE_VERSION = 'v1'

NO_CACHE_HEADERS = {
    'Cache-Control': 'no-store, max-age=0',
    'Pragma': 'no-cache',
    # The worker lives at the root so its scope covers the whole app.
    'Service-Worker-Allowed': '/',
}


def offline_page(request):
    """The Bengali "no connection to the school server" page (no login needed).

    It has to render with no session, no database and no network, so it extends
    no base template and reads nothing from the context processors beyond the
    school name. It is served from the service-worker cache when the server
    cannot be reached — which is also why it must not disclose any data.
    """
    return render(request, 'students/offline.html', {})


def offline_service_worker(request):
    """``/sw.js`` — real worker when OFFLINE_SHELL is on, neutral stub otherwise.

    Serving the stub (a worker that unregisters itself and clears caches) on
    every other deployment keeps the URL honest: a browser that visited an
    install where the shell was enabled cannot keep a stale worker alive after
    the flag is turned back off.
    """
    from django.conf import settings

    response = render(
        request,
        'students/sw.js',
        {
            'offline_enabled': bool(getattr(settings, 'OFFLINE_SHELL_ENABLED', False)),
            'offline_url': getattr(settings, 'OFFLINE_SHELL_URL', '/offline/'),
            'cache_version': OFFLINE_CACHE_VERSION,
        },
        content_type='application/javascript',
    )
    for header, value in NO_CACHE_HEADERS.items():
        response[header] = value
    return response
