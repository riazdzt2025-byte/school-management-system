"""Exit criteria for the internet-free (office/LAN) arrangement.

Two different promises are tested here, and they must not be confused:

1. **The app works on the office computer.** `LOCAL_SERVER=True` makes the app
   answer to a LAN address over plain http, keeps student photos on that
   machine's disk, and must never be the mode a cloud build deploys.
2. **The app does NOT work without the server.** The browser gets a Bengali
   "no connection" page so the staff know to fall back to paper, and the
   service worker caches that one page and *nothing else* — no student record,
   no marks page, no form data ever sits in a device cache. If any of this
   drifts, a half-offline system starts looking like a working one, which is a
   worse failure than an honest error page.

The command-line tests run `offline_setup` against a temporary BASE_DIR and a
temporary SQLite file, so no real database, `.env` or media folder is touched.
"""
import os
import pathlib
import re
import subprocess
import sys
import tempfile
from unittest import mock

from django.conf import settings
from django.core.checks import Tags, run_checks
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from .checks import (
    _is_lan_host,
    check_local_server_mode,
    check_local_server_not_public,
)

REPO_ROOT = pathlib.Path(settings.BASE_DIR)


# ---------------------------------------------------------------------------
# LOCAL_SERVER: the settings and deploy guards
# ---------------------------------------------------------------------------

class LanHostDetectionTests(SimpleTestCase):
    def test_lan_addresses_are_recognised(self):
        for host in ('192.168.0.10', '10.1.2.3', '172.16.5.9', '127.0.0.1',
                     'localhost', 'office-pc.local', 'server.lan', '::1'):
            with self.subTest(host=host):
                self.assertTrue(_is_lan_host(host))

    def test_public_hosts_are_not_lan(self):
        for host in ('school.example.com', 'myschool.edu.bd',
                     'school-management-system.onrender.com', '8.8.8.8'):
            with self.subTest(host=host):
                self.assertFalse(_is_lan_host(host))

    def test_blank_is_not_a_lan_host(self):
        # '' and '*' are handled by the caller; they are not names.
        self.assertFalse(_is_lan_host(''))
        self.assertFalse(_is_lan_host('*'))


class LocalServerCheckTests(SimpleTestCase):
    """students.W016 (every check) and students.E017 (deploy check only)."""

    @override_settings(LOCAL_SERVER=False)
    def test_off_mode_is_silent(self):
        self.assertEqual(list(check_local_server_mode()), [])
        self.assertEqual(list(check_local_server_not_public()), [])

    @override_settings(LOCAL_SERVER=True, MEDIA_IS_REMOTE=False,
                       DEBUG=False, ALLOWED_HOSTS=['192.168.0.10', 'office-pc.local'])
    def test_on_mode_warns_and_explains_what_it_relaxed(self):
        issues = list(check_local_server_mode())
        self.assertEqual([issue.id for issue in issues], ['students.W016'])
        message = issues[0].msg
        self.assertIn('LAN', message)
        self.assertIn("computer's disk", message)
        # A LAN-only install is a warning in plain `check` ...
        self.assertIn('students.W016', {
            issue.id for issue in run_checks(tags=[Tags.compatibility])
        })
        # ... but the deploy check accepts it: no public host is configured.
        self.assertEqual(list(check_local_server_not_public()), [])

    @override_settings(LOCAL_SERVER=True, DEBUG=False,
                       ALLOWED_HOSTS=['school.example.com', '192.168.0.10'])
    def test_public_host_with_lan_mode_is_a_deploy_error(self):
        issues = list(check_local_server_not_public())
        self.assertEqual([issue.id for issue in issues], ['students.E017'])
        self.assertIn('school.example.com', issues[0].msg)
        self.assertNotIn('192.168.0.10', issues[0].msg)

    @override_settings(LOCAL_SERVER=True, DEBUG=False, ALLOWED_HOSTS=['*'])
    def test_wildcard_hosts_are_not_treated_as_public_here(self):
        # E016 (DEBUG=False + '*') is the guard for that; E017 is about names.
        self.assertEqual(list(check_local_server_not_public()), [])

    def test_media_durability_warning_is_silent_in_lan_mode(self):
        from .checks import check_media_storage_durable

        with override_settings(LOCAL_SERVER=True, MEDIA_IS_REMOTE=False, DEBUG=False):
            self.assertEqual(list(check_media_storage_durable()), [])
        with override_settings(LOCAL_SERVER=False, MEDIA_IS_REMOTE=False, DEBUG=False):
            ids = [issue.id for issue in check_media_storage_durable()]
            self.assertEqual(ids, ['students.W010'])


