"""Class routine: grid rendering, slot CRUD, duplicate-slot guard, scoping."""
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import TestCase
from django.urls import reverse

from .models import AuditLog, ClassRoutine, Employee, Institution, InstitutionAccess, Subject


def _grant(user, *codenames):
    for codename in codenames:
        user.user_permissions.add(Permission.objects.get(codename=codename))


class ClassRoutineTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username='routine-clerk', password='password',
        )
        _grant(self.user, 'view_classroutine', 'add_classroutine',
               'change_classroutine', 'delete_classroutine')
        self.client.force_login(self.user)
        self.institution = Institution.objects.create(
            name='Routine School', classes='5,6',
        )
        self.subject = Subject.objects.create(code='MATH', name='Mathematics')
        self.teacher = Employee.objects.create(
            institution=self.institution, name='Rahim Uddin',
            designation='Assistant Teacher', join_date='2026-01-01',
        )
        self.slot = ClassRoutine.objects.create(
            institution=self.institution, admission_class='5', section='A',
            day='SUN', period=1, subject=self.subject, teacher=self.teacher,
            created_by=self.user,
        )

    def test_grid_renders_slot_in_its_cell(self):
        response = self.client.get(
            reverse('routine_grid') + '?class=5&section=A',
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Mathematics')
        self.assertContains(response, 'Rahim Uddin')
        # Sunday header + period row are on the page.
        self.assertContains(response, 'Sunday')
        self.assertContains(response, 'P1')

    def test_grid_defaults_to_first_class(self):
        response = self.client.get(reverse('routine_grid'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['selected_class'], '5')

    def test_add_slot_and_duplicate_rejected(self):
        response = self.client.post(reverse('add_routine_slot'), {
            'institution': self.institution.pk,
            'admission_class': '5',
            'section': 'A',
            'day': 'MON',
            'period': 1,
            'subject': self.subject.pk,
            'teacher': '',
            'room': '101',
            'start_time': '',
            'end_time': '',
        })
        self.assertEqual(response.status_code, 302)
        self.assertTrue(
            ClassRoutine.objects.filter(admission_class='5', day='MON', period=1).exists(),
        )
        self.assertTrue(
            AuditLog.objects.filter(action='class_routine_created', actor=self.user).exists(),
        )

        # Same institution/class/section/day/period again → rejected, one row only.
        response = self.client.post(reverse('add_routine_slot'), {
            'institution': self.institution.pk,
            'admission_class': '5',
            'section': 'A',
            'day': 'MON',
            'period': 1,
            'subject': '',
            'teacher': '',
            'room': '',
            'start_time': '',
            'end_time': '',
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            ClassRoutine.objects.filter(admission_class='5', day='MON', period=1).count(), 1,
        )

    def test_edit_and_delete_slot(self):
        response = self.client.post(reverse('edit_routine_slot', args=[self.slot.pk]), {
            'institution': self.institution.pk,
            'admission_class': '5',
            'section': 'A',
            'day': 'SUN',
            'period': 2,
            'subject': self.subject.pk,
            'teacher': self.teacher.pk,
            'room': 'Lab',
            'start_time': '',
            'end_time': '',
        })
        self.assertEqual(response.status_code, 302)
        self.slot.refresh_from_db()
        self.assertEqual(self.slot.period, 2)
        self.assertTrue(
            AuditLog.objects.filter(action='class_routine_updated', actor=self.user).exists(),
        )

        response = self.client.post(reverse('delete_routine_slot', args=[self.slot.pk]))
        self.assertEqual(response.status_code, 302)
        self.assertFalse(ClassRoutine.objects.filter(pk=self.slot.pk).exists())
        self.assertTrue(
            AuditLog.objects.filter(action='class_routine_deleted', actor=self.user).exists(),
        )

    def test_end_time_must_follow_start_time(self):
        response = self.client.post(reverse('add_routine_slot'), {
            'institution': self.institution.pk,
            'admission_class': '6',
            'section': '',
            'day': 'TUE',
            'period': 3,
            'subject': '',
            'teacher': '',
            'room': '',
            'start_time': '10:00',
            'end_time': '09:00',
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(ClassRoutine.objects.filter(admission_class='6').exists())


class ClassRoutineIsolationTests(TestCase):
    def setUp(self):
        self.institution = Institution.objects.create(name='Routine A', classes='5')
        self.other = Institution.objects.create(name='Routine B', classes='5')
        self.clerk = get_user_model().objects.create_user(
            username='routine-scoped', password='password',
        )
        InstitutionAccess.objects.create(
            user=self.clerk, institution=self.institution, department='Office',
        )
        _grant(self.clerk, 'view_classroutine', 'add_classroutine',
               'change_classroutine', 'delete_classroutine')
        self.client.force_login(self.clerk)
        self.mine = ClassRoutine.objects.create(
            institution=self.institution, admission_class='5', day='SUN', period=1,
        )
        self.theirs = ClassRoutine.objects.create(
            institution=self.other, admission_class='5', day='SUN', period=1,
        )

    def test_grid_and_mutations_are_scoped(self):
        response = self.client.get(reverse('routine_grid') + '?class=5')
        # Only this clerk's institution contributes slots (both share class 5).
        self.assertEqual(list(response.context['slots']), [self.mine])
        self.assertEqual(
            self.client.get(reverse('edit_routine_slot', args=[self.theirs.pk])).status_code, 404,
        )
        self.assertEqual(
            self.client.post(reverse('delete_routine_slot', args=[self.theirs.pk])).status_code, 404,
        )
        self.assertTrue(ClassRoutine.objects.filter(pk=self.theirs.pk).exists())


class ClassRoutineNavTests(TestCase):
    def test_routine_link_gated_by_permission(self):
        user = get_user_model().objects.create_user(
            username='routine-nav', password='password',
        )
        self.client.force_login(user)
        body = self.client.get(reverse('dashboard')).content.decode()
        self.assertNotIn(reverse('routine_grid'), body)

        _grant(user, 'view_classroutine')
        body = self.client.get(reverse('dashboard')).content.decode()
        self.assertIn(reverse('routine_grid'), body)
