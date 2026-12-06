"""Deployment settings guards (SEC session-02, task 1 audit).

The settings module already refuses to boot with the fallback SECRET_KEY when
DEBUG=False. These tests lock the companion rule: DEBUG=False with the
wildcard ALLOWED_HOSTS fallback (the dev default) must surface as a deploy
Error so the build gate fails before the app ships with Host-header
validation disabled.

Also locks the Render "Bad Request (400)" fix: a second service
(school-management-system-1-47lx) returned HTTP 400 for every visitor
because its ALLOWED_HOSTS did not contain its own hostname — the value had
been copied from the production service (…-27mn…) / pasted as a full URL.
settings.py now cleans pasted entries to bare hostnames and always appends
the RENDER_EXTERNAL_HOSTNAME / RENDER_EXTERNAL_URL that Render sets
automatically, so a stale manual value can no longer lock a service out.
"""
import json
import os
import subprocess
import sys

from django.conf import settings
from django.core.checks import Tags, run_checks
from django.test import SimpleTestCase, override_settings

from school_system.settings import _clean_allowed_host, _clean_csrf_origin

from .checks import check_production_allowed_hosts_explicit


class ProductionAllowedHostsCheckTests(SimpleTestCase):
    """students.E016 — wildcard ALLOWED_HOSTS with DEBUG=False is an Error."""

    @override_settings(DEBUG=False, ALLOWED_HOSTS=['*'])
    def test_wildcard_hosts_flagged_as_error(self):
        issues = list(check_production_allowed_hosts_explicit())
        self.assertEqual([issue.id for issue in issues], ['students.E016'])

    @override_settings(DEBUG=False, ALLOWED_HOSTS=['school.example.com', 'myschool.edu.bd'])
    def test_explicit_hosts_pass(self):
        self.assertEqual(list(check_production_allowed_hosts_explicit()), [])

    @override_settings(DEBUG=False, ALLOWED_HOSTS=['.onrender.com'])
    def test_subdomain_wildcard_is_not_the_catch_all(self):
        # Django's own documented pattern: a leading dot matches subdomains,
        # which is an explicit host choice, not the catch-all '*'.
        self.assertEqual(list(check_production_allowed_hosts_explicit()), [])

    @override_settings(DEBUG=True, ALLOWED_HOSTS=['*'])
    def test_development_wildcard_is_fine(self):
        # DEBUG=True keeps the previous dev/preview behaviour entirely.
        self.assertEqual(list(check_production_allowed_hosts_explicit()), [])

    @override_settings(DEBUG=False, ALLOWED_HOSTS=['*'])
    def test_error_reaches_the_security_system_checks(self):
        ids = {
            issue.id
            for issue in run_checks(tags=[Tags.security], include_deployment_checks=True)
        }
        self.assertIn('students.E016', ids)


class CleanAllowedHostTests(SimpleTestCase):
    """Pasted dashboard values are normalized to bare hostname patterns."""

    def test_bare_hostname_passes_through(self):
        self.assertEqual(
            _clean_allowed_host('school-management-system-1-47lx.onrender.com'),
            'school-management-system-1-47lx.onrender.com',
        )

    def test_full_url_with_scheme_and_slash_is_stripped(self):
        # The exact DEMO_URL-style paste that caused the live HTTP 400.
        self.assertEqual(
            _clean_allowed_host('https://school-management-system-1-47lx.onrender.com/'),
            'school-management-system-1-47lx.onrender.com',
        )

    def test_url_with_path_and_port(self):
        self.assertEqual(
            _clean_allowed_host('https://example.com:8443/login/'),
            'example.com',
        )
        self.assertEqual(_clean_allowed_host('example.com:8000'), 'example.com')

    def test_wildcard_forms(self):
        self.assertEqual(_clean_allowed_host('*'), '*')
        self.assertEqual(_clean_allowed_host('.onrender.com'), '.onrender.com')
        # Django's subdomain wildcard is a leading dot, not "*.".
        self.assertEqual(_clean_allowed_host('*.onrender.com'), '.onrender.com')

    def test_case_whitespace_and_empty(self):
        self.assertEqual(_clean_allowed_host('  Example.COM '), 'example.com')
        self.assertEqual(_clean_allowed_host(''), '')
        self.assertEqual(_clean_allowed_host('   '), '')


