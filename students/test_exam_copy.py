"""Copy Exam — open the next round from a previous exam's setup.

The annual final scholarship model test reuses the previous round's whole
setup (institution, class, exam type, session, hand-ticked candidates and
papers). Copy Exam opens the Add Exam form pre-filled from the source so the
office only renames and saves. Marks, publish state, seat plan and tie orders
are never copied: the new exam is a fresh, unpublished register.
"""
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.contrib.contenttypes.models import ContentType
from django.test import TestCase
from django.urls import reverse

from .models import (
    AuditLog, Exam, ExamMark, Institution, InstitutionAccess, SeatPlan,
    SpecialExamRankOrder, Student, Subject,
)


class ExamCopyFixtureMixin:
    def build_fixture(self):
        self.institution = Institution.objects.create(name='Copy School', classes='8,9')
        self.other_institution = Institution.objects.create(name='Other School', classes='8')
        self.admin = get_user_model().objects.create_superuser(
            'copyadmin', 'copy@example.com', 'password',
        )

        self.bangla = Subject.objects.create(code='CPB', name='Bangla', full_marks=100)
        self.english = Subject.objects.create(code='CPE', name='English', full_marks=100)
        self.math = Subject.objects.create(code='CPM', name='Mathematics', full_marks=100)

        self.ayesha = self._student('CP001', 'Ayesha', '8', roll_no=1)
        self.rakib = self._student('CP002', 'Rakib', '8', roll_no=2)
        self.tania = self._student('CP003', 'Tania', '9', roll_no=1)
        self.left_school = self._student('CP004', 'Old Candidate', '8', status='DISCONTINUED')

        self.source = Exam.objects.create(
            name='Scholarship Model Test-1 (2026)', exam_type='MODEL_TEST_1',
            institution=self.institution, admission_class='8', session='2026-2027',
            is_special=True, special_result_enabled=True, is_published=True,
        )
        self.source.special_students.set([self.ayesha, self.rakib, self.tania])
        self.source.special_subjects.set([self.bangla, self.english, self.math])
        ExamMark.objects.create(
            exam=self.source, student=self.ayesha, subject=self.bangla,
            marks_obtained=Decimal('85'),
        )
        SeatPlan.objects.create(
            exam=self.source, room_name='Room 1', student=self.ayesha, seat_no=1,
        )
        SpecialExamRankOrder.objects.create(
            exam=self.source, student=self.ayesha, group='',
            total_marks=Decimal('85'), order=1,
        )

    def _student(self, student_id, name, admission_class, roll_no=None, status='ACTIVE'):
        return Student.objects.create(
            institution=self.institution, student_id=student_id, name=name,
            admission_class=admission_class, section='A', roll_no=roll_no,
            status=status, guardian_contact_no='01810000000',
        )

    def copy_post_data(self, **overrides):
        data = {
            'institution': self.institution.pk,
            'admission_class': '8',
            'section': '',
            'group': '',
            'exam_type': 'FINAL_TERM',
            'session': '2026-2027',
            'exam_date': '',
            'is_special': 'on',
            'special_result_enabled': 'on',
            'custom_name': 'Final Scholarship Model Test (Annual)-2027',
            'special_students': [self.ayesha.pk, self.rakib.pk, self.tania.pk],
            'special_subjects': [self.bangla.pk, self.english.pk, self.math.pk],
        }
        data.update(overrides)
        return data


