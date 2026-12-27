"""Mirror a student photo to Google Drive and keep its share link in the DB.

Why this exists
---------------
The office wants every student photo available from Google Drive as well as in
the app, so guardians and teachers can open the picture from a plain link
without a login. When Drive sync is on, uploading a photo in the system also
pushes a copy to the school's Drive folder and stores the resulting web-view
link on ``Student.photo_drive_url``. The local ``photo`` ImageField stays the
source of truth for printing and the result card; the Drive link is a
shareable mirror.

How it is switched on
---------------------
Set these in the environment (see ``.env.example``):

    GOOGLE_DRIVE_ENABLED=True
    GOOGLE_DRIVE_FOLDER_ID=xxxxxxxxxxxx
    GOOGLE_DRIVE_CREDENTIALS_JSON={...service account JSON...}   # or
    GOOGLE_DRIVE_CREDENTIALS_FILE=/secret/gdrive.json

The service account JSON must belong to an account that can write to the
folder. The uploaded file is shared "anyone with the link can view" so the
stored link opens without a login.

Safety
------
* The Google client libraries are imported lazily, so the app boots and runs
  normally even when they are not installed — they are only required when sync
  is actually attempted.
* Nothing here deletes or replaces the local photo; it only adds a Drive copy
  and records the link.
* Upload failures are returned as a clear error and never raise into the
  request that saved the photo (see :func:`sync_student_photo_to_drive`).
"""
from __future__ import annotations

import json
import os

from django.conf import settings


def drive_enabled():
    """True only when the operator opted in AND supplied a folder + credentials."""
    if not getattr(settings, 'GOOGLE_DRIVE_ENABLED', False):
        return False
    return bool(get_folder_id()) and bool(_credentials_source())


def get_folder_id():
    return (getattr(settings, 'GOOGLE_DRIVE_FOLDER_ID', '') or '').strip()


def _credentials_source():
    """Return raw credentials JSON text, or '' if none configured."""
    raw = getattr(settings, 'GOOGLE_DRIVE_CREDENTIALS_JSON', '') or ''
    if isinstance(raw, (dict, list)):
        return json.dumps(raw)
    raw = str(raw).strip()
    if raw:
        return raw
    path = getattr(settings, 'GOOGLE_DRIVE_CREDENTIALS_FILE', '') or ''
    path = str(path).strip()
    if path and os.path.exists(path):
        with open(path, 'r', encoding='utf-8') as handle:
            return handle.read()
    return ''


def _build_service():
    """Lazily build an authenticated Drive v3 service, or raise a clear error."""
    try:
        from google.oauth2 import service_account
        from googleapiclient.discovery import build
    except ImportError as exc:  # pragma: no cover - depends on env
        raise RuntimeError(
            'Google Drive sync is enabled but the Google client libraries are '
            'not installed. Add google-api-python-client, google-auth and '
            'google-auth-httplib2 to requirements.txt.'
        ) from exc

    creds_text = _credentials_source()
    if not creds_text:
        raise RuntimeError('GOOGLE_DRIVE_CREDENTIALS_JSON/FILE is not configured.')
    try:
        info = json.loads(creds_text)
    except json.JSONDecodeError as exc:
        raise RuntimeError('GOOGLE_DRIVE_CREDENTIALS_JSON is not valid JSON.') from exc

    creds = service_account.Credentials.from_service_account_info(
        info, scopes=['https://www.googleapis.com/auth/drive']
    )
    return build('drive', 'v3', credentials=creds, cache_discovery=False)


def _share_link(service, file_id):
    """Make the file viewable by anyone with the link and return its web link."""
    service.permissions().create(
        fileId=file_id,
        body={'type': 'anyone', 'role': 'reader', 'allowFileDiscovery': False},
        fields='id',
    ).execute()
    meta = service.files().get(fileId=file_id, fields='webViewLink').execute()
    return meta.get('webViewLink') or ''


def upload_photo_bytes(data, name, mimetype):
    """Upload raw image bytes to the configured Drive folder; return its link.

    Reads the bytes through the storage backend, so it works the same for the
    local filesystem and for S3 object storage (no ``storage.path()`` call).
    """
    import io
    from googleapiclient.http import MediaIoBaseUpload

    service = _build_service()
    folder_id = get_folder_id()
    body = {'name': name}
    if folder_id:
        body['parents'] = [folder_id]
    media = MediaIoBaseUpload(io.BytesIO(data), mimetype=mimetype, resumable=False)
    file = service.files().create(body=body, media_body=media, fields='id').execute()
    return _share_link(service, file['id'])


def sync_student_photo_to_drive(student):
    """Upload ``student.photo`` to Drive and store the link; never raise to caller.

    Returns the link on success, ``None`` when sync is off or there is nothing
    to do, and ``False`` on a handled failure (logged, not raised). A caller
    that saved the photo should be able to ignore the return value.
    """
    if not drive_enabled():
        return None
    photo = getattr(student, 'photo', None)
    if not photo:
        return None
    if getattr(student, 'photo_drive_url', ''):
        # Already mirrored — skip to avoid duplicate Drive files on every edit.
        return student.photo_drive_url
    try:
        from .photo_uploads import student_photo_upload_to
        extension = os.path.splitext(photo.name)[1].lower()
        mimetypes = {'.png': 'image/png', '.gif': 'image/gif'}
        mimetype = mimetypes.get(extension, 'image/jpeg')
        photo.open('rb')
        try:
            data = photo.read()
        finally:
            photo.close()
        name = student_photo_upload_to(student, os.path.basename(photo.name))
        link = upload_photo_bytes(data, name, mimetype)
        if link:
            type(student).objects.filter(pk=student.pk).update(photo_drive_url=link)
            student.photo_drive_url = link
            return link
    except Exception as exc:  # pragma: no cover - network/API dependent
        import logging
        logging.getLogger(__name__).warning(
            'Google Drive photo sync failed for student %s: %s',
            getattr(student, 'pk', '?'), exc,
        )
    return False


def backfill_all(institution_id=None, limit=None):
    """Re-upload every photo missing a Drive link. Used by the management command."""
    from django.db.models import Q
    from .models import Student

    qs = Student.objects.filter(photo__isnull=False).exclude(photo='')
    if institution_id:
        qs = qs.filter(institution_id=institution_id)
    qs = qs.filter(Q(photo_drive_url__isnull=True) | Q(photo_drive_url=''))
    count = 0
    for student in qs.order_by('pk'):
        result = sync_student_photo_to_drive(student)
        if result and result is not False:
            count += 1
        if limit and count >= limit:
            break
    return count
