"""Usage guide, teacher phone navigation, in-app backup, correct demo URL.

Covers the 2026-12-06 owner requests:
* the Live Demo link uses the correct host (``471x``, digit 1 — not ``47lx``)
  and sits in the side card of both /login/ and /signup/, with the layered
  back-cards behind the main card;
* teachers get a Bengali mobile guide and a thumb-high bottom bar, while the
  admin permission tutorial is staff-only;
* only a superuser can open the backup page, create a backup from the web,
  and download it as a ZIP (with path-traversal refused).
"""
import io
import json
import os
import sqlite3
import tempfile
import zipfile
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from . import backup_utils as bak

CORRECT_DEMO_URL = 'https://school-management-system-1-471x.onrender.com/'


class CorrectDemoUrlTests(TestCase):
    def test_default_demo_url_is_the_correct_host(self):
        self.assertNotIn('47lx', settings.DEMO_URL.replace('471x', ''))
        if not os.environ.get('DEMO_URL'):
            self.assertEqual(settings.DEMO_URL, CORRECT_DEMO_URL)

    @override_settings(DEMO_MODE=False, DEMO_URL=CORRECT_DEMO_URL)
    def test_login_side_and_back_cards_link_to_correct_demo(self):
        response = self.client.get(reverse('login'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f'href="{CORRECT_DEMO_URL}"')
        self.assertContains(response, 'card-back')
        self.assertContains(response, 'side-demo')
        self.assertContains(response, 'লাইভ ডেমো / Demo')

    @override_settings(DEMO_MODE=False, DEMO_URL=CORRECT_DEMO_URL)
    def test_signup_side_card_links_to_correct_demo(self):
        response = self.client.get(reverse('signup'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f'href="{CORRECT_DEMO_URL}"')
        self.assertContains(response, 'side-demo')
        self.assertContains(response, 'লাইভ ডেমো দেখুন / Try Live Demo')
        self.assertContains(response, 'card-back')


class UsageGuideTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.teacher = User.objects.create_user('teacher1', password='password')
        self.staff = User.objects.create_user('office1', password='password', is_staff=True)
        self.superuser = User.objects.create_user(
            'owner', password='password', is_staff=True, is_superuser=True,
        )

    def test_anonymous_is_sent_to_login(self):
        response = self.client.get(reverse('usage_guide'))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('login'), response.url)

    def test_teacher_sees_mobile_guide_without_admin_section(self):
        self.client.force_login(self.teacher)
        response = self.client.get(reverse('usage_guide'))
        self.assertContains(response, 'শিক্ষকদের জন্য: মোবাইলে ধাপে ধাপে')
        self.assertContains(response, 'Enter marks')
        self.assertNotContains(response, 'কোন বিভাগকে কোন পারমিশন দেবেন')

    def test_staff_sees_admin_setup_and_permission_table(self):
        self.client.force_login(self.staff)
        response = self.client.get(reverse('usage_guide'))
        self.assertContains(response, 'অ্যাডমিনের জন্য: শিক্ষক অ্যাকাউন্ট সেটআপ')
        self.assertContains(response, 'Teacher Assignments')
        self.assertContains(response, 'setup_groups')

    def test_superuser_sidebar_links_to_backup(self):
        self.client.force_login(self.superuser)
        response = self.client.get(reverse('usage_guide'))
        self.assertContains(response, reverse('backup_home'))

    def test_teacher_session_gets_phone_bottom_bar(self):
        self.client.force_login(self.teacher)
        session = self.client.session
        session['selected_department'] = 'Teacher'
        session.save()
        response = self.client.get(reverse('usage_guide'))
        self.assertContains(response, 'teacher-bottomnav')
        self.assertContains(response, reverse('teacher_home'))


class BackupPageTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.superuser = User.objects.create_user(
            'owner', password='password', is_staff=True, is_superuser=True,
        )
        self.staff = User.objects.create_user('office1', password='password', is_staff=True)
        self.teacher = User.objects.create_user('teacher1', password='password')

    def _seed_backup_folder(self, root: Path) -> Path:
        folder = root / 'backup-20260101T000000Z'
        folder.mkdir(parents=True)
        db = folder / 'db.sqlite3'
        db.write_bytes(b'fake-sqlite-bytes')
        (folder / 'manifest.json').write_text(json.dumps({
            'format': 2,
            'created_utc': '2026-01-01T00:00:00+00:00',
            'engine': 'sqlite',
            'db_file': 'db.sqlite3',
            'db_sha256': bak.sha256(db),
            'db_size_bytes': db.stat().st_size,
            'media_file': None,
            'media_file_count': 0,
            'encryption': None,
        }), encoding='utf-8')
        return folder

    def test_only_superuser_can_open_backup_page(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.dict(os.environ, {'P0B_BACKUP_ROOT': tmp}):
                self.client.force_login(self.staff)
                self.assertEqual(self.client.get(reverse('backup_home')).status_code, 403)
                self.client.force_login(self.teacher)
                self.assertEqual(self.client.get(reverse('backup_home')).status_code, 403)
                self.client.force_login(self.superuser)
                response = self.client.get(reverse('backup_home'))
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, 'এখনই ব্যাকআপ নিন')

    def test_superuser_can_download_backup_zip_and_bad_names_404(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._seed_backup_folder(root)
            with mock.patch.dict(os.environ, {'P0B_BACKUP_ROOT': tmp}):
                self.client.force_login(self.superuser)
                response = self.client.get(
                    reverse('backup_download', kwargs={'name': 'backup-20260101T000000Z'})
                )
                self.assertEqual(response.status_code, 200)
                archive = zipfile.ZipFile(io.BytesIO(b''.join(response.streaming_content)))
                self.assertIn('backup-20260101T000000Z/db.sqlite3', archive.namelist())
                self.assertIn('backup-20260101T000000Z/manifest.json', archive.namelist())
                # Unknown / malformed names never reach the filesystem.
                self.assertEqual(
                    self.client.get(reverse('backup_download', kwargs={'name': 'backup-missing'})).status_code,
                    404,
                )
                self.assertEqual(
                    self.client.get(reverse('backup_download', kwargs={'name': 'evil'})).status_code,
                    404,
                )
                # A non-superuser cannot download even a real backup.
                self.client.force_login(self.staff)
                self.assertEqual(
                    self.client.get(
                        reverse('backup_download', kwargs={'name': 'backup-20260101T000000Z'})
                    ).status_code,
                    403,
                )

    def test_superuser_can_create_backup_from_the_web(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            live_db = root / 'live.sqlite3'
            conn = sqlite3.connect(live_db)
            conn.execute('CREATE TABLE t (id INTEGER)')
            conn.commit()
            conn.close()
            media = root / 'media'
            media.mkdir()
            with mock.patch.dict(os.environ, {'P0B_BACKUP_ROOT': str(root / 'backups')}):
                # Force the SQLite branch on every CI engine: on the Postgres
                # job db_engine() would otherwise drive a real pg_dump of the
                # test database (and produce db.dump, not db.sqlite3).
                with mock.patch.object(bak, 'db_engine', return_value='sqlite'), \
                        mock.patch.object(bak, 'sqlite_path', return_value=live_db):
                    with override_settings(MEDIA_ROOT=str(media)):
                        self.client.force_login(self.superuser)
                        response = self.client.post(reverse('backup_home'))
            self.assertEqual(response.status_code, 200)
            self.assertContains(response, 'ব্যাকআপ তৈরি হয়েছে')
            created = sorted((root / 'backups').iterdir())
            self.assertEqual(len(created), 1)
            self.assertTrue((created[0] / 'db.sqlite3').is_file())
            self.assertContains(response, created[0].name)
