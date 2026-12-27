"""One-page mark sheet: every subject of an exam entered from one grid."""
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import Exam, ExamMark, Institution, Student, Subject, SubjectRequirement


class MarksSheetOnePageTests(TestCase):
    def setUp(self):
        self.institution = Institution.objects.create(name='Sheet School', classes='6')
        self.user = get_user_model().objects.create_superuser(
            username='sheet-admin', password='password',
        )
        self.client.force_login(self.user)
        self.bangla = Subject.objects.create(code='SHB1', name='SheetBangla', full_marks=100)
        self.math = Subject.objects.create(code='SHM1', name='SheetMath', full_marks=100)
        for subject in (self.bangla, self.math):
            SubjectRequirement.objects.create(
                institution=self.institution, admission_class='6',
                subject=subject, requirement_type='MANDATORY',
            )
        self.exam = Exam.objects.create(
            name='Sheet Exam', exam_type='SECOND_TERM', institution=self.institution,
            admission_class='6', session='2026',
        )
        self.kid = Student.objects.create(
            institution=self.institution, student_id='SHT001', name='Sheet Kid',
            admission_class='6', section='A', roll_no=1, admission_year=2026,
        )
        self.url = reverse('marks_grid_entry', args=[self.exam.pk])

    def test_page_shows_all_subjects_as_columns(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        names = [column['subject'].name for column in response.context['columns']]
        self.assertIn('SheetBangla', names)
        self.assertIn('SheetMath', names)

    def test_one_save_writes_every_subject(self):
        response = self.client.post(self.url, {
            f'mark_{self.kid.pk}_{self.bangla.pk}': '75,5',
            f'mark_{self.kid.pk}_{self.math.pk}': '৮০',
        })
        self.assertEqual(response.status_code, 302)
        bangla = ExamMark.objects.get(exam=self.exam, student=self.kid, subject=self.bangla)
        math = ExamMark.objects.get(exam=self.exam, student=self.kid, subject=self.math)
        self.assertEqual(bangla.marks_obtained, Decimal('75.5'))
        self.assertEqual(math.marks_obtained, Decimal('80'))

    def test_blank_box_is_not_saved_as_zero(self):
        self.client.post(self.url, {
            f'mark_{self.kid.pk}_{self.bangla.pk}': '',
            f'mark_{self.kid.pk}_{self.math.pk}': '0',
        })
        self.assertFalse(ExamMark.objects.filter(
            exam=self.exam, student=self.kid, subject=self.bangla,
        ).exists())
        self.assertEqual(ExamMark.objects.get(
            exam=self.exam, student=self.kid, subject=self.math,
        ).marks_obtained, Decimal('0'))

    def test_out_of_range_value_is_rejected_and_nothing_saved(self):
        self.client.post(self.url, {f'mark_{self.kid.pk}_{self.bangla.pk}': '150'})
        self.assertFalse(ExamMark.objects.filter(exam=self.exam).exists())
