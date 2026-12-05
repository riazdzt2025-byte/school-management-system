from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from django.urls import reverse
from students.models import MoneyReceipt, Student


class DemoTests(TestCase):
    def setUp(self):
        if not getattr(settings, 'DEMO_MODE', False):
            self.skipTest('Requires the isolated demo settings')
        call_command('seed_demo', verbosity=0)
        call_command('seed_demo', verbosity=0)

    def test_demo_uses_real_pages_and_fictional_accounts_data(self):
        self.assertEqual(Student.objects.count(), 1)
        self.assertEqual(MoneyReceipt.objects.count(), 1)
        for url in [reverse('dashboard'), reverse('money_receipt_list'), reverse('finance_dashboard')]:
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200)
            self.assertContains(response, 'ডেমো সংস্করণ')
            self.assertContains(response, '৫–৬টি প্রতিষ্ঠান')
        self.assertFalse(get_user_model().objects.get(username='demo').has_usable_password())

    def test_no_web_writes_or_admin(self):
        self.assertEqual(self.client.post(reverse('add_money_receipt'), {}).status_code, 403)
        self.assertEqual(self.client.get('/admin/').status_code, 404)
        self.assertEqual(MoneyReceipt.objects.count(), 1)

    @override_settings(DEMO_MODE=False)
    def test_seed_refuses_normal_settings(self):
        with self.assertRaises(CommandError):
            call_command('seed_demo')