class CopyExamViewTests(ExamCopyFixtureMixin, TestCase):
    def setUp(self):
        self.build_fixture()
        self.client.force_login(self.admin)
        self.url = reverse('copy_exam', args=[self.source.pk])

    def test_get_prefills_form_from_source(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'students/add_exam.html')
        form = response.context['form']
        self.assertEqual(form.initial['institution'], self.institution.pk)
        self.assertEqual(form.initial['admission_class'], '8')
        self.assertEqual(form.initial['exam_type'], 'MODEL_TEST_1')
        self.assertEqual(form.initial['session'], '2026-2027')
        self.assertTrue(form.initial['is_special'])
        self.assertTrue(form.initial['special_result_enabled'])
        self.assertEqual(form.initial['custom_name'], self.source.name)
        self.assertEqual(
            set(response.context['selected_special_student_ids']),
            {self.ayesha.pk, self.rakib.pk, self.tania.pk},
        )
        self.assertEqual(
            set(response.context['selected_special_subject_ids']),
            {self.bangla.pk, self.english.pk, self.math.pk},
        )
        self.assertEqual(response.context['copy_source'], self.source)
        self.assertContains(response, 'Copying')
        self.assertContains(response, self.source.name)

    def test_post_creates_new_exam_with_setup_and_no_marks(self):
        response = self.client.post(self.url, self.copy_post_data())
        self.assertEqual(response.status_code, 302)
        self.assertRedirects(response, reverse('exam_list'))

        new_exam = Exam.objects.exclude(pk=self.source.pk).get()
        self.assertEqual(new_exam.name, 'Final Scholarship Model Test (Annual)-2027')
        self.assertEqual(new_exam.exam_type, 'FINAL_TERM')
        self.assertEqual(new_exam.institution, self.institution)
        self.assertEqual(new_exam.admission_class, '8')
        self.assertTrue(new_exam.is_special)
        self.assertTrue(new_exam.special_result_enabled)
        self.assertFalse(new_exam.is_published)
        self.assertIsNone(new_exam.exam_date)
        self.assertEqual(
            set(new_exam.special_students.values_list('pk', flat=True)),
            {self.ayesha.pk, self.rakib.pk, self.tania.pk},
        )
        self.assertEqual(
            set(new_exam.special_subjects.values_list('pk', flat=True)),
            {self.bangla.pk, self.english.pk, self.math.pk},
        )
        # Marks, seat plan and tie orders belong to the old exam only.
        self.assertFalse(new_exam.marks.exists())
        self.assertFalse(new_exam.seat_plans.exists())
        self.assertFalse(new_exam.special_rank_orders.exists())
        # The source exam is untouched.
        self.source.refresh_from_db()
        self.assertTrue(self.source.is_published)
        self.assertEqual(self.source.marks.count(), 1)
        self.assertEqual(self.source.special_students.count(), 3)

    def test_copy_is_audited_with_source_reference(self):
        self.client.post(self.url, self.copy_post_data())
        new_exam = Exam.objects.exclude(pk=self.source.pk).get()
        log = AuditLog.objects.get(action='exam_copied', object_id=str(new_exam.pk))
        self.assertEqual(log.details['source_exam_id'], self.source.pk)
        self.assertEqual(log.details['source_exam_name'], self.source.name)
        self.assertEqual(log.details['candidate_count'], 3)
        self.assertEqual(log.details['paper_count'], 3)
        self.assertEqual(log.institution, self.institution)

    def test_inactive_candidates_are_dropped_from_prefill_with_warning(self):
        self.source.special_students.add(self.left_school)
        response = self.client.get(self.url)
        self.assertNotIn(
            self.left_school.pk, response.context['selected_special_student_ids'],
        )
        self.assertEqual(response.context['skipped_candidates'], 1)
        self.assertContains(response, 'no longer on the active roll')

    def test_blank_custom_name_regenerates_title(self):
        self.client.post(self.url, self.copy_post_data(custom_name=''))
        new_exam = Exam.objects.exclude(pk=self.source.pk).get()
        self.assertEqual(new_exam.name, 'Final Term Examination-2027')

    def test_invalid_post_keeps_copy_banner_and_ticks(self):
        response = self.client.post(self.url, self.copy_post_data(special_students=[]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Tick at least one candidate')
        self.assertEqual(response.context['copy_source'], self.source)
        self.assertEqual(Exam.objects.count(), 1)

    def test_ordinary_exam_copy_follows_register(self):
        ordinary = Exam.objects.create(
            name='Second Term Examination-2026', exam_type='SECOND_TERM',
            institution=self.institution, admission_class='8', section='A',
            session='2026-2027',
        )
        url = reverse('copy_exam', args=[ordinary.pk])
        response = self.client.get(url)
        form = response.context['form']
        self.assertEqual(form.initial['section'], 'A')
        self.assertFalse(form.initial['is_special'])
        self.assertNotIn('custom_name', form.initial)

        data = self.copy_post_data()
        data.pop('is_special')
        data.pop('special_result_enabled')
        data.pop('custom_name')
        data['exam_type'] = 'THIRD_TERM'
        data['section'] = 'A'
        response = self.client.post(url, data)
        self.assertRedirects(response, reverse('exam_list'))
        new_exam = Exam.objects.exclude(pk__in=[self.source.pk, ordinary.pk]).get()
        self.assertEqual(new_exam.name, 'Third Term Examination-2027')
        self.assertFalse(new_exam.is_special)
        self.assertEqual(new_exam.section, 'A')
        self.assertFalse(new_exam.special_students.exists())
        self.assertFalse(new_exam.special_subjects.exists())


class CopyExamAccessTests(ExamCopyFixtureMixin, TestCase):
    def setUp(self):
        self.build_fixture()
        self.url = reverse('copy_exam', args=[self.source.pk])

    def test_login_required(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('login'), response.url)

    def test_add_exam_permission_required(self):
        plain = get_user_model().objects.create_user('copyplain', password='password')
        self.client.force_login(plain)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 403)

    def test_scoped_clerk_cannot_copy_other_institutions_exam(self):
        clerk = get_user_model().objects.create_user('copyclerk', password='password')
        InstitutionAccess.objects.create(
            user=clerk, institution=self.other_institution, department='Office',
        )
        clerk.user_permissions.add(
            Permission.objects.get(
                content_type=ContentType.objects.get_for_model(Exam),
                codename='add_exam',
            )
        )
        self.client.force_login(clerk)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 404)
        response = self.client.post(self.url, self.copy_post_data())
        self.assertEqual(response.status_code, 404)
        self.assertEqual(Exam.objects.count(), 1)

    def test_scoped_clerk_can_copy_own_institutions_exam(self):
        clerk = get_user_model().objects.create_user('copyclerk2', password='password')
        InstitutionAccess.objects.create(
            user=clerk, institution=self.institution, department='Office',
        )
        clerk.user_permissions.add(
            Permission.objects.get(
                content_type=ContentType.objects.get_for_model(Exam),
                codename='add_exam',
            )
        )
        self.client.force_login(clerk)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        response = self.client.post(self.url, self.copy_post_data())
        self.assertRedirects(response, reverse('exam_list'))
        self.assertEqual(Exam.objects.count(), 2)
