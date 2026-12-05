"""SMS: template CRUD, composer resolving guardian numbers, log + scoping.

No gateway exists — composing records an SmsMessage row and says so; these
tests pin that behaviour so a future provider integration cannot silently
start pretending to deliver.
"""
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import TestCase
from django.urls import reverse

from .models import AuditLog, Institution, InstitutionAccess, SmsMessage, SmsTemplate, Student


def _grant(user, *codenames):
    for codename in codenames:
        user.user_permissions.add(Permission.objects.get(codename=codename))


class SmsTemplateTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username='sms-tpl', password='password',
        )
        _grant(self.user, 'view_smstemplate', 'add_smstemplate',
               'change_smstemplate', 'delete_smstemplate')
        self.client.force_login(self.user)
        self.institution = Institution.objects.create(name='SMS School', classes='5,6')

    def test_template_crud_and_audit(self):
        response = self.client.post(reverse('add_sms_template'), {
            'institution': self.institution.pk,
            'name': 'Fee reminder',
            'body': 'Dear guardian, fees are due.',
        })
        self.assertEqual(response.status_code, 302)
        template = SmsTemplate.objects.get(name='Fee reminder')
        self.assertEqual(template.created_by, self.user)
        self.assertTrue(
            AuditLog.objects.filter(action='sms_template_created', actor=self.user).exists(),
        )

        response = self.client.post(reverse('edit_sms_template', args=[template.pk]), {
            'institution': self.institution.pk,
            'name': 'Fee reminder v2',
            'body': 'Updated text.',
        })
        self.assertEqual(response.status_code, 302)
        template.refresh_from_db()
        self.assertEqual(template.name, 'Fee reminder v2')

        response = self.client.post(reverse('delete_sms_template', args=[template.pk]))
        self.assertEqual(response.status_code, 302)
        self.assertFalse(SmsTemplate.objects.filter(pk=template.pk).exists())
        self.assertTrue(
            AuditLog.objects.filter(action='sms_template_deleted', actor=self.user).exists(),
        )

    def test_duplicate_name_in_same_institution_is_rejected(self):
        SmsTemplate.objects.create(institution=self.institution, name='Dup', body='a')
        response = self.client.post(reverse('add_sms_template'), {
            'institution': self.institution.pk,
            'name': 'Dup',
            'body': 'b',
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(SmsTemplate.objects.filter(name='Dup').count(), 1)


class SmsComposeTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username='sms-clerk', password='password',
        )
        _grant(self.user, 'add_smsmessage', 'view_smsmessage', 'view_smstemplate')
        self.client.force_login(self.user)
        self.institution = Institution.objects.create(name='Compose School', classes='5,6')
        Student.objects.create(
            institution=self.institution, student_id='SC001', name='One',
            admission_class='5', section='A', admission_year=2026,
            guardian_contact_no='01711111111',
        )
        Student.objects.create(
            institution=self.institution, student_id='SC002', name='Two',
            admission_class='5', section='A', admission_year=2026,
            guardian_contact_no='01711111111',  # same guardian: must be deduped
        )
        Student.objects.create(
            institution=self.institution, student_id='SC003', name='Three',
            admission_class='5', section='A', admission_year=2026,
            guardian_contact_no='01722222222',
        )
        Student.objects.create(
            institution=self.institution, student_id='SC004', name='No contact',
            admission_class='5', section='A', admission_year=2026,
            guardian_contact_no='',
        )

    def test_compose_records_log_row_with_deduped_numbers(self):
        response = self.client.post(reverse('sms_compose'), {
            'institution': self.institution.pk,
            'template': '',
            'title': 'Exam fee',
            'admission_class': '5',
            'section': 'A',
            'body': 'Exam fee is due by Friday.',
        }, follow=True)
        self.assertEqual(response.status_code, 200)
        # The confirmation must not pretend anything was delivered.
        self.assertContains(response, 'gateway')
        sms = SmsMessage.objects.get(title='Exam fee')
        self.assertEqual(sms.recipient_count, 2)
        self.assertEqual(
            [n for n in sms.recipient_numbers.splitlines()],
            ['01711111111', '01722222222'],
        )
        self.assertEqual(sms.institution, self.institution)
        self.assertTrue(
            AuditLog.objects.filter(action='sms_composed', actor=self.user).exists(),
        )

    def test_compose_without_any_numbers_fails_cleanly(self):
        response = self.client.post(reverse('sms_compose'), {
            'institution': self.institution.pk,
            'template': '',
            'title': 'Nobody',
            'admission_class': '6',  # no students in class 6
            'section': '',
            'body': 'hello',
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(SmsMessage.objects.exists())

    def test_compose_requires_view_of_page_and_log(self):
        bare = get_user_model().objects.create_user(
            username='sms-bare', password='password',
        )
        self.client.force_login(bare)
        self.assertEqual(self.client.get(reverse('sms_compose')).status_code, 403)
        self.assertEqual(self.client.get(reverse('sms_log_list')).status_code, 403)

    def test_template_prefill_via_querystring(self):
        template = SmsTemplate.objects.create(
            institution=self.institution, name='Absent', body='Your child was absent.',
        )
        response = self.client.get(reverse('sms_compose') + f'?template={template.pk}')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['form'].initial['body'], template.body)


class SmsLogIsolationTests(TestCase):
    def setUp(self):
        self.institution = Institution.objects.create(name='SMS A', classes='5')
        self.other = Institution.objects.create(name='SMS B', classes='5')
        self.clerk = get_user_model().objects.create_user(
            username='sms-scoped', password='password',
        )
        InstitutionAccess.objects.create(
            user=self.clerk, institution=self.institution, department='Office',
        )
        _grant(self.clerk, 'view_smsmessage', 'view_smstemplate')
        self.client.force_login(self.clerk)
        self.mine = SmsMessage.objects.create(
            institution=self.institution, title='mine-title', body='mine',
            audience_label='Class 5 (1 numbers)',
            recipient_numbers='01700000000', recipient_count=1,
        )
        self.theirs = SmsMessage.objects.create(
            institution=self.other, title='theirs-title', body='theirs',
            audience_label='Class 5 (1 numbers)',
            recipient_numbers='01700000001', recipient_count=1,
        )

    def test_log_list_and_detail_are_scoped(self):
        response = self.client.get(reverse('sms_log_list'))
        self.assertContains(response, 'mine-title')
        self.assertNotContains(response, 'theirs-title')
        self.assertEqual(
            self.client.get(reverse('sms_log_detail', args=[self.mine.pk])).status_code, 200,
        )
        self.assertEqual(
            self.client.get(reverse('sms_log_detail', args=[self.theirs.pk])).status_code, 404,
        )
