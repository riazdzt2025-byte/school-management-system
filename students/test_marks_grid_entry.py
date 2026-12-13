"""Decimal mark entry on the enter-marks page (Bengali digits, comma, 2dp).

The page's mark boxes are `type="text" inputmode="decimal"` so a teacher can
type ৭৫,৫ on any keyboard; students/static/students/js/marks_grid.js
normalises and validates what they type in the browser, and
students/result_utils.parse_mark_text repeats the parsing on the server so the
save is correct even when JavaScript never runs.

These tests pin the server half: the values that reach the database and the
messages a teacher sees when a box cannot be saved.
"""

from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import Exam, ExamMark, Institution, Student, Subject, SubjectRequirement
from .result_utils import parse_mark_text


class ParseMarkTextTests(TestCase):
    """parse_mark_text is pure, so it is the first line of defence."""

    def test_plain_numbers(self):
        self.assertEqual(parse_mark_text('75'), Decimal('75'))
        self.assertEqual(parse_mark_text('75.5'), Decimal('75.5'))
        self.assertEqual(parse_mark_text(' 75.50 '), Decimal('75.50'))
        self.assertEqual(parse_mark_text('0'), Decimal('0'))

    def test_bengali_digits(self):
        self.assertEqual(parse_mark_text('৭৫'), Decimal('75'))
        self.assertEqual(parse_mark_text('৭৫.৫'), Decimal('75.5'))
        self.assertEqual(parse_mark_text('০১২৩৪৫৬৭৮৯'), Decimal('123456789'))

    def test_comma_decimal_separator(self):
        self.assertEqual(parse_mark_text('75,5'), Decimal('75.5'))
        self.assertEqual(parse_mark_text('৭৫,৫'), Decimal('75.5'))

    def test_half_typed_trailing_point_reads_as_whole_number(self):
        self.assertEqual(parse_mark_text('75.'), Decimal('75'))

    def test_blank_input_is_none(self):
        for raw in ['', '   ', None]:
            self.assertIsNone(parse_mark_text(raw), f'{raw!r} should mean "nothing entered"')

    def test_garbage_is_rejected_instead_of_raising(self):
        for raw in ['abc', '7a', '1.2.3', '--1', 'NaN', 'Infinity', '১a', '7,5,5']:
            self.assertIsNone(parse_mark_text(raw), f'{raw!r} must not parse')

    def test_negative_numbers_parse_but_callers_range_check(self):
        # Parsing is not validation: the view still enforces 0..max.
        self.assertEqual(parse_mark_text('-1'), Decimal('-1'))


class EnterMarksDecimalEntryTests(TestCase):
    """The enter-marks view accepts what marks_grid.js normalises."""

    def setUp(self):
        self.institution = Institution.objects.create(name='Decimal School', classes='6')
        self.user = get_user_model().objects.create_superuser(
            username='decimal-admin', password='password',
        )
        self.client.force_login(self.user)
        self.subject = Subject.objects.create(code='DEC1', name='DecimalSub', full_marks=100)
        SubjectRequirement.objects.create(
            institution=self.institution, admission_class='6',
            subject=self.subject, requirement_type='MANDATORY',
        )
        self.exam = Exam.objects.create(
            name='Decimal Exam', exam_type='SECOND_TERM', institution=self.institution,
            admission_class='6', session='2026',
        )
        self.student = Student.objects.create(
            institution=self.institution, student_id='DEC001', name='Decimal Kid',
            admission_class='6', section='A', roll_no=1, admission_year=2026,
        )

    def _marks_url(self):
        return reverse('enter_marks', args=[self.exam.pk, self.subject.pk])

    def _save(self, value):
        return self.client.post(self._marks_url(), {f'marks_{self.student.pk}': value})

    def _mark(self):
        return ExamMark.objects.get(
            exam=self.exam, student=self.student, subject=self.subject,
        )

    def test_bengali_digits_are_saved_as_numbers(self):
        self._save('৭৫,৫')
        self.assertEqual(self._mark().marks_obtained, Decimal('75.5'))

    def test_comma_decimal_separator_is_saved(self):
        self._save('82,25')
        self.assertEqual(self._mark().marks_obtained, Decimal('82.25'))

    def test_ascii_decimal_still_works(self):
        self._save('91.75')
        self.assertEqual(self._mark().marks_obtained, Decimal('91.75'))

    def test_text_that_is_not_a_number_is_skipped_with_a_message(self):
        response = self._save('ninety'), self.client.get(self._marks_url())
        messages = [str(m) for m in response[1].context['messages']]
        self.assertFalse(ExamMark.objects.filter(exam=self.exam).exists())
        self.assertTrue(
            any('not a number' in message for message in messages),
            f'expected an error message, got {messages}',
        )

    def test_marks_above_full_marks_are_skipped(self):
        self._save('১০১')
        self.assertFalse(ExamMark.objects.filter(exam=self.exam).exists())

    def test_more_than_two_decimal_places_are_skipped(self):
        self._save('75.555')
        self.assertFalse(ExamMark.objects.filter(exam=self.exam).exists())
        page = self.client.get(self._marks_url())
        messages = [str(m) for m in page.context['messages']]
        self.assertTrue(
            any('2 decimal places' in message for message in messages),
            f'expected a decimal-place message, got {messages}',
        )

    def test_two_decimal_places_are_saved(self):
        self._save('75.55')
        self.assertEqual(self._mark().marks_obtained, Decimal('75.55'))

    def test_editing_an_existing_total_replaces_the_old_mark(self):
        mark = ExamMark.objects.create(
            exam=self.exam,
            student=self.student,
            subject=self.subject,
            marks_obtained=Decimal('20'),
            cq_obtained=Decimal('15'),
        )

        self._save('42.5')

        mark.refresh_from_db()
        self.assertEqual(mark.marks_obtained, Decimal('42.50'))
        self.assertIsNone(mark.cq_obtained)
        self.assertIsNone(mark.mcq_obtained)
        self.assertIsNone(mark.practical_obtained)
        self.assertIsNone(mark.weekly_test_obtained)

    def test_a_blank_box_saves_nothing(self):
        self._save('')
        self.assertFalse(ExamMark.objects.filter(exam=self.exam).exists())

    def test_saving_stays_on_the_same_subject_instead_of_the_exam_list(self):
        """Save must not bounce the teacher out to the exam list.

        After a save the exam + subject page comes back (with the values just
        entered), so the next subject is one "Back to Subjects" click away
        instead of a fresh exam/subject hunt from the exam list.
        """
        response = self._save('৭৫')
        self.assertRedirects(
            response, self._marks_url(), fetch_redirect_response=False,
        )
        page = self.client.get(response['Location'])
        self.assertEqual(page.context['exam'].pk, self.exam.pk)
        self.assertEqual(page.context['subject'].pk, self.subject.pk)
        self.assertEqual(self._mark().marks_obtained, Decimal('75'))

    def test_a_rejected_value_also_stays_on_the_same_subject(self):
        response = self._save('101')
        self.assertRedirects(
            response, self._marks_url(), fetch_redirect_response=False,
        )

    def test_the_page_renders_decimal_friendly_boxes(self):
        page = self.client.get(self._marks_url())
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, 'inputmode="decimal"')
        self.assertContains(page, 'data-mark-input')
        self.assertContains(page, 'data-marks-grid')
        self.assertContains(page, 'marks_grid.js')
        self.assertNotContains(page, 'type="number"')
