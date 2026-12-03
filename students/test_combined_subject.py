"""দুইটি সাবজেক্ট যোগ হয়ে একটি নতুন নামে ইনপুট — combined subjects.

A combined subject is an ordinary ``Subject`` row whose mark is entered as two
numbers, one per component subject, and added up. The tests pin the three
promises the feature was asked for:

* marks are typed into two boxes (or two Excel columns) and added up
  automatically;
* the result sheet prints ONE column under the new name, graded as one subject
  on the total — one grade, one GPA point;
* an exam that already existed keeps the columns it was created with, so a
  published result never changes because a combined subject was set up later.
"""
from decimal import Decimal
from io import BytesIO
from unittest import skipUnless

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db.models import ProtectedError
from django.test import TestCase
from django.urls import reverse

try:
    from openpyxl import load_workbook
except ModuleNotFoundError:  # pragma: no cover - openpyxl is a requirement
    load_workbook = None

from .forms import ExamForm, SubjectRequirementForm
from .models import (
    Exam, ExamMark, Institution, InstitutionAccess, Student, Subject,
    SubjectMarkSetting, SubjectRequirement,
)
from .permissions import ensure_default_groups, sync_user_department_permissions
from .result_utils import (
    SUBJECTS_ALL_DISABLED,
    SUBJECTS_COMBINED_NOT_APPLIED,
    build_exam_results,
    get_exam_subjects,
    get_subject_marks,
    subject_availability_diagnosis,
)


def department_user(username, department, institution):
    """A non-admin user bound to one institution + department."""
    ensure_default_groups()
    user = get_user_model().objects.create_user(username=username, password='pw')
    InstitutionAccess.objects.create(
        user=user, institution=institution, department=department,
    )
    sync_user_department_permissions(user)
    return user


def assign(institution, subject, admission_class='9', group='',
           requirement_type='MANDATORY'):
    return SubjectRequirement.objects.create(
        institution=institution,
        admission_class=admission_class,
        group=group,
        subject=subject,
        requirement_type=requirement_type,
    )


def make_student(institution, index, admission_class='9', group='', prefix='C'):
    return Student.objects.create(
        institution=institution, student_id=f'{prefix}{index:03d}', name=f'Kid {index}',
        admission_class=admission_class, section='A', roll_no=index,
        admission_year=2026, group=group, religion='Islam',
        guardian_contact_no='01812345678',
    )


def combined_subject(code, name, first, second):
    return Subject.objects.create(
        code=code, name=name,
        full_marks=(first.full_marks or 0) + (second.full_marks or 0),
        is_combined=True, component_first=first, component_second=second,
    )