class CleanCsrfOriginTests(SimpleTestCase):
    """CSRF origins are normalized to scheme://host (no slash/path)."""

    def test_trailing_slash_dropped(self):
        self.assertEqual(
            _clean_csrf_origin('https://school-management-system-1-47lx.onrender.com/'),
            'https://school-management-system-1-47lx.onrender.com',
        )

    def test_bare_hostname_gets_https_scheme(self):
        self.assertEqual(
            _clean_csrf_origin('school-management-system-1-47lx.onrender.com'),
            'https://school-management-system-1-47lx.onrender.com',
        )

    def test_path_dropped_and_subdomain_wildcard_kept(self):
        self.assertEqual(
            _clean_csrf_origin('https://example.com/login'),
            'https://example.com',
        )
        self.assertEqual(
            _clean_csrf_origin('https://*.onrender.com'),
            'https://*.onrender.com',
        )


def _settings_hosts_origins_in_subprocess(**env_overrides):
    """Re-import school_system.settings in a fresh interpreter with given env.

    ALLOWED_HOSTS/CSRF_TRUSTED_ORIGINS are read once at import time, so the
    only faithful way to test the env parsing (including the automatic
    Render hostname) is a subprocess. Empty strings are passed explicitly
    for "unset" so a developer's local .env cannot leak in (load_dotenv
    never overrides a variable that is already present).
    """
    env = {
        **os.environ,
        'DEBUG': 'True',
        'SECRET_KEY': 'test-secret-key-for-host-parsing-tests',
        'ALLOWED_HOSTS': '',
        'CSRF_TRUSTED_ORIGINS': '',
        'RENDER_EXTERNAL_HOSTNAME': '',
        'RENDER_EXTERNAL_URL': '',
    }
    env.update(env_overrides)
    proc = subprocess.run(
        [
            sys.executable, '-c',
            'import json, school_system.settings as s; '
            'print(json.dumps({"hosts": s.ALLOWED_HOSTS, '
            '"origins": s.CSRF_TRUSTED_ORIGINS}))',
        ],
        cwd=str(settings.BASE_DIR),
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )
    return json.loads(proc.stdout.strip().splitlines()[-1])


class RenderExternalHostnameTests(SimpleTestCase):
    """RENDER_EXTERNAL_HOSTNAME/URL are always allowed (the HTTP 400 fix)."""

    RENDER_HOST = 'school-management-system-1-47lx.onrender.com'
    RENDER_URL = 'https://school-management-system-1-47lx.onrender.com'

    def test_stale_copied_hostname_no_longer_causes_400(self):
        # ALLOWED_HOSTS copied verbatim from the -27mn production service.
        result = _settings_hosts_origins_in_subprocess(
            ALLOWED_HOSTS='school-management-system-27mn.onrender.com',
            RENDER_EXTERNAL_HOSTNAME=self.RENDER_HOST,
            RENDER_EXTERNAL_URL=self.RENDER_URL,
        )
        self.assertIn('school-management-system-27mn.onrender.com', result['hosts'])
        self.assertIn(self.RENDER_HOST, result['hosts'])
        self.assertIn(self.RENDER_URL, result['origins'])

    def test_pasted_url_hostname_is_cleaned(self):
        result = _settings_hosts_origins_in_subprocess(
            ALLOWED_HOSTS='https://school-management-system-1-47lx.onrender.com/',
        )
        self.assertEqual(result['hosts'], [self.RENDER_HOST])

    def test_render_hostname_alone_replaces_wildcard_fallback(self):
        # No manual ALLOWED_HOSTS on Render: explicit host, not '*', so
        # students.E016 passes and Host validation stays on.
        result = _settings_hosts_origins_in_subprocess(
            RENDER_EXTERNAL_HOSTNAME=self.RENDER_HOST,
            RENDER_EXTERNAL_URL=self.RENDER_URL,
        )
        self.assertEqual(result['hosts'], [self.RENDER_HOST])
        self.assertEqual(result['origins'], [self.RENDER_URL])

    def test_no_env_and_no_render_keeps_dev_fallback(self):
        result = _settings_hosts_origins_in_subprocess()
        self.assertEqual(result['hosts'], ['*'])
        self.assertEqual(result['origins'], [])
