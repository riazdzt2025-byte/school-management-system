"""Regression tests for the Vercel deployment (docs/VERCEL_DEPLOY_BN.md).

The Vercel arrangement is unusual for this project: the app runs as a
*serverless function*, there is no boot script, no writable disk and no
persistent process. These tests pin the pieces that make that shape work and
that are easy to break silently:

* ``vercel.json`` wires the build, the function's bundled static files and the
  catch-all rewrite;
* the build script is valid shell and runs ``collectstatic``;
* ``api/index.py`` exports a WSGI ``app`` and bootstraps the demo database;
* the settings module chooses production vs demo from the environment and
  refuses to boot with neither (instead of serving a 500 on every page);
* Vercel's own host names are trusted for Host/CSRF validation, which is what
  keeps login working on rotating deployment URLs.

Everything here uses throwaway paths and fictional demo data. No real
database, bucket or deployment is touched.
"""
import ast
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase

from school_system.settings import vercel_hostnames

BASE_DIR = Path(settings.BASE_DIR)

#: Environment variables that would make these tests depend on the machine
#: they run on. Cleared before each subprocess, then set deliberately.
_HERMETIC_ENV = (
    'DATABASE_URL',
    'VERCEL',
    'VERCEL_DEMO',
    'VERCEL_DEMO_DB',
    'VERCEL_URL',
    'VERCEL_BRANCH_URL',
    'VERCEL_PROJECT_PRODUCTION_URL',
    'ALLOWED_HOSTS',
    'CSRF_TRUSTED_ORIGINS',
    'DEBUG',
    'SECRET_KEY',
    'LOCAL_SERVER',
    'USE_S3',
    'MEDIA_ROOT',
    'STATIC_ROOT',
    'TRUST_FORWARDED_PROTO',
    'USE_X_FORWARDED_HOST',
    'MAILERS_BACKEND',
    'P0B_BACKUP_ROOT',
    'DJANGO_SETTINGS_MODULE',
    'DEMO_MODE',
)


def _clean_env(**overrides):
    env = {k: v for k, v in os.environ.items() if k not in _HERMETIC_ENV}
    env.update({k: str(v) for k, v in overrides.items()})
    return env


def _run_python(code, **env_overrides):
    return subprocess.run(
        [sys.executable, '-c', code],
        cwd=str(BASE_DIR),
        env=_clean_env(**env_overrides),
        capture_output=True,
        text=True,
        timeout=180,
    )