class CombinedSubjectCreationTests(TestCase):
    """Office → Subject Assignments → "+ Assign Subject" creates the pair."""

    def setUp(self):
        self.institution = Institution.objects.create(name='Combined School', classes='9,10')
        self.physics = Subject.objects.create(code='136', name='Physics', full_marks=100)
        self.chemistry = Subject.objects.create(code='137', name='Chemistry', full_marks=100)
        self.user = department_user('office-clerk', 'Office', self.institution)
        self.client.force_login(self.user)
        self.url = (
            f"{reverse('add_subject_requirement')}"
            f"?institution={self.institution.pk}&admission_class=9"
        )

    def _post(self, **overrides):
        payload = {
            'institution': self.institution.pk,
            'admission_class': '9',
            'group': '',
            'subject': '',
            'new_subject_code': 'SCI',
            'new_subject_name': 'Science',
            'new_subject_full_marks': 100,  # ignored: the sum is used instead
            'new_subject_category': 'OTHER',
            'requirement_type': 'MANDATORY',
            'optional_set_key': '',
            'condition_religion': '',
            'combine_subjects': 'on',
            'component_first': self.physics.pk,
            'component_second': self.chemistry.pk,
        }
        payload.update(overrides)
        return self.client.post(self.url, payload, follow=True)

    def test_form_creates_the_combined_subject_and_assigns_it(self):
        response = self._post()
        self.assertEqual(response.status_code, 200)
        science = Subject.objects.get(code='SCI')
        self.assertTrue(science.is_combined)
        self.assertEqual(science.components, [self.physics, self.chemistry])
        # Full Marks is the sum of the two subjects, whatever was typed.
        self.assertEqual(science.full_marks, 200)
        self.assertEqual(science.created_by, self.user)
        requirement = SubjectRequirement.objects.get(subject=science)
        self.assertEqual(requirement.institution, self.institution)
        self.assertEqual(requirement.admission_class, '9')

    def test_the_same_subject_cannot_be_combined_with_itself(self):
        response = self._post(component_second=self.physics.pk)
        self.assertFalse(Subject.objects.filter(code='SCI').exists())
        self.assertContains(response, 'Pick two different subjects')

    def test_both_subjects_are_required(self):
        response = self._post(component_second='')
        self.assertFalse(Subject.objects.filter(code='SCI').exists())
        self.assertContains(response, 'Pick the second subject')

    def test_an_existing_subject_cannot_be_picked_alongside_the_two(self):
        response = self._post(subject=self.physics.pk)
        self.assertFalse(Subject.objects.filter(code='SCI').exists())
        self.assertContains(response, 'Leave the Subject dropdown empty')

    def test_a_combined_subject_cannot_be_a_religion_paper(self):
        response = self._post(new_subject_category='RELIGION')
        self.assertFalse(Subject.objects.filter(code='SCI').exists())
        self.assertContains(response, 'cannot be a religion paper')

    def test_the_combined_fields_are_hidden_without_subject_rights(self):
        user = get_user_model().objects.create_user(username='viewer', password='pw')
        from django.contrib.auth.models import Permission
        from django.contrib.contenttypes.models import ContentType
        user.user_permissions.add(Permission.objects.get(
            content_type=ContentType.objects.get_for_model(SubjectRequirement),
            codename='add_subjectrequirement',
        ))
        self.client.force_login(user)
        response = self.client.get(self.url)
        self.assertNotContains(response, 'name="combine_subjects"')

    def test_an_ordinary_subject_still_saves_without_the_combined_fields(self):
        response = self._post(combine_subjects='', component_first='', component_second='')
        self.assertEqual(response.status_code, 200)
        self.assertTrue(Subject.objects.filter(code='SCI').exists())
        self.assertFalse(Subject.objects.get(code='SCI').is_combined)

    def test_model_rejects_a_combined_subject_built_from_a_combined_one(self):
        science = combined_subject('SCI', 'Science', self.physics, self.chemistry)
        broken = Subject(
            code='X', name='Broken', is_combined=True,
            component_first=science, component_second=self.physics,
        )
        with self.assertRaises(ValidationError) as caught:
            broken.clean()
        self.assertIn('component_first', caught.exception.message_dict)

    def test_model_rejects_two_subjects_on_an_ordinary_subject(self):
        plain = Subject(
            code='X', name='Plain', component_first=self.physics,
            component_second=self.chemistry,
        )
        with self.assertRaises(ValidationError) as caught:
            plain.clean()
        self.assertIn('component_first', caught.exception.message_dict)

    def test_a_component_subject_cannot_be_deleted_behind_the_combined_one(self):
        combined_subject('SCI', 'Science', self.physics, self.chemistry)
        with self.assertRaises(ProtectedError):
            self.physics.delete()


class CombinedSubjectFixture(TestCase):
    """A class where Physics and Chemistry are also assigned as Science."""

    def setUp(self):
        self.institution = Institution.objects.create(name='Combined School', classes='9,10')
        self.physics = Subject.objects.create(code='136', name='Physics', full_marks=100)
        self.chemistry = Subject.objects.create(code='137', name='Chemistry', full_marks=100)
        self.science = combined_subject('SCI', 'Science', self.physics, self.chemistry)
        for subject in (self.physics, self.chemistry, self.science):
            assign(self.institution, subject)
        self.students = [make_student(self.institution, index) for index in (1, 2)]
        self.old_exam = Exam.objects.create(
            name='First Term 2026', exam_type='FIRST_TERM', institution=self.institution,
            admission_class='9', session='2026',
        )
        self.new_exam = Exam.objects.create(
            name='Second Term 2026', exam_type='SECOND_TERM', institution=self.institution,
            admission_class='9', session='2026', use_combined_subjects=True,
        )


