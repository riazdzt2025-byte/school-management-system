from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from django.urls import reverse
from students.models import MoneyReceipt, SalarySheet, Student, Voucher


class DemoTests(TestCase):
    def setUp(self):
        if not getattr(settings, 'DEMO_MODE', False):
            self.skipTest('Requires the isolated demo settings')
        call_command('seed_demo', verbosity=0)
        call_command('seed_demo', verbosity=0)

    def test_demo_uses_in_memory_mailer_without_legacy_email_setting(self):
        self.assertEqual(
            settings.MAILERS['default']['BACKEND'],
            'django.core.mail.backends.locmem.EmailBackend',
        )
        self.assertFalse(settings.is_overridden('EMAIL_BACKEND'))

    def test_demo_uses_real_pages_and_fictional_accounts_data(self):
        self.assertEqual(Student.objects.count(), 1)
        self.assertEqual(MoneyReceipt.objects.count(), 1)
        self.assertEqual(Voucher.objects.count(), 1)
        self.assertEqual(SalarySheet.objects.count(), 1)
        for url in [
            reverse('dashboard'), reverse('student_list'), reverse('employee_list'),
            reverse('money_receipt_list'), reverse('voucher_list'),
            reverse('salary_sheet_list'), reverse('finance_dashboard'),
        ]:
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200)
            self.assertNotIn('X-Frame-Options', response.headers)
            self.assertContains(response, 'ডেমো সংস্করণ')
            self.assertContains(response, '৫–৬টি প্রতিষ্ঠান')
        self.assertFalse(get_user_model().objects.get(username='demo').has_usable_password())

    def test_signup_and_login_pages_reachable_in_demo_mode_with_demo_option(self):
        signup = self.client.get(reverse('signup'))
        self.assertEqual(signup.status_code, 200)
        self.assertContains(signup, 'id="signup-demo-option"')
        self.assertContains(signup, 'সফটওয়্যার ডেমো / Live Demo')
        self.assertContains(signup, 'ডেমো ড্যাশবোর্ডে ঢুকুন')
        self.assertEqual(self.client.post(reverse('signup'), {}).status_code, 403)

        login = self.client.get(reverse('login'))
        self.assertEqual(login.status_code, 200)
        self.assertContains(login, 'ডেমো ড্যাশবোর্ড / Demo')

    def test_no_web_writes_or_admin(self):
        self.assertEqual(self.client.post(reverse('add_money_receipt'), {}).status_code, 403)
        self.assertEqual(self.client.get('/admin/').status_code, 404)
        self.assertEqual(MoneyReceipt.objects.count(), 1)

    @override_settings(DEMO_MODE=False)
    def test_seed_refuses_normal_settings(self):
        with self.assertRaises(CommandError):
            call_command('seed_demo')


class SignupDemoOptionTests(TestCase):
    """Under normal production settings, /signup/ shows the demo notice and
    renders an external Live Demo button whenever DEMO_URL is configured."""

    @override_settings(DEMO_MODE=False, DEMO_URL='')
    def test_signup_shows_demo_option_box_by_default(self):
        response = self.client.get(reverse('signup'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="signup-demo-option"')
        self.assertContains(response, 'সফটওয়্যার ডেমো / Live Demo')
        self.assertContains(response, '৫–৬টি প্রতিষ্ঠান')
        self.assertNotContains(response, 'লাইভ ডেমো দেখুন / Try Live Demo')

    @override_settings(DEMO_MODE=False, DEMO_URL='https://demo.example.invalid/')
    def test_signup_and_login_link_to_configured_demo_url(self):
        signup = self.client.get(reverse('signup'))
        self.assertContains(signup, 'href="https://demo.example.invalid/"')
        self.assertContains(signup, 'লাইভ ডেমো দেখুন / Try Live Demo')

        login = self.client.get(reverse('login'))
        self.assertContains(login, 'href="https://demo.example.invalid/"')
        self.assertContains(login, 'লাইভ ডেমো / Demo')