class VercelConfigFilesTests(SimpleTestCase):
    def test_vercel_json_builds_and_routes_to_the_wsgi_function(self):
        config = json.loads((BASE_DIR / 'vercel.json').read_text(encoding='utf-8'))

        self.assertEqual(config['buildCommand'], 'bash scripts/vercel_build.sh')
        # Every request (static handled inside Django by WhiteNoise) has to end
        # up at the one function Vercel builds.
        self.assertEqual(
            [(r['source'], r['destination']) for r in config['rewrites']],
            [('/(.*)', '/api/index.py')],
        )
        function = config['functions']['api/index.py']
        # collectstatic runs in the build; the output only survives the trip to
        # the runtime if it is explicitly bundled with the function.
        self.assertIn('staticfiles/**', function['includeFiles'])

    def test_build_script_is_valid_shell_and_collects_static(self):
        script = BASE_DIR / 'scripts' / 'vercel_build.sh'
        self.assertTrue(os.access(script, os.X_OK), 'vercel_build.sh is not executable')
        result = subprocess.run(['bash', '-n', str(script)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        body = script.read_text(encoding='utf-8')
        self.assertIn('collectstatic --noinput', body)
        # Migrations must stay opt-in: a build racing live traffic is not a
        # migration strategy.
        self.assertIn('VERCEL_RUN_MIGRATIONS', body)

    def test_entry_point_exports_wsgi_app(self):
        source = (BASE_DIR / 'api' / 'index.py').read_text(encoding='utf-8')
        tree = ast.parse(source)
        assigned = {
            target.id
            for node in tree.body
            if isinstance(node, ast.Assign)
            for target in node.targets
            if isinstance(target, ast.Name)
        }
        self.assertIn('app', assigned)
        self.assertIn("school_system.vercel_settings", source)


class VercelHostnameTests(SimpleTestCase):
    def test_published_host_names_are_trusted_and_deduplicated(self):
        hosts = vercel_hostnames({
            'VERCEL_PROJECT_PRODUCTION_URL': 'school.vercel.app',
            'VERCEL_BRANCH_URL': 'school-git-main-team.vercel.app',
            'VERCEL_URL': 'school-abc123-team.vercel.app',
        })
        self.assertEqual(
            hosts,
            [
                'school.vercel.app',
                'school-git-main-team.vercel.app',
                'school-abc123-team.vercel.app',
            ],
        )
        self.assertEqual(len(hosts), len(set(hosts)))

    def test_scheme_prefix_and_trailing_path_are_stripped(self):
        hosts = vercel_hostnames({'VERCEL_URL': 'https://school.vercel.app/'})
        self.assertEqual(hosts, ['school.vercel.app'])

    def test_anything_that_is_not_a_hostname_is_ignored(self):
        self.assertEqual(vercel_hostnames({}), [])
        self.assertEqual(vercel_hostnames({'VERCEL_URL': '   '}), [])
        self.assertEqual(vercel_hostnames({'VERCEL_URL': '*.vercel.app'}), [])
        self.assertEqual(
            vercel_hostnames({'VERCEL_URL': 'evil.example.com/path?x=1'}),
            ['evil.example.com'],
        )


class VercelSettingsModeTests(SimpleTestCase):
    """The settings module has to fail loudly, never half-configured."""

    def test_no_database_and_no_demo_flag_refuses_to_boot(self):
        result = _run_python('import school_system.vercel_settings')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('docs/VERCEL_DEPLOY_BN.md', result.stderr)
        self.assertIn('DATABASE_URL', result.stderr)

    def test_demo_mode_uses_a_throwaway_sqlite_database_and_trusts_vercel_hosts(self):
        code = '\n'.join([
            'import os',
            'os.environ["DJANGO_SETTINGS_MODULE"] = "school_system.vercel_settings"',
            'import school_system.vercel_settings as v',
            'from django.conf import settings',
            'print(v.DEMO_MODE)',
            'print(settings.DATABASES["default"]["ENGINE"])',
            'print(settings.DATABASES["default"]["NAME"])',
            'print(settings.MEDIA_ROOT)',
            'print(settings.ALLOWED_HOSTS)',
            'print(settings.CSRF_TRUSTED_ORIGINS)',
            'print(settings.SECURE_PROXY_SSL_HEADER)',
        ])
        with tempfile.TemporaryDirectory() as tmp:
            db_path = str(Path(tmp) / 'demo.sqlite3')
            result = _run_python(
                code,
                VERCEL='1',
                VERCEL_DEMO='1',
                VERCEL_DEMO_DB=db_path,
                VERCEL_URL='school-abc123-team.vercel.app',
                DEBUG='True',
            )
        self.assertEqual(result.returncode, 0, result.stderr)
        lines = result.stdout.strip().splitlines()
        self.assertEqual(lines[0], 'True')  # demo mode
        self.assertEqual(lines[1], 'django.db.backends.sqlite3')
        self.assertTrue(lines[2].endswith('demo.sqlite3'))
        self.assertEqual(lines[3], '/tmp/vercel-media')  # read-only FS elsewhere
        self.assertIn('school-abc123-team.vercel.app', lines[4])
        self.assertIn('https://school-abc123-team.vercel.app', lines[5])
        self.assertIn('https', lines[6])

    def test_database_url_wins_over_the_demo_switch(self):
        code = '\n'.join([
            'import os',
            'os.environ["DJANGO_SETTINGS_MODULE"] = "school_system.vercel_settings"',
            'import school_system.vercel_settings as v',
            'from django.conf import settings',
            'print(v.DEMO_MODE)',
            'print(settings.DATABASES["default"]["ENGINE"])',
        ])
        result = _run_python(
            code,
            DATABASE_URL='postgres://user:pass@db.example.invalid:5432/school',
            VERCEL_DEMO='1',
            DEBUG='False',
            SECRET_KEY='vercel-test-only-secret',
            ALLOWED_HOSTS='school.example.invalid',
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip().splitlines()[0], 'False')
        self.assertIn('postgresql', result.stdout)


class VercelEntryPointSmokeTests(SimpleTestCase):
    """Import the real function and serve a page through it, once.

    This is the check that would have caught "the deployment builds but every
    request is a 500": it runs the same module Vercel runs (``api/index.py``),
    lets it bootstrap the demo database, and calls the exported WSGI callable
    with a plain WSGI environ — no test client shortcuts.
    """

    def test_function_serves_the_login_page_after_bootstrapping_demo_data(self):
        code = '''
import sys
from wsgiref.util import setup_testing_defaults

import api.index as entry

captured = {}


def start_response(status, headers, exc_info=None):
    captured["status"] = status


environ = {}
setup_testing_defaults(environ)
environ.update({
    "REQUEST_METHOD": "GET",
    "PATH_INFO": "/login/",
    "SCRIPT_NAME": "",
    "QUERY_STRING": "",
    "HTTP_HOST": "school-abc123-team.vercel.app",
    "SERVER_NAME": "school-abc123-team.vercel.app",
    "wsgi.url_scheme": "https",
})
body = b"".join(entry.app(environ, start_response))
print(captured["status"])
print(len(body))
'''
        with tempfile.TemporaryDirectory() as tmp:
            result = _run_python(
                code,
                VERCEL='1',
                VERCEL_DEMO='1',
                VERCEL_DEMO_DB=str(Path(tmp) / 'demo.sqlite3'),
                VERCEL_URL='school-abc123-team.vercel.app',
                DEBUG='True',
            )
        self.assertEqual(result.returncode, 0, result.stderr)
        status, length = result.stdout.strip().splitlines()[-2:]
        self.assertIn('200', status)
        self.assertGreater(int(length), 0)