class CombinedSubjectScopeTests(CombinedSubjectFixture):
    """Which columns an exam reads, and how a combined mark is graded."""

    def test_an_exam_created_before_keeps_the_two_separate_subjects(self):
        subjects, _filtered = get_exam_subjects(self.old_exam)
        self.assertEqual([subject.name for subject in subjects], ['Physics', 'Chemistry'])

    def test_a_new_exam_offers_only_the_combined_subject(self):
        subjects, _filtered = get_exam_subjects(self.new_exam)
        self.assertEqual([subject.name for subject in subjects], ['Science'])

    def test_full_marks_is_the_sum_of_the_two_subjects_for_the_exam(self):
        config = get_subject_marks(self.new_exam, self.science)
        self.assertEqual(config.full_marks, 200)
        self.assertEqual(config.pass_marks, Decimal('80'))
        self.assertEqual(config.parts, [])
        # A Mid Term marked out of 50 each must not print the global 100 each.
        SubjectMarkSetting.objects.create(
            institution=self.institution, admission_class='9', subject=self.physics,
            exam_type='SECOND_TERM', full_marks=50,
        )
        SubjectMarkSetting.objects.create(
            institution=self.institution, admission_class='9', subject=self.chemistry,
            exam_type='SECOND_TERM', full_marks=50,
        )
        self.assertEqual(get_subject_marks(self.new_exam, self.science).full_marks, 100)

    def test_the_result_is_one_column_graded_on_the_total(self):
        ExamMark.objects.create(
            exam=self.new_exam, student=self.students[0], subject=self.science,
            marks_obtained=Decimal('150'),
        )
        ExamMark.objects.create(
            exam=self.new_exam, student=self.students[1], subject=self.science,
            marks_obtained=Decimal('90'),
        )
        columns, results = build_exam_results(self.new_exam)
        self.assertEqual([column.name for column in columns], ['Science'])
        by_roll = {result['student'].roll_no: result for result in results}
        first = by_roll[1]['subject_results'][0]
        self.assertEqual(first['obtained'], Decimal('150'))
        self.assertEqual(first['full'], 200)
        self.assertEqual(first['grade'], 'A')
        self.assertEqual(first['point'], Decimal('4.00'))
        self.assertTrue(first['passed'])
        # One subject in the GPA denominator, not two.
        self.assertEqual(by_roll[1]['main_subject_count'], 1)
        self.assertEqual(by_roll[1]['gpa'], Decimal('4.00'))
        self.assertEqual(by_roll[1]['status'], 'Pass')
        second = by_roll[2]['subject_results'][0]
        self.assertEqual(second['grade'], 'C')
        self.assertEqual(by_roll[2]['gpa'], Decimal('2.00'))

    def test_assigning_a_combined_subject_later_leaves_an_old_result_alone(self):
        # A class that starts with the two subjects only.
        institution = Institution.objects.create(name='Later School', classes='9')
        physics = Subject.objects.create(code='P1', name='Physics', full_marks=100)
        chemistry = Subject.objects.create(code='C1', name='Chemistry', full_marks=100)
        assign(institution, physics)
        assign(institution, chemistry)
        students = [make_student(institution, index, prefix='L') for index in (1, 2)]
        old_exam = Exam.objects.create(
            name='First Term 2026', exam_type='FIRST_TERM', institution=institution,
            admission_class='9', session='2026',
        )
        for student, physics_mark, chemistry_mark in (
            (students[0], 70, 60), (students[1], 40, 55),
        ):
            ExamMark.objects.create(
                exam=old_exam, student=student, subject=physics,
                marks_obtained=Decimal(physics_mark),
            )
            ExamMark.objects.create(
                exam=old_exam, student=student, subject=chemistry,
                marks_obtained=Decimal(chemistry_mark),
            )
        before_columns, before_results = build_exam_results(old_exam)

        # The office sets the pair up afterwards and assigns it.
        science = combined_subject('SCI1', 'Science', physics, chemistry)
        assign(institution, science)

        after_columns, after_results = build_exam_results(old_exam)
        self.assertEqual(
            [column.name for column in after_columns],
            [column.name for column in before_columns],
        )
        self.assertEqual(
            [result['total_obtained'] for result in after_results],
            [result['total_obtained'] for result in before_results],
        )
        self.assertEqual(
            [result['gpa'] for result in after_results],
            [result['gpa'] for result in before_results],
        )
        # ...while an exam created afterwards reads the combined subject.
        new_exam = Exam.objects.create(
            name='Second Term 2026', exam_type='SECOND_TERM', institution=institution,
            admission_class='9', session='2026', use_combined_subjects=True,
        )
        self.assertEqual(
            [subject.name for subject in get_exam_subjects(new_exam)[0]], ['Science'],
        )

    def test_switching_the_combined_subject_off_does_not_bring_the_two_back(self):
        SubjectMarkSetting.objects.create(
            institution=self.institution, admission_class='9', subject=self.science,
            exam_type='SECOND_TERM', full_marks=200, is_active=False,
        )
        subjects, _filtered = get_exam_subjects(self.new_exam)
        self.assertEqual(subjects, [])
        reason, message = subject_availability_diagnosis(self.new_exam)
        self.assertEqual(reason, SUBJECTS_ALL_DISABLED)
        self.assertIn('"Science"', message)

    def test_an_old_exam_whose_class_only_has_the_combined_subject_says_so(self):
        other = Institution.objects.create(name='Only Combined', classes='9')
        assign(other, self.science)
        make_student(other, 5)
        exam = Exam.objects.create(
            name='Old Term', exam_type='FIRST_TERM', institution=other,
            admission_class='9', session='2026',
        )
        reason, message = subject_availability_diagnosis(exam)
        self.assertEqual(reason, SUBJECTS_COMBINED_NOT_APPLIED)
        self.assertIn('"Science"', message)
        self.assertIn('Use combined subjects', message)

    def test_a_group_specific_combined_subject_only_replaces_its_own_group(self):
        SubjectRequirement.objects.all().delete()
        assign(self.institution, self.physics, group='SCI')
        assign(self.institution, self.chemistry, group='SCI')
        assign(self.institution, self.science, group='SCI')
        assign(self.institution, self.physics, group='BUS')
        assign(self.institution, self.chemistry, group='BUS')
        science_exam = Exam.objects.create(
            name='Science Term', exam_type='SECOND_TERM', institution=self.institution,
            admission_class='9', group='SCI', session='2026', use_combined_subjects=True,
        )
        business_exam = Exam.objects.create(
            name='Business Term', exam_type='SECOND_TERM', institution=self.institution,
            admission_class='9', group='BUS', session='2026', use_combined_subjects=True,
        )
        self.assertEqual(
            [subject.name for subject in get_exam_subjects(science_exam)[0]], ['Science'],
        )
        self.assertEqual(
            [subject.name for subject in get_exam_subjects(business_exam)[0]],
            ['Physics', 'Chemistry'],
        )


