"""Django-admin support for diagnosing and fixing staff login access."""
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import Institution, InstitutionAccess


class InstitutionAccessInlineAdminTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.admin_user = User.objects.create_superuser(
            username='admin', password='password', email='admin@example.com',
        )
        self.staff_user = User.objects.create_user(
            username='exam-clerk', password='password',
        )
        self.institution = Institution.objects.create(
            name='Admin Access School', classes='6,7,8',
        )
        InstitutionAccess.objects.create(
            user=self.staff_user,
            institution=self.institution,
            department='Exam',
            is_active=True,
        )

    def test_user_change_page_shows_institution_access_inline(self):
        self.client.force_login(self.admin_user)
        opts = self.staff_user._meta
        response = self.client.get(reverse(
            f'admin:{opts.app_label}_{opts.model_name}_change',
            args=[self.staff_user.pk],
        ))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Institution login access')
        self.assertContains(response, self.institution.name)
        self.assertContains(response, 'Exam')
        self.assertContains(response, 'institution_accesses-0-institution')
