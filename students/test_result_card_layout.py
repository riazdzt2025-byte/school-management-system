"""The result-card paper is shared by individual and class print routes."""
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import (
    Exam, ExamMark, Institution, Student, StudentSubjectChoice, Subject,
    SubjectMarkSetting, SubjectRequirement,
)


class ResultCardLayoutTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.institution = Institution.objects.create(
            name='Principal Kazi Faruky School And College', classes='10',
        )
        cls.admin = get_user_model().objects.create_superuser(
            'result-card-admin', 'card@example.invalid', 'password',
        )
        cls.bangla = Subject.objects.create(
            code='101', name='Bangla 1st Paper', full_marks=100,
        )
        cls.mathematics = Subject.objects.create(
            code='109', name='Mathematics', full_marks=100,
        )
        cls.agriculture = Subject.objects.create(
            code='134', name='Agriculture', full_marks=100, category='FOURTH',
        )
        cls.bangla_requirement = SubjectRequirement.objects.create(
            institution=cls.institution, admission_class='10',
            subject=cls.bangla, requirement_type='MANDATORY',
        )
        cls.math_requirement = SubjectRequirement.objects.create(
            institution=cls.institution, admission_class='10',
            subject=cls.mathematics, requirement_type='MANDATORY',
        )
        cls.agriculture_requirement = SubjectRequirement.objects.create(
            institution=cls.institution, admission_class='10',
            group='BUS', subject=cls.agriculture, requirement_type='OPTIONAL',
            optional_set_key='fourth-subject',
        )
        for subject in (cls.bangla, cls.mathematics):
            SubjectMarkSetting.objects.create(
                institution=cls.institution, admission_class='10',
                subject=subject, exam_type='TEST_EXAM', full_marks=100,
                cq_marks=70, mcq_marks=30,
            )
        cls.exam = Exam.objects.create(
            name='Test Exam', exam_type='TEST_EXAM', institution=cls.institution,
            admission_class='10', section='A-B', group='BUS', session='2025-2026',
            is_published=True,
        )
        cls.top_student = Student.objects.create(
            institution=cls.institution, student_id='CARD001', name='Sadika Afroj',
            father_name='Abdul Karim', admission_class='10', section='A-B',
            group='BUS', roll_no=1, admission_year=2025,
            guardian_contact_no='01812345678',
        )
        cls.next_student = Student.objects.create(
            institution=cls.institution, student_id='CARD002', name='Rahim Uddin',
            father_name='Mokbul Uddin', admission_class='10', section='A-B',
            group='BUS', roll_no=2, admission_year=2025,
            guardian_contact_no='01812345679',
        )
        StudentSubjectChoice.objects.create(
            student=cls.top_student, requirement=cls.agriculture_requirement,
        )
        ExamMark.objects.bulk_create([
            ExamMark(
                exam=cls.exam, student=cls.top_student, subject=cls.bangla,
                marks_obtained=85, cq_obtained=60, mcq_obtained=25,
            ),
            ExamMark(
                exam=cls.exam, student=cls.top_student, subject=cls.mathematics,
                marks_obtained=90, cq_obtained=70, mcq_obtained=20,
            ),
            ExamMark(
                exam=cls.exam, student=cls.top_student, subject=cls.agriculture,
                marks_obtained=80,
            ),
            ExamMark(
                exam=cls.exam, student=cls.next_student, subject=cls.bangla,
                marks_obtained=75, cq_obtained=50, mcq_obtained=25,
            ),
            ExamMark(
                exam=cls.exam, student=cls.next_student, subject=cls.mathematics,
                marks_obtained=80, cq_obtained=55, mcq_obtained=25,
            ),
        ])

    def setUp(self):
        self.client.force_login(self.admin)

    def test_individual_card_has_letterhead_profile_marks_and_full_result_details(self):
        response = self.client.get(
            reverse('result_card', args=[self.exam.pk, self.top_student.pk]),
        )
        self.assertEqual(response.status_code, 200)
        html = response.content.decode()

        # School letterhead and cohort summary use the current, shared branding.
        self.assertIn('school_logo.png', html)
        self.assertIn('Principal Kazi Faruky School</h1>', html)
        self.assertIn('Founder: Professor Kazi Faruky Kallan Trust', html)
        self.assertIn('West Rakhalia, Raipur, Lakshmipur-3700', html)
        self.assertIn('Mobile: 01309134783', html)
        self.assertIn('Test Exam', html)
        self.assertIn('10 (Ten)', html)
        self.assertIn('A-B (Business Studies)', html)
        self.assertIn('Pass Rate in Class</td><td>100 %', html)
        self.assertIn('Total A Plus</td><td>1', html)
        self.assertIn('Golden A Plus</td><td>1', html)

        # Student identity and no-photo fallback remain accessible and printable.
        self.assertIn('Name:</strong> Sadika Afroj', html)
        self.assertIn('Roll No:</strong> 1', html)
        self.assertIn('ID No:</strong> CARD001', html)
        self.assertIn('Father\'s Name:</strong> Abdul Karim', html)
        self.assertIn('Section:</strong> A-B', html)
        self.assertIn('Group:</strong> Business Studies', html)
        self.assertIn('Session:</strong> 2025-2026', html)
        self.assertIn('No photo for Sadika Afroj', html)

        # CQ/MCQ are printed separately; full marks, requirement type, GP and
        # the highest mark in the cohort travel with every subject row.
        for heading in ('Subject', 'Written', 'MCQ', 'Lab', 'Total Marks', 'Grade', 'GP', 'Highest'):
            self.assertIn(f'<th scope="col">{heading}</th>', html)
        self.assertIn('101 &middot; (100 marks) - Compulsory', html)
        self.assertIn('134 &middot; (100 marks) - Optional', html)
        self.assertIn('60', html)
        self.assertIn('25', html)
        self.assertIn('90', html)  # Mathematics' class highest
        self.assertIn('Total Marks: <strong>255</strong>', html)
        self.assertIn('Highest Marks: <strong>255</strong>', html)
        self.assertIn('Grace: <strong>0</strong>', html)
        self.assertIn('GPA: 5.00', html)
        self.assertIn('A Plus: <strong>3</strong>', html)
        self.assertIn('Fail: <strong>0</strong>', html)
        self.assertIn('Merit Place:', html)
        self.assertIn('Result: <strong>Complete</strong>', html)
        self.assertIn('Merit Rating: <strong>Excellent Result</strong>', html)
        self.assertIn('Comments:', html)

        self.assertIn('Internal Grading System:', html)
        self.assertIn('80% +', html)
        self.assertIn('70-79%', html)
        self.assertIn('00-32%', html)
        self.assertIn('Guardian', html)
        self.assertIn('Guide Teacher', html)
        self.assertIn('Controller of Exam', html)
        self.assertIn('Head Teacher', html)
        self.assertIn('Print Date:', html)
        self.assertIn('Print User: result-card-admin', html)
        self.assertIn('Copyright &copy; 2026 PKFSC', html)
        css = (Path(settings.BASE_DIR) / 'students/static/students/css/result_card.css').read_text()
        self.assertIn('@page {\n    size: A4 portrait;', css)
        self.assertEqual(response.context['result_card_summary']['highest_marks'], Decimal('255'))

    def test_class_print_run_uses_the_same_enriched_card_and_one_page_per_student(self):
        response = self.client.get(
            reverse('result_analysis_result_cards'), {'exam': self.exam.pk},
        )
        self.assertEqual(response.status_code, 200)
        html = response.content.decode()
        self.assertEqual(len(response.context['results']), 2)
        self.assertEqual(html.count('class="result-card result-card--class"'), 2)
        self.assertEqual(html.count('Internal Grading System:'), 2)
        self.assertEqual(html.count('Print User: result-card-admin'), 2)
        self.assertIn('A-B (Business Studies)', html)
        self.assertIn('Business Studies', html)
        self.assertIn('result-card result-card--class', html)
        self.assertEqual(response.context['result_card_summary']['pass_rate'], 100)
        self.assertEqual(response.context['result_card_summary']['a_plus_students'], 1)
        self.assertEqual(response.context['result_card_summary']['golden_a_plus'], 1)
        css = (Path(settings.BASE_DIR) / 'students/static/students/css/result_card.css').read_text()
        self.assertIn('break-after: page', css)
        self.assertIn('page-break-after: always', css)