class CombinedMarksEntryTests(CombinedSubjectFixture):
    """Exam → Enter Marks: two boxes per student, added up on save."""

    def setUp(self):
        super().setUp()
        self.user = department_user('exam-officer', 'Exam', self.institution)
        self.client.force_login(self.user)
        self.url = reverse('enter_marks', args=[self.new_exam.pk, self.science.pk])

    def test_the_page_offers_one_box_per_subject(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [component['label'] for component in response.context['combined_components']],
            ['Physics', 'Chemistry'],
        )
        self.assertEqual(response.context['marks_config'].full_marks, 200)
        self.assertContains(response, f'name="component_0_{self.students[0].pk}"')
        self.assertContains(response, f'name="component_1_{self.students[0].pk}"')
        self.assertContains(response, 'Physics (100)')

    def test_saving_adds_the_two_marks_and_stores_only_the_total(self):
        self.client.post(self.url, {
            f'component_0_{self.students[0].pk}': '60',
            f'component_1_{self.students[0].pk}': '55.5',
        })
        mark = ExamMark.objects.get(
            exam=self.new_exam, student=self.students[0], subject=self.science,
        )
        self.assertEqual(mark.marks_obtained, Decimal('115.50'))
        self.assertIsNone(mark.cq_obtained)
        self.assertIsNone(mark.mcq_obtained)
        self.assertFalse(ExamMark.objects.filter(subject=self.physics).exists())

    def test_a_mark_above_one_subjects_maximum_is_rejected(self):
        response = self.client.post(self.url, {
            f'component_0_{self.students[0].pk}': '101',
            f'component_1_{self.students[0].pk}': '40',
        }, follow=True)
        self.assertFalse(ExamMark.objects.filter(subject=self.science).exists())
        self.assertContains(response, 'must be between 0 and 100')

    def test_a_blank_box_counts_as_zero_and_two_blank_boxes_save_nothing(self):
        self.client.post(self.url, {
            f'component_0_{self.students[0].pk}': '60',
            f'component_1_{self.students[0].pk}': '',
            f'component_0_{self.students[1].pk}': '',
            f'component_1_{self.students[1].pk}': '',
        })
        mark = ExamMark.objects.get(exam=self.new_exam, subject=self.science)
        self.assertEqual(mark.student, self.students[0])
        self.assertEqual(mark.marks_obtained, Decimal('60'))

    def test_opening_one_of_the_two_subjects_points_at_the_combined_name(self):
        response = self.client.get(
            reverse('enter_marks', args=[self.new_exam.pk, self.physics.pk]), follow=True,
        )
        self.assertContains(response, 'entered under the combined subject')
        self.assertContains(response, '&quot;Science&quot;')

    def test_the_subject_list_shows_the_combined_subject_with_its_sum(self):
        response = self.client.get(reverse('select_marks_subject', args=[self.new_exam.pk]))
        choices = {choice['subject'].name: choice for choice in response.context['subject_choices']}
        self.assertEqual(list(choices), ['Science'])
        self.assertEqual(choices['Science']['full_marks'], 200)
        self.assertEqual(choices['Science']['components'], ['Physics', 'Chemistry'])