class LocalServerSettingsBootTests(SimpleTestCase):
    """Settings are evaluated in fresh processes, exactly as on the office PC."""

    def boot(self, **env_overrides):
        import json

        env = os.environ.copy()
        for key in ('DEBUG', 'SECRET_KEY', 'LOCAL_SERVER', 'ALLOWED_HOSTS',
                    'ALLOW_LOCAL_DEV_KEY', 'TIME_ZONE', 'OFFLINE_SHELL'):
            env.pop(key, None)
        env.update(env_overrides)
        probe = (
            'import json, django; django.setup();'
            'from django.conf import settings as s;'
            'print("RESULT" + json.dumps({'
            '"local": s.LOCAL_SERVER, "debug": s.DEBUG,'
            '"redirect": s.SECURE_SSL_REDIRECT, "session_secure": s.SESSION_COOKIE_SECURE,'
            '"csrf_secure": s.CSRF_COOKIE_SECURE, "offline": s.OFFLINE_SHELL_ENABLED,'
            '"tz": str(s.TIME_ZONE), "media_remote": s.MEDIA_IS_REMOTE,'
            '}))'
        )
        return subprocess.run(
            [sys.executable, '-c', probe], cwd=str(REPO_ROOT), env=env,
            capture_output=True, text=True, timeout=120,
        )

    @staticmethod
    def parsed(completed):
        for line in completed.stdout.splitlines():
            if line.startswith('RESULT'):
                import json
                return json.loads(line[len('RESULT'):])
        raise AssertionError(
            f'probe did not report settings\nstdout={completed.stdout}\nstderr={completed.stderr}'
        )

    def test_lan_mode_turns_off_https_and_secure_cookies(self):
        completed = self.boot(
            LOCAL_SERVER='True', DEBUG='False',
            SECRET_KEY='lan-mode-test-key-not-a-real-secret-0123456789',
            ALLOWED_HOSTS='192.168.0.10,office-pc.local',
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        values = self.parsed(completed)
        self.assertTrue(values['local'])
        self.assertFalse(values['debug'])
        # No certificate on a LAN address: a redirect/Secure cookie = login loop.
        self.assertFalse(values['redirect'])
        self.assertFalse(values['session_secure'])
        self.assertFalse(values['csrf_secure'])
        self.assertFalse(values['media_remote'])

    def test_lan_mode_refuses_the_development_secret_key(self):
        completed = self.boot(LOCAL_SERVER='True', DEBUG='False')
        self.assertNotEqual(completed.returncode, 0)
        self.assertIn('SECRET_KEY is using the default fallback', completed.stderr)
        self.assertIn('offline_setup', completed.stderr)

    def test_development_key_can_be_accepted_explicitly_for_a_demo_install(self):
        completed = self.boot(
            LOCAL_SERVER='True', DEBUG='False', ALLOW_LOCAL_DEV_KEY='1',
            ALLOWED_HOSTS='*',
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertTrue(self.parsed(completed)['local'])

    def test_cloud_defaults_are_unchanged(self):
        """The production posture must survive this feature untouched."""
        completed = self.boot(
            DEBUG='False',
            SECRET_KEY='cloud-test-key-not-a-real-secret-0123456789abcdef',
            ALLOWED_HOSTS='school.example.com',
            USE_S3='True', AWS_STORAGE_BUCKET_NAME='ci-bucket',
            AWS_ACCESS_KEY_ID='ci', AWS_SECRET_ACCESS_KEY='ci',
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        values = self.parsed(completed)
        self.assertFalse(values['local'])
        self.assertTrue(values['redirect'])
        self.assertTrue(values['session_secure'])
        self.assertTrue(values['csrf_secure'])

    def test_clock_defaults_to_dhaka_and_can_be_overridden(self):
        completed = self.boot(DEBUG='True')
        self.assertEqual(self.parsed(completed)['tz'], 'Asia/Dhaka')
        completed = self.boot(DEBUG='True', TIME_ZONE='UTC')
        self.assertEqual(self.parsed(completed)['tz'], 'UTC')


# ---------------------------------------------------------------------------
# "Today" means today in Dhaka, not yesterday in UTC
# ---------------------------------------------------------------------------

class DhakaLocalDateTests(TestCase):
    """After 6pm Dhaka time, UTC is still the previous day.

    Before this, every `date` field filled in from the server (attendance
    dates, receipt years, the "last 30 days" windows) could be a day off for
    the whole evening shift.
    """

    def test_server_clock_is_dhaka_time(self):
        self.assertEqual(str(settings.TIME_ZONE), 'Asia/Dhaka')

    def test_late_evening_dhaka_is_still_the_same_dhaka_date(self):
        import datetime

        from django.utils import timezone

        utc_evening = datetime.datetime(2026, 3, 10, 19, 30, tzinfo=datetime.timezone.utc)
        with mock.patch('django.utils.timezone.now', return_value=utc_evening):
            # 19:30 UTC on 10 March is 01:30 on 11 March in Dhaka.
            self.assertEqual(timezone.localdate(), datetime.date(2026, 3, 11))

    def test_views_have_no_utc_date_today_left(self):
        """`date.today()` ignores TIME_ZONE entirely — it must not be used."""
        source = (REPO_ROOT / 'students' / 'views.py').read_text(encoding='utf-8')
        self.assertNotIn('date.today()', source)


# ---------------------------------------------------------------------------
# The offline page and the service worker
# ---------------------------------------------------------------------------

INTERNAL_LINK_RE = re.compile(r'(?:href|src)="([^"]+)"')


class OfflinePageTests(TestCase):
    """The page itself. TestCase because the app's context processor reads the
    branding row; the page must still render on a database that has no data."""

    def test_page_is_public_and_needs_no_session(self):
        response = self.client.get(reverse('offline_page'))
        self.assertEqual(response.status_code, 200)
        html = response.content.decode()
        self.assertIn('স্কুল সার্ভারের সঙ্গে সংযোগ নেই', html)
        self.assertIn('No connection to the school server', html)

    def test_page_is_self_contained(self):
        """It renders with no server, so it may not load any external resource."""
        html = self.client.get(reverse('offline_page')).content.decode()
        targets = INTERNAL_LINK_RE.findall(html)
        self.assertEqual(targets, [], f'offline page loads resources: {targets}')
        self.assertNotIn('<link', html)
        self.assertNotIn('<script src', html)

    def test_page_carries_no_school_data(self):
        html = self.client.get(reverse('offline_page')).content.decode()
        for marker in ('csrfmiddlewaretoken', 'student_id', 'Roll', 'GPA'):
            with self.subTest(marker=marker):
                self.assertNotIn(marker, html)

    def test_page_tells_the_staff_to_write_on_paper(self):
        html = self.client.get(reverse('offline_page')).content.decode()
        self.assertIn('কাগজে লিখে রাখুন', html)
        self.assertIn('আবার চেষ্টা করুন', html)

    def test_page_is_not_indexed(self):
        response = self.client.get(reverse('offline_page'))
        self.assertContains(response, 'name="robots" content="noindex, nofollow"')


class ServiceWorkerTests(TestCase):
    """The worker script and the pages that register it (the login page reads
    the branding row, so this needs the test database)."""

    def _worker(self):
        response = self.client.get(reverse('offline_service_worker'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'application/javascript')
        self.assertEqual(response['Service-Worker-Allowed'], '/')
        self.assertIn('no-store', response['Cache-Control'])
        return response.content.decode()

    @override_settings(OFFLINE_SHELL_ENABLED=False)
    def test_disabled_by_default(self):
        script = self._worker()
        self.assertIn('var OFFLINE_ENABLED = false;', script)
        # A browser that saw an enabled install must not keep serving it.
        self.assertIn('unregister', script)

    @override_settings(OFFLINE_SHELL_ENABLED=True)
    def test_enabled_worker_caches_only_the_offline_page(self):
        script = self._worker()
        self.assertIn('var OFFLINE_ENABLED = true;', script)
        # Exactly one cache.add — the offline page — and no other caching call.
        self.assertEqual(script.count('cache.add('), 1)
        self.assertIn("cache.add(new Request(OFFLINE_URL", script)
        self.assertNotIn('cache.put(', script)
        # Never cache a POST, an API response or a sub-resource.
        self.assertIn("request.method !== 'GET'", script)
        self.assertIn("request.mode !== 'navigate'", script)

    @override_settings(OFFLINE_SHELL_ENABLED=True)
    def test_worker_never_retries_a_form_post(self):
        script = self._worker()
        fetch_block = script[script.index("self.addEventListener('fetch'"):]
        self.assertNotIn("method: 'POST'", fetch_block)
        self.assertIn('return;', fetch_block)

    @override_settings(OFFLINE_SHELL_ENABLED=True)
    def test_login_page_registers_the_worker_when_enabled(self):
        page = self.client.get(reverse('login'))
        self.assertEqual(page.status_code, 200)
        self.assertIn(reverse('offline_service_worker'), page.content.decode())

    @override_settings(OFFLINE_SHELL_ENABLED=False)
    def test_login_page_does_not_register_when_disabled(self):
        page = self.client.get(reverse('login'))
        self.assertNotIn(
            f"navigator.serviceWorker.register('{reverse('offline_service_worker')}'",
            page.content.decode(),
        )

    def test_worker_served_at_the_domain_root(self):
        """A worker under /static/ would only control /static/ pages."""
        self.assertEqual(reverse('offline_service_worker'), '/sw.js')
        self.assertEqual(reverse('offline_page'), '/offline/')


# ---------------------------------------------------------------------------
# local assets: an office PC with no internet cannot fetch a CDN
# ---------------------------------------------------------------------------

class LocalAssetTests(TestCase):
    def test_login_page_has_no_third_party_assets(self):
        html = self.client.get(reverse('login')).content.decode()
        for host in ('cdnjs.cloudflare.com', 'fonts.googleapis.com', 'unpkg.com',
                     'jsdelivr.net'):
            with self.subTest(host=host):
                self.assertNotIn(host, html)

    def test_public_admission_pages_are_self_hosted_too(self):
        """The counter screen is often the only browser in the school office."""
        for name in ('public_admission_form.html', 'public_admission_status.html',
                     'public_admission_success.html'):
            source = (pathlib.Path(settings.BASE_DIR) / 'students' / 'templates'
                      / 'students' / name).read_text(encoding='utf-8')
            with self.subTest(template=name):
                self.assertNotIn('cdnjs.cloudflare.com', source)
                self.assertNotIn('fonts.googleapis.com', source)
                self.assertIn("students/vendor/bootstrap/css/bootstrap.min.css", source)
                self.assertIn("students/vendor/bootstrap-icons/bootstrap-icons.min.css", source)
                self.assertIn("students/vendor/fonts/fonts.css", source)

    def test_every_template_that_loads_bootstrap_loads_it_locally(self):
        templates = (pathlib.Path(settings.BASE_DIR) / 'students' / 'templates').rglob('*.html')
        offenders = []
        for template in templates:
            source = template.read_text(encoding='utf-8')
            if 'cdnjs.cloudflare.com' in source or 'fonts.googleapis.com' in source:
                offenders.append(str(template.relative_to(REPO_ROOT)))
        self.assertEqual(offenders, [])


# ---------------------------------------------------------------------------
# `manage.py offline_setup` — the one-time office configuration
# ---------------------------------------------------------------------------

class OfflineSetupEnvTests(SimpleTestCase):
    """Writes only a temporary .env; never touches the repo's own file."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = pathlib.Path(self.tmp.name)
        patcher = mock.patch.object(settings, 'BASE_DIR', self.base)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.env_path = self.base / '.env'

    def _run(self, **kwargs):
        call_command('offline_setup', '--write-env', **kwargs)
        return self.env_path.read_text(encoding='utf-8')

    @staticmethod
    def _values(text):
        result = {}
        for line in text.splitlines():
            if line and not line.startswith('#') and '=' in line:
                key, value = line.split('=', 1)
                result[key] = value
        return result

    def test_writes_a_lan_install_with_its_own_key(self):
        values = self._values(self._run())
        self.assertEqual(values['LOCAL_SERVER'], 'True')
        self.assertEqual(values['DEBUG'], 'False')
        self.assertEqual(values['OFFLINE_SHELL'], 'True')
        self.assertEqual(values['TIME_ZONE'], 'Asia/Dhaka')
        self.assertEqual(values['ALLOWED_HOSTS'], '*')
        self.assertGreaterEqual(len(values['SECRET_KEY']), 50)
        self.assertNotIn('django-insecure-', values['SECRET_KEY'])

    def test_rerun_is_idempotent(self):
        first = self._run()
        second = self._run()
        self.assertEqual(first, second)

    def test_force_generates_a_new_key(self):
        first = self._values(self._run())['SECRET_KEY']
        second = self._values(self._run(force=True))['SECRET_KEY']
        self.assertNotEqual(first, second)

    def test_static_root_is_written_so_css_survives_an_update(self):
        values = self._values(self._run())
        self.assertTrue(values['STATIC_ROOT'].endswith('staticfiles'))
        self.assertTrue(
            pathlib.Path(values['STATIC_ROOT']).is_absolute(),
            'STATIC_ROOT must be absolute: a relative path would resolve '
            'against whatever directory the server was started from',
        )

    def test_pinned_lan_host_is_written_with_its_csrf_origin(self):
        values = self._values(self._run(lan_host=['192.168.0.10']))
        self.assertEqual(values['ALLOWED_HOSTS'], '192.168.0.10')
        self.assertEqual(values['CSRF_TRUSTED_ORIGINS'], 'http://192.168.0.10')

    def test_an_existing_real_key_is_kept(self):
        self.env_path.write_text(
            'SECRET_KEY=an-existing-real-key-that-must-survive-the-write\nDEBUG=True\n',
            encoding='utf-8',
        )
        values = self._values(self._run())
        self.assertEqual(
            values['SECRET_KEY'], 'an-existing-real-key-that-must-survive-the-write'
        )
        # Only the offline block's own switches are overridden.
        self.assertEqual(values['DEBUG'], 'False')
        self.assertEqual(values['LOCAL_SERVER'], 'True')
        self.assertEqual(
            len([line for line in self.env_path.read_text().splitlines()
                 if line.startswith('SECRET_KEY=')]), 1,
        )

    def test_a_cloud_style_placeholder_is_treated_as_a_real_key(self):
        """`.env.example`'s SECRET_KEY=change-me... is not a Django dev key.

        Replacing it silently would be a surprise, so it is kept like any other
        configured key and --force is required to generate a new one.
        """
        self.env_path.write_text('SECRET_KEY=change-me-to-a-long-random-string\n', encoding='utf-8')
        self.assertEqual(
            self._values(self._run())['SECRET_KEY'], 'change-me-to-a-long-random-string'
        )
        forced = self._values(self._run(force=True))['SECRET_KEY']
        self.assertNotEqual(forced, 'change-me-to-a-long-random-string')
        self.assertGreaterEqual(len(forced), 50)


class OfflineSetupCommandTests(TestCase):
    """The setup path itself, against a disposable database and media folder."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = pathlib.Path(self.tmp.name)

    def _setup(self, **kwargs):
        """Run offline_setup with its static output inside the temp folder.

        BASE_DIR is NOT patched here: at DEBUG=False the manifest static
        storage re-reads settings.STATIC_ROOT on every file, so the override
        has to be on STATIC_ROOT itself. `.env` is redirected by patching the
        command's own path helper, so the repo's real .env is never touched.
        """
        env_path = self.base / '.env'
        with mock.patch.object(settings, 'STATIC_ROOT', self.base / 'staticfiles'), \
                mock.patch(
                    'students.management.commands.offline_setup.Command._env_path',
                    lambda command: env_path,
                ), \
                mock.patch.dict('os.environ', {'DJANGO_SUPERUSER_USERNAME': ''}, clear=False):
            call_command('offline_setup', verbosity=0, **kwargs)
        return self.base / 'staticfiles'

    def test_full_setup_migrates_creates_the_admin_and_collects_static(self):
        from django.contrib.auth import get_user_model
        from django.contrib.staticfiles import finders

        called = []
        real_call_command = call_command

        def recording(name, *args, **kwargs):
            called.append(name)
            return real_call_command(name, *args, **kwargs)

        with mock.patch('students.management.commands.offline_setup.call_command',
                        side_effect=recording):
            self._setup(username='officeadmin', password='paper-fallback-2026')

        self.assertTrue((self.base / '.env').exists())
        # DEBUG=False serves collected, hashed assets: without this the office
        # screens would load with no CSS.
        self.assertIn('migrate', called)
        self.assertIn('collectstatic', called)
        self.assertTrue(
            finders.find('students/vendor/bootstrap/css/bootstrap.min.css'),
            'the vendored Bootstrap must ship with the app',
        )
        self.assertTrue(
            get_user_model().objects.filter(username='officeadmin', is_superuser=True).exists()
        )

    def test_a_second_run_does_not_duplicate_or_change_anything(self):
        from django.contrib.auth import get_user_model

        self._setup(username='officeadmin', password='paper-fallback-2026')
        first_env = (self.base / '.env').read_text()
        self._setup(username='officeadmin')
        second_env = (self.base / '.env').read_text()
        self.assertEqual(first_env, second_env)
        self.assertEqual(
            get_user_model().objects.filter(is_superuser=True).count(), 1
        )

    def test_refuses_to_touch_a_remote_database(self):
        from django.core.management.base import CommandError

        with mock.patch('students.management.commands.offline_setup._local_database',
                        return_value=False):
            with self.assertRaises(CommandError) as caught:
                call_command('offline_setup', verbosity=0)
        self.assertIn('NOT on this computer', str(caught.exception))
        self.assertFalse((self.base / '.env').exists())


class ServeLocalCommandTests(SimpleTestCase):
    def test_missing_waitress_is_an_actionable_error(self):
        from django.core.management.base import CommandError

        with mock.patch.dict(sys.modules, {'waitress': None}):
            with self.assertRaises(CommandError) as caught:
                call_command('serve_local', verbosity=0)
        self.assertIn('pip install waitress', str(caught.exception))

    def test_lan_addresses_never_include_loopback(self):
        from .management.commands.serve_local import lan_addresses

        for address in lan_addresses():
            self.assertFalse(address.startswith('127.'))

    def test_start_scripts_exist_and_use_serve_local(self):
        for name in ('start_local.sh', 'start_local.bat'):
            path = REPO_ROOT / 'scripts' / name
            with self.subTest(script=name):
                self.assertTrue(path.exists())
                self.assertIn('serve_local', path.read_text(encoding='utf-8'))
