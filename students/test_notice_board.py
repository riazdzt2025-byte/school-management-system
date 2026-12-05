"""Notice Board: CRUD, publish workflow, scoping, audit, nav/dashboard."""
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import AuditLog, Institution, InstitutionAccess, Notice


def _grant(user, *codenames):
    for codename in codenames:
        user.user_permissions.add(Permission.objects.get(codename=codename))


class NoticeBoardCrudTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username='notice-clerk', password='password',
        )
        _grant(self.user, 'view_notice', 'add_notice', 'change_notice', 'delete_notice')
        self.client.force_login(self.user)
        self.institution = Institution.objects.create(name='Notice School', classes='1,2,3')

    def test_list_requires_view_permission(self):
        other = get_user_model().objects.create_user(
            username='no-notice', password='password',
        )
        self.client.force_login(other)
        self.assertEqual(self.client.get(reverse('notice_list')).status_code, 403)

    def test_list_shows_created_notice(self):
        Notice.objects.create(
            institution=self.institution, title='Exam week',
            body='Half-yearly exams start Sunday.',
        )
        response = self.client.get(reverse('notice_list'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Exam week')

    def test_add_creates_notice_and_audit_row(self):
        response = self.client.post(reverse('add_notice'), {
            'institution': self.institution.pk,
            'title': 'Holiday notice',
            'body': 'Closed on Thursday.',
            'audience': 'ALL',
            'for_class': '',
            'publish_on': timezone.localdate().isoformat(),
            'expires_on': '',
            'is_published': 'on',
        })
        self.assertEqual(response.status_code, 302)
        notice = Notice.objects.get(title='Holiday notice')
        self.assertEqual(notice.created_by, self.user)
        self.assertTrue(notice.is_published)
        self.assertTrue(notice.is_active)
        self.assertTrue(
            AuditLog.objects.filter(action='notice_created', actor=self.user).exists(),
        )

    def test_draft_notice_is_not_active_and_filters_appear(self):
        draft = Notice.objects.create(
            institution=self.institution, title='Secret draft',
            body='Not yet.', is_published=False,
        )
        self.assertFalse(draft.is_active)
        expired = Notice.objects.create(
            institution=self.institution, title='Old news',
            body='Ended.', publish_on=timezone.localdate() - timedelta(days=10),
            expires_on=timezone.localdate() - timedelta(days=1),
        )
        self.assertFalse(expired.is_active)

        response = self.client.get(reverse('notice_list') + '?status=draft')
        self.assertContains(response, 'Secret draft')
        self.assertNotContains(response, 'Old news')

        response = self.client.get(reverse('notice_list') + '?status=expired')
        self.assertContains(response, 'Old news')
        self.assertNotContains(response, 'Secret draft')

    def test_toggle_publish_flips_state_with_audit(self):
        notice = Notice.objects.create(
            institution=self.institution, title='Toggle me', body='x',
            is_published=True,
        )
        response = self.client.post(reverse('toggle_notice_publish', args=[notice.pk]))
        self.assertEqual(response.status_code, 302)
        notice.refresh_from_db()
        self.assertFalse(notice.is_published)
        self.assertTrue(
            AuditLog.objects.filter(action='notice_unpublished', actor=self.user).exists(),
        )

    def test_edit_and_delete_roundtrip(self):
        notice = Notice.objects.create(
            institution=self.institution, title='Before', body='x',
            created_by=self.user,
        )
        response = self.client.post(reverse('edit_notice', args=[notice.pk]), {
            'institution': self.institution.pk,
            'title': 'After',
            'body': 'updated',
            'audience': 'STAFF',
            'for_class': '',
            'publish_on': timezone.localdate().isoformat(),
            'expires_on': '',
            'is_published': 'on',
        })
        self.assertEqual(response.status_code, 302)
        notice.refresh_from_db()
        self.assertEqual(notice.title, 'After')
        self.assertTrue(
            AuditLog.objects.filter(action='notice_updated', actor=self.user).exists(),
        )

        response = self.client.post(reverse('delete_notice', args=[notice.pk]))
        self.assertEqual(response.status_code, 302)
        self.assertFalse(Notice.objects.filter(pk=notice.pk).exists())
        self.assertTrue(
            AuditLog.objects.filter(action='notice_deleted', actor=self.user).exists(),
        )

    def test_expiry_before_publish_date_is_rejected(self):
        today = timezone.localdate()
        response = self.client.post(reverse('add_notice'), {
            'institution': self.institution.pk,
            'title': 'Backwards dates',
            'body': 'x',
            'audience': 'ALL',
            'for_class': '',
            'publish_on': today.isoformat(),
            'expires_on': (today - timedelta(days=2)).isoformat(),
            'is_published': 'on',
        })
        self.assertEqual(response.status_code, 200)
        self.assertFormError(response.context['form'], 'expires_on',
                             'Expiry must be on or after the publish date.')
        self.assertFalse(Notice.objects.filter(title='Backwards dates').exists())


class NoticeBoardInstitutionIsolationTests(TestCase):
    def setUp(self):
        self.institution = Institution.objects.create(name='Notice A', classes='1,2')
        self.other = Institution.objects.create(name='Notice B', classes='1,2')
        self.clerk = get_user_model().objects.create_user(
            username='notice-scoped', password='password',
        )
        InstitutionAccess.objects.create(
            user=self.clerk, institution=self.institution, department='Office',
        )
        _grant(self.clerk, 'view_notice', 'add_notice', 'change_notice', 'delete_notice')
        self.client.force_login(self.clerk)

        self.mine = Notice.objects.create(
            institution=self.institution, title='Mine', body='a',
        )
        self.theirs = Notice.objects.create(
            institution=self.other, title='Theirs', body='b',
        )

    def test_list_is_scoped_to_own_institution(self):
        response = self.client.get(reverse('notice_list'))
        self.assertContains(response, 'Mine')
        self.assertNotContains(response, 'Theirs')

    def test_edit_delete_of_other_institution_404(self):
        self.assertEqual(
            self.client.get(reverse('edit_notice', args=[self.theirs.pk])).status_code, 404,
        )
        self.assertEqual(
            self.client.post(reverse('delete_notice', args=[self.theirs.pk])).status_code, 404,
        )
        self.assertEqual(
            self.client.post(reverse('toggle_notice_publish', args=[self.theirs.pk])).status_code, 404,
        )
        self.assertTrue(Notice.objects.filter(pk=self.theirs.pk).exists())


class NoticeBoardNavAndDashboardTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username='notice-nav', password='password',
        )
        self.client.force_login(self.user)

    def test_nav_and_dashboard_hidden_without_permission(self):
        response = self.client.get(reverse('dashboard'))
        self.assertEqual(response.status_code, 200)
        self.assertNotIn(reverse('notice_list'), response.content.decode())

    def test_nav_visible_and_dashboard_lists_active_notice(self):
        _grant(self.user, 'view_notice')
        today = timezone.localdate()
        Notice.objects.create(title='Live now', body='Board text')
        Notice.objects.create(
            title='Draft only', body='nope', is_published=False,
        )
        Notice.objects.create(
            title='Expired one', body='gone',
            publish_on=today - timedelta(days=5),
            expires_on=today - timedelta(days=1),
        )
        response = self.client.get(reverse('dashboard'))
        body = response.content.decode()
        self.assertIn(reverse('notice_list'), body)
        self.assertIn('Live now', body)
        self.assertNotIn('Draft only', body)
        self.assertNotIn('Expired one', body)

    def test_quick_action_link_appears_with_permission(self):
        _grant(self.user, 'view_notice')
        body = self.client.get(reverse('dashboard')).content.decode()
        self.assertIn(f'href="{reverse("notice_list")}"', body)