class CombinedMarkEvaluationTests(CombinedSubjectFixture):
    """Exam → Mark Evaluation: Full Marks is derived, Pass % is editable."""

    def setUp(self):
        super().setUp()
        self.user = department_user('exam-officer', 'Exam', self.institution)
        self.client.force_login(self.user)
        self.url = (
            f"{reverse('mark_evaluation_settings')}?institution={self.institution.pk}"
            f"&admission_class=9&exam_type=SECOND_TERM"
        )

    def test_the_page_lists_the_combined_row_with_the_sum_and_no_parts(self):
        response = self.client.get(self.url)
        rows = {row['subject'].name: row for row in response.context['subjects_with_settings']}
        self.assertEqual(set(rows), {'Physics', 'Chemistry', 'Science'})
        self.assertTrue(rows['Science']['is_combined'])
        self.assertEqual(rows['Science']['full_marks'], 200)
        self.assertEqual(rows['Science']['components'], ['Physics', 'Chemistry'])
        self.assertIsNone(rows['Science']['cq_marks'])

    def test_saving_the_two_subjects_updates_the_combined_full_marks(self):
        self.client.post(reverse('mark_evaluation_settings'), {
            'institution': self.institution.pk,
            'admission_class': '9',
            'exam_type': 'SECOND_TERM',
            f'full_marks_{self.physics.pk}': 50,
            f'pass_percentage_{self.physics.pk}': 40,
            f'is_active_{self.physics.pk}': '1',
            f'full_marks_{self.chemistry.pk}': 50,
            f'pass_percentage_{self.chemistry.pk}': 40,
            f'is_active_{self.chemistry.pk}': '1',
            # The combined row's Full Marks box is not even on the page.
            f'pass_percentage_{self.science.pk}': 50,
            f'is_active_{self.science.pk}': '1',
        })
        setting = SubjectMarkSetting.objects.get(subject=self.science, exam_type='SECOND_TERM')
        self.assertEqual(setting.full_marks, 100)
        self.assertEqual(setting.pass_percentage, 50)
        self.assertEqual(setting.pass_marks, Decimal('50'))
        self.assertIsNone(setting.cq_marks)
        self.assertFalse(setting.require_all_parts_pass)
        self.assertEqual(get_subject_marks(self.new_exam, self.science).full_marks, 100)


