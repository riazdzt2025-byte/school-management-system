"""Lesson plan: teacher draft → submit → office approve/reject, scoping, audit."""
from datetime import date

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import TestCase
from django.urls import reverse

from .models import (
    AuditLog, Employee, Institution, InstitutionAccess, LessonPlan, Subject,
)


def _grant(user, *codenames):
    for codename in codenames:
        user.user_permissions.add(Permission.objects.get(codename=codename))


def _set_department(client, department):
    session = client.session
    session['selected_department'] = department
    session.save()


class LessonPlanOfficeFlowTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username='plan-office', password='password',
        )
        _grant(self.user, 'view_lessonplan', 'add_lessonplan',
               'change_lessonplan', 'delete_lessonplan')
        self.client.force_login(self.user)
        _set_department(self.client, 'Office')
        self.institution = Institution.objects.create(name='Plan School', classes='5,6')
        self.subject = Subject.objects.create(code='BAN', name='Bangla')
        self.teacher = Employee.objects.create(
            institution=self.institution, name='Karim Sirdar',
            designation='Assistant Teacher', join_date=date(2026, 1, 1),
        )

    def _plan_payload(self, **overrides):
        payload = {
            'institution': self.institution.pk,
            'teacher': self.teacher.pk,
            'lesson_date': '2026-12-10',
            'admission_class': '5',
            'section': 'A',
            'subject': self.subject.pk,
            'topic': 'অনুচ্ছেদ লেখা',
            'details': 'Reading + writing practice.',
        }
        payload.update(overrides)
        return payload

    def test_office_files_plan_and_approves_submission(self):
        response = self.client.post(reverse('add_lesson_plan'), self._plan_payload())
        self.assertEqual(response.status_code, 302)
        plan = LessonPlan.objects.get(topic='অনুচ্ছেদ লেখা')
        self.assertEqual(plan.status, 'DRAFT')
        self.assertEqual(plan.created_by, self.user)
        self.assertTrue(
            AuditLog.objects.filter(action='lesson_plan_created', actor=self.user).exists(),
        )

        # Submit (any non-admin with change perm + own/office scope).
        self.client.post(reverse('submit_lesson_plan', args=[plan.pk]))
        plan.refresh_from_db()
        self.assertEqual(plan.status, 'SUBMITTED')
        self.assertIsNotNone(plan.submitted_at)

        response = self.client.post(reverse('approve_lesson_plan', args=[plan.pk]))
        self.assertEqual(response.status_code, 302)
        plan.refresh_from_db()
        self.assertEqual(plan.status, 'APPROVED')
        self.assertEqual(plan.decided_by, self.user)
        self.assertTrue(
            AuditLog.objects.filter(action='lesson_plan_approved', actor=self.user).exists(),
        )

    def test_reject_requires_a_reason(self):
        plan = LessonPlan.objects.create(
            institution=self.institution, teacher=self.teacher,
            lesson_date=date(2026, 12, 10), admission_class='5',
            topic='Draft topic', status='SUBMITTED',
        )
        response = self.client.post(reverse('reject_lesson_plan', args=[plan.pk]), {})
        self.assertEqual(response.status_code, 302)
        plan.refresh_from_db()
        self.assertEqual(plan.status, 'SUBMITTED')  # unchanged without a reason

        response = self.client.post(
            reverse('reject_lesson_plan', args=[plan.pk]),
            {'decision_reason': 'Add homework section.'},
        )
        self.assertEqual(response.status_code, 302)
        plan.refresh_from_db()
        self.assertEqual(plan.status, 'REJECTED')
        self.assertEqual(plan.decision_reason, 'Add homework section.')
        self.assertTrue(
            AuditLog.objects.filter(action='lesson_plan_rejected', actor=self.user).exists(),
        )

    def test_approved_plan_cannot_be_edited(self):
        plan = LessonPlan.objects.create(
            institution=self.institution, teacher=self.teacher,
            lesson_date=date(2026, 12, 10), admission_class='5',
            topic='Locked topic', status='APPROVED',
        )
        response = self.client.get(reverse('edit_lesson_plan', args=[plan.pk]))
        # The view refuses before rendering the form.
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse('lesson_plan_detail', args=[plan.pk]))

    def test_delete_requires_delete_permission(self):
        plan = LessonPlan.objects.create(
            institution=self.institution, teacher=self.teacher,
            lesson_date=date(2026, 12, 10), admission_class='5',
            topic='To delete',
        )
        response = self.client.post(reverse('delete_lesson_plan', args=[plan.pk]))
        self.assertEqual(response.status_code, 302)
        self.assertFalse(LessonPlan.objects.filter(pk=plan.pk).exists())
        self.assertTrue(
            AuditLog.objects.filter(action='lesson_plan_deleted', actor=self.user).exists(),
        )

        restricted = get_user_model().objects.create_user(
            username='plan-viewer', password='password',
        )
        _grant(restricted, 'view_lessonplan')
        self.client.force_login(restricted)
        another = LessonPlan.objects.create(
            institution=self.institution, teacher=self.teacher,
            lesson_date=date(2026, 12, 11), admission_class='5',
            topic='Still here',
        )
        self.assertEqual(
            self.client.post(reverse('delete_lesson_plan', args=[another.pk])).status_code, 403,
        )
        self.assertTrue(LessonPlan.objects.filter(pk=another.pk).exists())


class LessonPlanTeacherFlowTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username='plan-teacher', password='password',
        )
        _grant(self.user, 'view_lessonplan', 'add_lessonplan', 'change_lessonplan')
        self.client.force_login(self.user)
        _set_department(self.client, 'Teacher')
        self.institution = Institution.objects.create(name='Plan T', classes='5')
        self.subject = Subject.objects.create(code='SCI', name='Science')
        self.employee = Employee.objects.create(
            institution=self.institution, name='Teacher Own',
            designation='Assistant Teacher', join_date=date(2026, 1, 1),
            user=self.user,
        )
        self.other_employee = Employee.objects.create(
            institution=self.institution, name='Teacher Other',
            designation='Assistant Teacher', join_date=date(2026, 1, 1),
        )

    def test_teacher_files_own_draft_without_seeing_teacher_field(self):
        response = self.client.get(reverse('add_lesson_plan'))
        self.assertEqual(response.status_code, 200)
        self.assertNotIn('teacher', response.context['form'].fields)
        self.assertNotIn('institution', response.context['form'].fields)

        response = self.client.post(reverse('add_lesson_plan'), {
            'lesson_date': '2026-12-10',
            'admission_class': '5',
            'section': '',
            'subject': self.subject.pk,
            'topic': 'Own plan',
            'details': '',
        })
        self.assertEqual(response.status_code, 302)
        plan = LessonPlan.objects.get(topic='Own plan')
        self.assertEqual(plan.teacher, self.employee)
        self.assertEqual(plan.status, 'DRAFT')

        # The teacher's list only carries their own rows.
        other_plan = LessonPlan.objects.create(
            teacher=self.other_employee, lesson_date=date(2026, 12, 10),
            admission_class='5', topic='Someone else\u2019s plan',
        )
        response = self.client.get(reverse('lesson_plan_list'))
        self.assertContains(response, 'Own plan')
        self.assertNotContains(response, 'Someone else\u2019s plan')
        # And the other plan cannot be opened directly.
        self.assertEqual(
            self.client.get(reverse('lesson_plan_detail', args=[other_plan.pk])).status_code, 404,
        )

    def test_teacher_submits_but_cannot_approve(self):
        plan = LessonPlan.objects.create(
            teacher=self.employee, lesson_date=date(2026, 12, 10),
            admission_class='5', topic='Submit me', status='DRAFT',
        )
        response = self.client.post(reverse('submit_lesson_plan', args=[plan.pk]))
        self.assertEqual(response.status_code, 302)
        plan.refresh_from_db()
        self.assertEqual(plan.status, 'SUBMITTED')

        # The Office-only decision gate bounces a Teacher-department session
        # back to the dashboard with an error; the status must not change.
        response = self.client.post(reverse('approve_lesson_plan', args=[plan.pk]))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse('dashboard'))
        plan.refresh_from_db()
        self.assertEqual(plan.status, 'SUBMITTED')

        response = self.client.post(
            reverse('reject_lesson_plan', args=[plan.pk]),
            {'decision_reason': 'nope'},
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse('dashboard'))
        plan.refresh_from_db()
        self.assertEqual(plan.status, 'SUBMITTED')


class LessonPlanIsolationTests(TestCase):
    def setUp(self):
        self.institution = Institution.objects.create(name='Plan A', classes='5')
        self.other = Institution.objects.create(name='Plan B', classes='5')
        self.clerk = get_user_model().objects.create_user(
            username='plan-scoped', password='password',
        )
        InstitutionAccess.objects.create(
            user=self.clerk, institution=self.institution, department='Office',
        )
        _grant(self.clerk, 'view_lessonplan', 'add_lessonplan',
               'change_lessonplan', 'delete_lessonplan')
        self.client.force_login(self.clerk)
        _set_department(self.client, 'Office')
        self.mine = LessonPlan.objects.create(
            institution=self.institution,
            teacher=Employee.objects.create(
                institution=self.institution, name='A Teacher',
                designation='Teacher', join_date=date(2026, 1, 1),
            ),
            lesson_date=date(2026, 12, 10), admission_class='5', topic='Mine',
        )
        self.theirs = LessonPlan.objects.create(
            institution=self.other,
            teacher=Employee.objects.create(
                institution=self.other, name='B Teacher',
                designation='Teacher', join_date=date(2026, 1, 1),
            ),
            lesson_date=date(2026, 12, 10), admission_class='5', topic='Theirs',
        )

    def test_list_and_detail_are_scoped(self):
        response = self.client.get(reverse('lesson_plan_list'))
        self.assertContains(response, 'Mine')
        self.assertNotContains(response, 'Theirs')
        self.assertEqual(
            self.client.get(reverse('lesson_plan_detail', args=[self.mine.pk])).status_code, 200,
        )
        self.assertEqual(
            self.client.get(reverse('lesson_plan_detail', args=[self.theirs.pk])).status_code, 404,
        )
        self.assertEqual(
            self.client.post(reverse('submit_lesson_plan', args=[self.theirs.pk])).status_code, 404,
        )
