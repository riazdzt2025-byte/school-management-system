"""Update Student IDs by Roll: preview, ID swaps, blocked rows, isolation."""
import io
import re

import openpyxl
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from .models import AuditLog, Exam, ExamMark, Institution, InstitutionAccess, Student, Subject, SubjectRequirement
from .student_id_update import SheetError, build_plan, names_agree, read_sheet


def make_sheet(rows, headers=('Roll No.', 'ID No.', "Student's Name", 'Contact')):
    workbook = openpyxl.Workbook()
    workbook.active.append(list(headers))
    for row in rows:
        workbook.active.append(list(row))
    return workbook_upload(workbook)


def workbook_upload(workbook, filename='ids.xlsx'):
    buffer = io.BytesIO()
    workbook.save(buffer)
    return SimpleUploadedFile(filename, buffer.getvalue())


class StudentIdUpdateTests(TestCase):
    def setUp(self):
        self.school = Institution.objects.create(name='ID School', classes='7,8')
        self.other = Institution.objects.create(name='Other School', classes='8')
        self.user = get_user_model().objects.create_user('id-clerk', password='password')
        self.user.user_permissions.add(
            Permission.objects.get(codename='change_student'),
            Permission.objects.get(codename='view_student'),
        )
        InstitutionAccess.objects.create(
            user=self.user, institution=self.school, department='Office', is_active=True,
        )
        self.client.force_login(self.user)
        self.url = reverse('update_student_ids')

    def student(self, roll, student_id, name='Same Name', **extra):
        values = {
            'institution': self.school, 'admission_class': '8', 'admission_year': 2098,
            'guardian_contact_no': '01812345678', **extra,
        }
        return Student.objects.create(roll_no=roll, student_id=student_id, name=name, **values)

    def preview(self, rows, **extra):
        return self.client.post(self.url, {
            'institution': self.school.pk, 'admission_class': '8', 'section': '',
            'excel_file': make_sheet(rows), **extra,
        })

    def confirm(self, response, **extra):
        html = response.content.decode()
        return self.client.post(self.url, {
            'sheet': re.search(r'name="sheet" value="([^"]+)"', html).group(1),
            'fingerprint': re.search(r'name="fingerprint" value="([^"]+)"', html).group(1),
            **extra,
        })

    def ids(self):
        return dict(Student.objects.filter(institution=self.school).values_list('roll_no', 'student_id'))

    def test_preview_saves_nothing_and_confirm_swaps_ids(self):
        first, _ = self.student(1, '209808001'), self.student(2, '209808002')
        self.student(3, '209808003', admission_class='08')
        response = self.preview([
            (1, 209808002, 'Same Name'), (2, '209808001', 'Same Name'), (3, '20990X999', 'Same Name'),
        ])
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.ids(), {1: '209808001', 2: '209808002', 3: '209808003'})
        response = self.confirm(response)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.ids(), {1: '209808002', 2: '209808001', 3: '20990X999'})
        entry = AuditLog.objects.get(action='student_ids_updated_by_roll')
        self.assertEqual(entry.institution, self.school)
        self.assertIn(
            {'student': first.pk, 'roll': 1, 'old': '209808001', 'new': '209808002'}, entry.details['ids'],
        )

    def test_only_the_id_changes(self):
        student = self.student(1, '209808001', section='A')
        before = Student.objects.filter(pk=student.pk).values().get()
        self.confirm(self.preview([(1, '209906066', 'Same Name')]))
        after = Student.objects.filter(pk=student.pk).values().get()
        self.assertEqual({**before, 'student_id': '209906066'}, after)

    def test_unlisted_student_holding_a_listed_id_gets_a_fresh_one(self):
        self.student(1, '209808001')
        self.student(36, '209808036')
        response = self.preview([(1, '209808036', 'Same Name'), (40, '209808050', 'Nobody')])
        self.assertEqual(response.context['plan']['displaced'][0]['new_id'], '209808051')
        self.confirm(response)
        self.assertEqual(self.ids(), {1: '209808036', 36: '209808051'})

    def test_id_held_outside_the_class_blocks_the_row_and_those_depending_on_it(self):
        self.student(1, '209808001')
        self.student(2, '209808002')
        self.student(3, '209808003')
        outsider = self.student(1, '209906001', institution=self.other)
        response = self.preview([
            (1, '209906001', ''), (2, '209808001', ''), (3, '209906099', ''),
        ])
        self.assertEqual([row['roll'] for row in response.context['plan']['skipped']], [1, 2])
        self.confirm(response)
        self.assertEqual(self.ids(), {1: '209808001', 2: '209808002', 3: '209906099'})
        outsider.refresh_from_db()
        self.assertEqual(outsider.student_id, '209906001')

    def test_repeated_roll_needs_a_section(self):
        self.student(1, 'A1', section='A')
        self.student(1, 'B1', section='B')
        response = self.preview([(1, '209906001', '')])
        self.assertEqual(response.context['plan']['changes'], [])
        self.assertIn('choose the section', response.context['plan']['skipped'][0]['reason'])
        self.confirm(self.preview([(1, '209906001', '')], section='b'))
        self.assertEqual(
            set(Student.objects.values_list('section', 'student_id')), {('A', 'A1'), ('B', '209906001')},
        )

    def test_repeated_roll_in_sheet_skips_only_that_roll(self):
        self.student(1, 'OLD1')
        self.student(2, 'OLD2')
        response = self.preview([(1, 'NEW1', ''), (1, 'NEW2', ''), (2, 'NEW3', '')])
        plan = response.context['plan']
        self.assertEqual([row['roll'] for row in plan['skipped']], [1, 1])
        self.assertTrue(all('on the sheet 2 times' in row['reason'] for row in plan['skipped']))
        self.assertEqual([row['roll'] for row in plan['changes']], [2])
        self.assertEqual(plan['unlisted'], [])
        self.confirm(response)
        self.assertEqual(self.ids(), {1: 'OLD1', 2: 'NEW3'})

    def test_identical_repeated_roll_rows_are_skipped_together(self):
        self.student(1, 'OLD1')
        self.student(2, 'OLD2')
        response = self.preview([(1, 'NEW1', ''), (1, 'NEW1', ''), (2, 'NEW2', '')])
        self.assertEqual(len(response.context['plan']['skipped']), 2)
        self.confirm(response)
        self.assertEqual(self.ids(), {1: 'OLD1', 2: 'NEW2'})

    def test_repeated_database_roll_in_selected_section_is_skipped(self):
        self.student(1, 'OLD1', section='A')
        self.student(1, 'OLD2', section='A')
        self.student(2, 'OLD3', section='A')
        response = self.preview([(1, 'NEW1', ''), (2, 'NEW2', '')], section='A')
        self.assertIn('in this section', response.context['plan']['skipped'][0]['reason'])
        self.confirm(response)
        self.assertEqual(set(Student.objects.values_list('student_id', flat=True)), {'OLD1', 'OLD2', 'NEW2'})

    def test_case_insensitive_id_collision_is_not_guessed(self):
        self.student(1, 'OLD1')
        self.student(2, 'OLD2')
        self.student(3, 'DuP', institution=self.other)
        self.student(4, 'dup', institution=self.other)
        response = self.preview([(1, 'DUP', ''), (2, 'NEW2', '')])
        self.assertIn('More than one student', response.context['plan']['skipped'][0]['reason'])
        self.confirm(response)
        self.assertEqual(self.ids(), {1: 'OLD1', 2: 'NEW2'})
        self.assertEqual(set(Student.objects.filter(institution=self.other).values_list('student_id', flat=True)), {'DuP', 'dup'})

    def test_archived_and_inactive_students_are_not_matched(self):
        self.student(1, 'OLD1', is_archived=True)
        self.student(2, 'OLD2', status='TRANSFERRED')
        plan = self.preview([(1, 'NEW1', ''), (2, 'NEW2', '')]).context['plan']
        self.assertEqual((plan['changes'], len(plan['skipped'])), ([], 2))

    def test_differing_name_must_be_confirmed(self):
        self.student(1, '209808001', name='Karim Uddin')
        response = self.preview([(1, '209906001', 'Fatema Begum')])
        self.assertEqual(response.context['plan']['name_differs'], 1)
        self.assertEqual(self.confirm(response).status_code, 200)
        self.assertEqual(self.ids(), {1: '209808001'})
        self.confirm(response, names_checked='1')
        self.assertEqual(self.ids(), {1: '209906001'})

    def test_name_mismatch_is_shown_and_confirmed_even_when_id_is_unchanged(self):
        self.student(1, '209808001', name='Karim Uddin')
        response = self.preview([(1, '209808001', 'Fatema Begum')])
        self.assertEqual(response.context['plan']['changes'], [])
        self.assertEqual(response.context['plan']['name_differs'], 1)
        self.assertEqual(response.context['plan']['unchanged_mismatches'][0]['list_name'], 'Fatema Begum')
        self.assertContains(response, 'আইডি ঠিক আছে, কিন্তু নাম মিলছে না')
        self.assertContains(response, 'Confirm Preview')
        self.assertEqual(self.confirm(response).status_code, 200)
        self.assertEqual(self.confirm(response, names_checked='1').status_code, 302)
        self.assertFalse(AuditLog.objects.filter(action='student_ids_updated_by_roll').exists())
        self.assertEqual(self.ids(), {1: '209808001'})

    def test_stale_preview_is_not_applied(self):
        student = self.student(1, '209808001')
        response = self.preview([(1, '209906001', '')])
        Student.objects.filter(pk=student.pk).update(student_id='209808009')
        self.assertContains(self.confirm(response), 'nothing was saved')
        self.assertEqual(self.ids(), {1: '209808009'})

    def test_tampered_sheet_and_foreign_institution_are_refused(self):
        self.student(1, '209808001')
        response = self.client.post(self.url, {'sheet': 'forged', 'fingerprint': 'x'})
        self.assertRedirects(response, self.url)
        response = self.preview([(1, '209906001', '')], institution=self.other.pk)
        self.assertIn('institution', response.context['form'].errors)

        response = self.preview([(1, '209906001', '')])
        InstitutionAccess.objects.filter(user=self.user).update(institution=self.other)
        self.assertEqual(self.confirm(response).status_code, 404)
        self.assertEqual(self.ids(), {1: '209808001'})

    def test_permission_and_menu(self):
        response = self.client.get(self.url, {'institution': self.school.pk, 'admission_class': '8'})
        self.assertContains(response, '<option value="8" selected>')
        self.assertContains(self.client.get(reverse('student_list')), self.url)
        self.assertContains(self.client.get(reverse('usage_guide')), 'id="student-id-guide"')
        self.user.user_permissions.clear()
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.assertNotContains(self.client.get(reverse('usage_guide')), 'id="student-id-guide"')

    def test_bad_sheets_are_rejected_whole(self):
        for rows, expected in (
            ([(1, 'x1'), (2, 'X1')], 'ID X1 is on the sheet 2 times'),
            ([('one', 'X1')], 'is not a roll number'),
            ([(1, 'X/1')], 'is not a valid ID'),
            ([(1, None)], 'is not a valid ID'),
            ([], 'no student rows'),
        ):
            with self.subTest(expected), self.assertRaises(SheetError) as caught:
                read_sheet(make_sheet(rows))
            self.assertIn(expected, str(caught.exception))
        with self.assertRaises(SheetError):
            read_sheet(make_sheet([(1, 'X1')], headers=('A', 'B')))
        with self.assertRaises(SheetError):
            read_sheet(SimpleUploadedFile('ids.xlsx', b'not a workbook'))

    def test_bangla_digits_and_name_comparison(self):
        rows = read_sheet(make_sheet([('১', '২০৯৯০৬০৬৬', ' Test  Name ')]))
        self.assertEqual(rows, [{'roll': 1, 'student_id': '209906066', 'name': 'Test Name'}])
        self.assertTrue(names_agree('MD. RAHIM UDDIN', 'Rahim Uddin'))
        self.assertTrue(names_agree('Tasnim Akter', 'Akter Tasneem'))
        self.assertFalse(names_agree('Karim Uddin', 'Fatema Begum'))

    def test_header_aliases_and_nonactive_data_sheet(self):
        workbook = openpyxl.Workbook()
        workbook.active.title = 'Instructions'
        workbook.active.append(['Read this first'])
        data = workbook.create_sheet('Students')
        data.append(['Name of Student', 'ID_No.', 'Roll_No.'])
        data.append(['Karim Uddin', '0012', 3])
        self.assertEqual(read_sheet(workbook_upload(workbook)), [
            {'roll': 3, 'student_id': '0012', 'name': 'Karim Uddin'},
        ])
        rows = read_sheet(make_sheet([(1, '0012', 'Karim')], headers=('রোল নং।', 'আইডি নম্বর', 'শিক্ষার্থীর নাম')))
        self.assertEqual(rows[0]['student_id'], '0012')

    def test_multiple_data_sheets_are_rejected_instead_of_guessing(self):
        workbook = openpyxl.Workbook()
        workbook.active.append(['Roll', 'ID'])
        workbook.active.append([1, 'A1'])
        second = workbook.create_sheet('Another class')
        second.append(['Roll', 'ID'])
        second.append([1, 'B1'])
        with self.assertRaisesMessage(SheetError, 'More than one worksheet'):
            read_sheet(workbook_upload(workbook))

    def test_named_class_case_variants_and_displacement(self):
        self.school.classes = '7,8,D1'
        self.school.save(update_fields=['classes'])
        self.student(1, 'OLD1', admission_class='D1')
        self.student(2, '2098D1001', admission_class='d1')
        plan = build_plan(self.school, 'D1', '', [
            {'roll': 1, 'student_id': '2098D1001', 'name': ''},
        ])
        self.assertEqual(plan['changes'][0]['new_id'], '2098D1001')
        self.assertEqual(plan['displaced'][0]['new_id'], '2098D1002')
        response = self.preview([(1, '2098D1001', '')], admission_class='D1')
        self.assertEqual(len(response.context['plan']['changes']), 1)
        self.confirm(response)
        self.assertEqual(self.ids(), {1: '2098D1001', 2: '2098D1002'})

    def exam_subject(self, published=False):
        subject = Subject.objects.create(code='IDM', name='ID Marks', full_marks=100)
        SubjectRequirement.objects.create(
            institution=self.school, admission_class='8', subject=subject, requirement_type='MANDATORY',
        )
        exam = Exam.objects.create(
            institution=self.school, name='ID Exam', exam_type='SECOND_TERM', admission_class='8',
            section='A', session='2098', is_published=published,
        )
        return exam, subject

    def test_updated_id_appears_on_student_reports_cards_and_downloads(self):
        student = self.student(1, '209808001', name='Karim Uddin', section='A')
        exam, subject = self.exam_subject(published=True)
        mark = ExamMark.objects.create(exam=exam, student=student, subject=subject, marks_obtained=81)
        self.user.user_permissions.add(Permission.objects.get(codename='add_exammark'))
        self.assertEqual(self.confirm(self.preview([(1, '209906066', 'Karim Uddin')])).status_code, 302)
        for url in (
            reverse('student_detail', args=[student.pk]),
            reverse('student_id_card', args=[student.pk]),
            reverse('student_exams', args=[student.pk]),
            reverse('result_card', args=[exam.pk, student.pk]),
            reverse('published_results', args=[exam.pk]),
        ):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertContains(response, '209906066')
                self.assertNotContains(response, '209808001')
        response = self.client.get(reverse('student_list'), {'institution': self.school.pk, 'admission_class': '8'})
        self.assertContains(response, '209906066')
        self.assertNotContains(response, '209808001')
        for url, params in (
            (reverse('download_student_list'), {'institution': self.school.pk, 'admission_class': '8'}),
            (reverse('download_marks_import_template', args=[exam.pk]), {'subject': subject.pk}),
            (reverse('download_result_sheet', args=[exam.pk, 'published', 'xlsx']), {}),
        ):
            with self.subTest(url=url):
                response = self.client.get(url, params)
                self.assertEqual(response.status_code, 200)
                workbook = openpyxl.load_workbook(io.BytesIO(response.content))
                values = {str(cell.value) for sheet in workbook for row in sheet for cell in row if cell.value is not None}
                self.assertIn('209906066', values)
                self.assertNotIn('209808001', values)
        mark.refresh_from_db()
        self.assertEqual((mark.student_id, mark.marks_obtained), (student.pk, 81))

    def test_old_marks_sheet_with_swapped_ids_uses_roll_and_name(self):
        first = self.student(1, '209808001', name='Karim Uddin', section='A')
        second = self.student(2, '209808002', name='Fatema Begum', section='A')
        exam, subject = self.exam_subject()
        self.user.user_permissions.add(Permission.objects.get(codename='add_exammark'))
        workbook = openpyxl.Workbook()
        sheet = workbook.active
        sheet.append(['Roll No.', 'ID No.', 'Student Name', 'Marks'])
        sheet.append([1, '209808001', 'Karim Uddin', 81])
        sheet.append([2, '209808002', 'Fatema Begum', 72])
        upload = workbook_upload(workbook, 'marks.xlsx')
        self.assertEqual(self.confirm(self.preview([
            (1, '209808002', 'Karim Uddin'), (2, '209808001', 'Fatema Begum'),
        ])).status_code, 302)
        response = self.client.post(reverse('import_exam_marks', args=[exam.pk]), {
            'subject': subject.pk, 'excel_file': upload,
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(dict(ExamMark.objects.filter(exam=exam).values_list('student_id', 'marks_obtained')), {
            first.pk: 81, second.pk: 72,
        })

    def test_id_only_marks_sheet_rejects_reassigned_ids(self):
        first = self.student(1, '209808001', name='Karim Uddin', section='A')
        self.student(2, '209808002', name='Fatema Begum', section='A')
        exam, subject = self.exam_subject()
        self.user.user_permissions.add(Permission.objects.get(codename='add_exammark'))
        self.confirm(self.preview([(1, '209808002', 'Karim Uddin'), (2, '209808001', 'Fatema Begum')]))
        workbook = openpyxl.Workbook()
        sheet = workbook.active
        sheet.append(['Student ID', 'Subject Code', 'Marks'])
        sheet.append(['209808001', subject.code, 81])
        response = self.client.post(reverse('import_exam_marks', args=[exam.pk]), {
            'subject': subject.pk, 'excel_file': workbook_upload(workbook, 'marks.xlsx'),
        })
        self.assertContains(response, 'ID was reassigned to another student')
        self.assertFalse(ExamMark.objects.filter(exam=exam, student=first).exists())

    def test_id_only_marks_sheet_can_use_an_unambiguous_old_id(self):
        student = self.student(1, '209808001', name='Karim Uddin', section='A')
        exam, subject = self.exam_subject()
        self.user.user_permissions.add(Permission.objects.get(codename='add_exammark'))
        self.confirm(self.preview([(1, '209906066', 'Karim Uddin')]))
        workbook = openpyxl.Workbook()
        sheet = workbook.active
        sheet.append(['Student ID', 'Subject Code', 'Marks'])
        sheet.append(['209808001', subject.code, 81])
        response = self.client.post(reverse('import_exam_marks', args=[exam.pk]), {
            'subject': subject.pk, 'excel_file': workbook_upload(workbook, 'marks.xlsx'),
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(ExamMark.objects.get(exam=exam, student=student).marks_obtained, 81)

    def test_old_marks_id_now_held_outside_the_exam_is_not_used_as_an_alias(self):
        student = self.student(1, '209808001', name='Karim Uddin', section='A')
        exam, subject = self.exam_subject()
        self.user.user_permissions.add(Permission.objects.get(codename='add_exammark'))
        self.confirm(self.preview([(1, '209906066', 'Karim Uddin')]))
        self.student(2, '209808001', institution=self.other)
        workbook = openpyxl.Workbook()
        sheet = workbook.active
        sheet.append(['Student ID', 'Subject Code', 'Marks'])
        sheet.append(['209808001', subject.code, 81])
        response = self.client.post(reverse('import_exam_marks', args=[exam.pk]), {
            'subject': subject.pk, 'excel_file': workbook_upload(workbook, 'marks.xlsx'),
        })
        self.assertEqual(response.status_code, 302)
        self.assertFalse(ExamMark.objects.filter(exam=exam, student=student).exists())
