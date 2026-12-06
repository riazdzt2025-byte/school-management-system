"""Deployment settings guards (SEC session-02, task 1 audit).

The settings module already refuses to boot with the fallback SECRET_KEY when
DEBUG=False. These tests lock the companion rule: DEBUG=False with the
wildcard ALLOWED_HOSTS fallback (the dev default) must surface as a deploy
Error so the build gate fails before the app ships with Host-header
validation disabled.
"""
from django.core.checks import Tags, run_checks
from django.test import SimpleTestCase, override_settings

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


class RenderHostnameSettingsTests(SimpleTestCase):
    """Settings are evaluated in fresh processes, just as on a Render boot."""

    def settings_result(self, allowed_hosts, render_hostname, request_host=None):
        import json
        import os
        import subprocess
        import sys

        env = os.environ.copy()
        env.update({
            'DEBUG': 'False',
            'SECRET_KEY': 'test-only-render-settings-key',
            'ALLOWED_HOSTS': allowed_hosts,
            'RENDER_EXTERNAL_HOSTNAME': render_hostname,
            'DJANGO_SETTINGS_MODULE': 'school_system.settings',
        })
        script = '''
import json
import django
django.setup()
from django.conf import settings
from django.test import Client, override_settings
with override_settings(SECURE_SSL_REDIRECT=False):
    response = Client().get('/missing-render-host-test/', HTTP_HOST=%r)
print(json.dumps({'hosts': settings.ALLOWED_HOSTS, 'status': response.status_code}))
''' % (request_host or 'test.onrender.com')
        result = subprocess.run(
            [sys.executable, '-c', script], env=env, capture_output=True,
            text=True, check=True,
        )
        return json.loads(result.stdout)

    def test_render_host_is_accepted_alongside_explicit_hosts(self):
        result = self.settings_result('old.example.com', 'test.onrender.com')
        self.assertEqual(result['hosts'], ['old.example.com', 'test.onrender.com'])
        self.assertEqual(result['status'], 404)

    def test_unrelated_host_is_rejected(self):
        result = self.settings_result('old.example.com', 'test.onrender.com', 'evil.example.com')
        self.assertEqual(result['status'], 400)

    def test_render_host_without_explicit_hosts_does_not_use_wildcard(self):
        result = self.settings_result('', 'test.onrender.com')
        self.assertEqual(result['hosts'], ['test.onrender.com'])
        self.assertEqual(result['status'], 404)

    def test_no_render_host_keeps_development_fallback(self):
        result = self.settings_result('', '')
        self.assertEqual(result['hosts'], ['*'])

    def test_invalid_render_host_cannot_add_wildcards_or_urls(self):
        for hostname in ('*.onrender.com', '.onrender.com', 'https://test.onrender.com', 'evil.example.com'):
            with self.subTest(hostname=hostname):
                result = self.settings_result('old.example.com', hostname)
                self.assertEqual(result['hosts'], ['old.example.com'])
                self.assertEqual(result['status'], 400)