@skipUnless(load_workbook is not None, 'openpyxl is required for the Excel tests')
class CombinedExcelImportTests(CombinedSubjectFixture):
    """Exam List → Import Marks: one column per component subject."""

    def setUp(self):
        super().setUp()
        self.user = department_user('exam-officer', 'Exam', self.institution)
        self.client.force_login(self.user)

    def _upload(self, workbook):
        buffer = BytesIO()
        workbook.save(buffer)
        buffer.seek(0)
        uploaded = SimpleUploadedFile(
            'science.xlsx', buffer.getvalue(),
            content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        )
        return self.client.post(
            reverse('import_exam_marks', args=[self.new_exam.pk]),
            {'subject': self.science.pk, 'excel_file': uploaded},
            follow=True,
        )

    def test_template_has_one_column_per_subject_and_import_adds_them_up(self):
        template = self.client.get(
            reverse('download_marks_import_template', args=[self.new_exam.pk]),
            {'subject': self.science.pk},
        )
        self.assertEqual(template.status_code, 200)
        workbook = load_workbook(BytesIO(template.content))
        sheet = workbook.worksheets[0]
        self.assertEqual(
            [cell.value for cell in sheet[1]], ['Roll', 'ID', 'Name', 'Physics', 'Chemistry'],
        )
        sheet.cell(row=2, column=4, value=62)
        sheet.cell(row=2, column=5, value=58)
        sheet.cell(row=3, column=4, value=40)
        # A blank second paper was not sat: it adds 0 to the total.
        response = self._upload(workbook)
        self.assertEqual(response.status_code, 200)
        marks = {
            mark.student.roll_no: mark.marks_obtained
            for mark in ExamMark.objects.filter(exam=self.new_exam, subject=self.science)
        }
        self.assertEqual(marks, {1: Decimal('120'), 2: Decimal('40')})

    def test_a_mark_above_one_subjects_maximum_rejects_the_whole_file(self):
        workbook = load_workbook(BytesIO(self.client.get(
            reverse('download_marks_import_template', args=[self.new_exam.pk]),
            {'subject': self.science.pk},
        ).content))
        sheet = workbook.worksheets[0]
        sheet.cell(row=2, column=4, value=62)
        sheet.cell(row=2, column=5, value=101)
        response = self._upload(workbook)
        self.assertContains(response, 'Import rejected')
        self.assertFalse(ExamMark.objects.filter(subject=self.science).exists())

    def test_a_file_missing_a_subject_column_is_rejected(self):
        workbook = load_workbook(BytesIO(self.client.get(
            reverse('download_marks_import_template', args=[self.new_exam.pk]),
            {'subject': self.science.pk},
        ).content))
        sheet = workbook.worksheets[0]
        sheet.cell(row=1, column=5, value='Something else')
        sheet.cell(row=2, column=4, value=62)
        response = self._upload(workbook)
        self.assertContains(response, 'Chemistry columns')


