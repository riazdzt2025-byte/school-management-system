"""The result-card paper keeps the indigo card design with full exam details."""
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

    def test_individual_card_preserves_indigo_design_and_shows_full_result_details(self):
        response = self.client.get(
            reverse('result_card', args=[self.exam.pk, self.top_student.pk]),
        )
        self.assertEqual(response.status_code, 200)
        html = response.content.decode()

        # Original cobalt/indigo + amber card structure is preserved (not replaced
        # by the red result-sheet letterhead).
        for cls_name in (
            'result-card__masthead',
            'result-card__seal',
            'result-card__identity',
            'result-card__exam-heading',
            'result-card__profile',
            'result-card__student-table',
            'result-card__section-heading',
            'result-card__summary-grid',
        ):
            self.assertIn(cls_name, html)
        self.assertNotIn('class="pr-head"', html)
        self.assertIn('Academic Record', html)
        self.assertIn('Official Student Result', html)
        self.assertIn('Examination Result', html)
        self.assertIn('<h3>Grade Sheet</h3>', html)
        self.assertIn('<h3>Overall Result</h3>', html)

        # School masthead and class/pass summary box.
        self.assertIn('school_logo.png', html)
        self.assertIn('Principal Kazi Faruky School</h1>', html)
        self.assertIn('Founder: Professor Kazi Faruky Kallan Trust', html)
        self.assertIn('West Rakhalia, Raipur, Lakshmipur-3700', html)
        self.assertIn('Mobile: 01309134783', html)
        self.assertIn('Test Exam &mdash; Result Card', html)
        self.assertIn('10 (Ten)', html)
        self.assertIn('A-B (Business Studies)', html)
        self.assertIn('<th scope="row">Pass Rate</th>', html)
        self.assertIn('<td>100 %</td>', html)
        self.assertIn('Total A Plus <small>(In class)</small>', html)
        self.assertIn('Golden A Plus <small>(In class)</small>', html)

        # Student identity table and no-photo fallback remain accessible.
        self.assertIn('<th scope="row">Student Name</th><td>Sadika Afroj</td>', html)
        self.assertIn('<th scope="row">Roll No.</th><td>1</td>', html)
        self.assertIn('<th scope="row">Student ID</th><td>CARD001</td>', html)
        self.assertIn('<th scope="row">Father\'s Name</th><td>Abdul Karim</td>', html)
        self.assertIn('<th scope="row">Section</th><td>A-B</td>', html)
        self.assertIn('<th scope="row">Group</th><td>Business Studies</td>', html)
        self.assertIn('<th scope="row">Session</th><td>2025-2026</td>', html)
        self.assertIn('No photo for Sadika Afroj', html)

        # Subject-wise breakdown, requirement labels, GP and class-highest marks.
        for heading in ('Subject', 'Written', 'MCQ', 'Lab', 'Total Marks', 'Grade', 'GP', 'Highest'):
            self.assertIn(f'<th scope="col">{heading}</th>', html)
        self.assertIn('(101)', html)
        self.assertIn('(100 marks) - Compulsory', html)
        self.assertIn('(134)', html)
        self.assertIn('(100 marks) - Optional', html)
        self.assertIn('<td>60', html)
        self.assertIn('<td>25</td>', html)
        self.assertIn('<td>90</td>', html)  # Mathematics' class highest

        # Overall summary, merit details, comments, grading scale, 4 signatures & print meta.
        self.assertIn('Total Marks: 255 / 300', html)
        self.assertIn('GPA: 5.00', html)
        self.assertIn('Grade: A+', html)
        self.assertIn('Merit Place: 1', html)
        self.assertIn('<th scope="row">Highest Marks</th>', html)
        self.assertIn('<td>255</td>', html)
        self.assertIn('<th scope="row">Grace</th>', html)
        self.assertIn('<th scope="row">A Plus</th>', html)
        self.assertIn('<td>3</td>', html)
        self.assertIn('<th scope="row">Fail</th>', html)
        self.assertIn('<th scope="row">Result</th>', html)
        self.assertIn('<td>Complete</td>', html)
        self.assertIn('<th scope="row">Merit Rating</th>', html)
        self.assertIn('<td>Excellent Result</td>', html)
        self.assertIn('Comments:', html)

        self.assertIn('Internal Grading System:', html)
        self.assertIn('80% +', html)
        self.assertIn('70-79%', html)
        self.assertIn('00-39%', html)
        self.assertNotIn('33-39%', html)
        for role in ('Guardian', 'Guide Teacher', 'Controller of Exam', 'Head Teacher'):
            self.assertIn(f'<span>{role}</span>', html)
        self.assertIn('Print Date:', html)
        self.assertIn('Print User: result-card-admin', html)
        self.assertIn('Copyright &copy; 2026 PKFSC', html)

        css = (Path(settings.BASE_DIR) / 'students/static/students/css/result_card.css').read_text()
        self.assertIn('--result-primary: #293b80;', css)
        self.assertIn('--result-accent: #e4a43b;', css)
        self.assertIn('@page {\n    size: A4 portrait;', css)
        self.assertEqual(response.context['result_card_summary']['highest_marks'], Decimal('255'))

    def test_class_print_run_uses_the_same_indigo_card_and_one_page_per_student(self):
        response = self.client.get(
            reverse('result_analysis_result_cards'), {'exam': self.exam.pk},
        )
        self.assertEqual(response.status_code, 200)
        html = response.content.decode()
        self.assertEqual(len(response.context['results']), 2)
        self.assertEqual(html.count('class="result-card result-card--class"'), 2)
        self.assertEqual(html.count('result-card__masthead'), 2)
        self.assertEqual(html.count('Internal Grading System:'), 2)
        self.assertEqual(html.count('Print User: result-card-admin'), 2)
        self.assertIn('A-B (Business Studies)', html)
        self.assertIn('Business Studies', html)
        # Every card carries its own masthead, so base.html's generic print
        # header is suppressed for this page only.
        self.assertIn('.main > .print-header { display: none !important; }', html)
        self.assertIn('show_group_picker', response.context)
        self.assertEqual(response.context['result_card_summary']['pass_rate'], 100)
        self.assertEqual(response.context['result_card_summary']['a_plus_students'], 1)
        self.assertEqual(response.context['result_card_summary']['golden_a_plus'], 1)
        css = (Path(settings.BASE_DIR) / 'students/static/students/css/result_card.css').read_text()
        self.assertIn('break-after: page', css)
        self.assertIn('page-break-after: always', css)

    def test_component_failure_note_only_appears_for_failed_subjects(self):
        # 20/70 CQ is below its part threshold, but 45/100 is a pass when
        # the exam does not require each component to pass separately.
        ExamMark.objects.filter(
            exam=self.exam, student=self.top_student, subject=self.bangla,
        ).update(marks_obtained=45, cq_obtained=20, mcq_obtained=25)
        for require_parts in (False, True):
            SubjectMarkSetting.objects.filter(
                institution=self.institution, subject=self.bangla,
                exam_type=self.exam.exam_type,
            ).update(require_all_parts_pass=require_parts)
            for url, params in (
                (reverse('result_card', args=[self.exam.pk, self.top_student.pk]), {}),
                (reverse('result_analysis_result_cards'), {'exam': self.exam.pk}),
            ):
                with self.subTest(require_parts=require_parts, url=url):
                    response = self.client.get(url, params)
                    self.assertEqual(response.status_code, 200)
                    html = response.content.decode()
                    card = html.split('Result card for Sadika Afroj', 1)[1].split('</article>', 1)[0]
                    bangla_row = card.split('Bangla 1st Paper', 1)[1].split('</tr>', 1)[0]
                    if require_parts:
                        self.assertIn('Failed: CQ', bangla_row)
                        self.assertIn('>Fail</span>', bangla_row)
                    else:
                        self.assertNotIn('Failed:', bangla_row)
                        self.assertIn('>Pass</span>', bangla_row)

    def test_forty_percent_minimum_applies_to_legacy_pass_settings(self):
        from .result_utils import build_exam_results, get_grade

        self.assertEqual(get_grade(0)[0], 'F')
        self.assertEqual(get_grade(33)[0], 'F')
        self.assertEqual(get_grade(39.99)[0], 'F')
        self.assertEqual(get_grade(40)[0], 'C')
        setting = SubjectMarkSetting.objects.get(
            institution=self.institution, subject=self.bangla,
            exam_type=self.exam.exam_type,
        )
        setting.pass_percentage = 33
        setting.save()
        mark = ExamMark.objects.get(exam=self.exam, student=self.top_student, subject=self.bangla)
        for score, expected_grade, expected_status in ((39, 'F', 'Fail'), (40, 'C', 'Pass')):
            mark.marks_obtained = score
            mark.cq_obtained = score - 20
            mark.mcq_obtained = 20
            mark.save()
            _columns, results = build_exam_results(self.exam, group='BUS')
            result = next(r for r in results if r['student'].pk == self.top_student.pk)
            subject = next(r for r in result['subject_results'] if r['subject'].pk == self.bangla.pk)
            self.assertEqual(subject['grade'], expected_grade)
            self.assertEqual(subject['passed'], score >= 40)
            self.assertEqual(subject['pass_marks'], Decimal('40'))
            self.assertEqual(result['status'], expected_status)
            response = self.client.get(reverse('result_card', args=[self.exam.pk, self.top_student.pk]))
            self.assertEqual(response.context['result']['status'], expected_status)

        # A stricter configured threshold is still respected.
        setting.pass_percentage = 50
        setting.save()
        _columns, results = build_exam_results(self.exam, group='BUS')
        result = next(r for r in results if r['student'].pk == self.top_student.pk)
        subject = next(r for r in result['subject_results'] if r['subject'].pk == self.bangla.pk)
        self.assertEqual(subject['grade'], 'F')
        self.assertEqual(subject['pass_marks'], Decimal('50'))