class CombinedExamSwitchTests(CombinedSubjectFixture):
    """The per-exam switch: new exams follow the class, old exams are kept."""

    def setUp(self):
        super().setUp()
        self.user = department_user('exam-officer', 'Exam', self.institution)
        self.client.force_login(self.user)

    def _exam_payload(self, exam, **overrides):
        payload = {
            'institution': exam.institution_id,
            'admission_class': exam.admission_class,
            'section': exam.section,
            'group': exam.group,
            'exam_type': exam.exam_type,
            'session': exam.session,
            'is_published': 'on' if exam.is_published else '',
        }
        payload.update(overrides)
        return payload

    def test_a_new_exam_form_defaults_to_the_combined_reading(self):
        form = ExamForm(initial={
            'institution': self.institution.pk, 'admission_class': '9',
        }, user=self.user)
        self.assertTrue(form.fields['use_combined_subjects'].initial)
        other = Institution.objects.create(name='No Combined', classes='9')
        plain = ExamForm(initial={
            'institution': other.pk, 'admission_class': '9',
        }, user=self.user)
        self.assertFalse(plain.fields['use_combined_subjects'].initial)

    def test_start_entering_marks_creates_a_combined_exam(self):
        response = self.client.post(reverse('start_entering_marks'), {
            'institution': self.institution.pk,
            'admission_class': '9',
            'group': '',
            'exam_type': 'THIRD_TERM',
            'session': '2026',
            'subject': self.science.pk,
        })
        exam = Exam.objects.get(exam_type='THIRD_TERM')
        self.assertTrue(exam.use_combined_subjects)
        self.assertRedirects(
            response, reverse('enter_marks', args=[exam.pk, self.science.pk]),
            fetch_redirect_response=False,
        )

    def test_an_old_exam_is_never_switched_by_starting_marks_entry(self):
        response = self.client.post(reverse('start_entering_marks'), {
            'institution': self.institution.pk,
            'admission_class': '9',
            'group': '',
            'exam_type': 'FIRST_TERM',
            'session': '2026',
            'subject': self.science.pk,
        }, follow=True)
        self.old_exam.refresh_from_db()
        self.assertFalse(self.old_exam.use_combined_subjects)
        self.assertContains(response, 'was created before combined subjects')

    def test_a_published_exam_cannot_be_switched(self):
        self.old_exam.is_published = True
        self.old_exam.save(update_fields=['is_published'])
        response = self.client.post(
            reverse('edit_exam', args=[self.old_exam.pk]),
            self._exam_payload(self.old_exam, use_combined_subjects='on'),
        )
        self.assertIn('use_combined_subjects', response.context['form'].errors)
        self.old_exam.refresh_from_db()
        self.assertFalse(self.old_exam.use_combined_subjects)

    def test_an_exam_that_already_holds_marks_cannot_be_switched(self):
        ExamMark.objects.create(
            exam=self.old_exam, student=self.students[0], subject=self.physics,
            marks_obtained=Decimal('60'),
        )
        response = self.client.post(
            reverse('edit_exam', args=[self.old_exam.pk]),
            self._exam_payload(self.old_exam, use_combined_subjects='on'),
        )
        self.assertIn('use_combined_subjects', response.context['form'].errors)
        self.old_exam.refresh_from_db()
        self.assertFalse(self.old_exam.use_combined_subjects)

    def test_an_unpublished_exam_without_marks_can_be_switched(self):
        response = self.client.post(
            reverse('edit_exam', args=[self.old_exam.pk]),
            self._exam_payload(self.old_exam, use_combined_subjects='on'),
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        self.old_exam.refresh_from_db()
        self.assertTrue(self.old_exam.use_combined_subjects)

    def test_a_special_exam_cannot_hold_both_the_combined_and_its_subject(self):
        form = ExamForm({
            'institution': self.institution.pk,
            'admission_class': '9',
            'section': '',
            'group': '',
            'exam_type': 'TEST_EXAM',
            'session': '2026',
            'is_special': 'on',
            'special_students': [self.students[0].pk],
            'special_subjects': [self.science.pk, self.physics.pk],
            'use_combined_subjects': 'on',
        }, user=self.user)
        self.assertFalse(form.is_valid())
        self.assertIn('special_subjects', form.errors)
        self.assertIn('cannot both be papers', form.errors['special_subjects'][0])

    def test_a_special_exam_may_hold_the_combined_subject_alone(self):
        form = ExamForm({
            'institution': self.institution.pk,
            'admission_class': '9',
            'section': '',
            'group': '',
            'exam_type': 'TEST_EXAM',
            'session': '2026',
            'is_special': 'on',
            'special_students': [self.students[0].pk],
            'special_subjects': [self.science.pk],
            'use_combined_subjects': 'on',
        }, user=self.user)
        self.assertTrue(form.is_valid(), form.errors)
        exam = form.save()
        # A special exam's papers are ticked by hand, so the class rule is off.
        self.assertFalse(exam.use_combined_subjects)
        subjects, _filtered = get_exam_subjects(exam)
        self.assertEqual([subject.name for subject in subjects], ['Science'])


class MergeDuplicateSubjectsCommandTests(TestCase):
    """The duplicate-subject cleaner must not break a combined subject."""

    def test_a_subject_used_by_a_combined_subject_is_left_alone(self):
        from django.core.management import call_command

        institution = Institution.objects.create(name='Dup School', classes='9')
        physics = Subject.objects.create(code='136', name='Physics', full_marks=100)
        physics_dup = Subject.objects.create(code='PHY', name='PHYSICS', full_marks=100)
        chemistry = Subject.objects.create(code='137', name='Chemistry', full_marks=100)
        combined_subject('SCI', 'Science', physics_dup, chemistry)
        for subject in (physics, physics_dup, chemistry):
            assign(institution, subject)

        call_command('merge_duplicate_subjects', '--apply')

        self.assertTrue(Subject.objects.filter(pk=physics_dup.pk).exists())
        self.assertTrue(Subject.objects.filter(pk=physics.pk).exists())
        self.assertEqual(Subject.objects.get(code='SCI').component_first, physics_dup)
