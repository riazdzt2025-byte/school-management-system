"""Update Student IDs by Roll: preview, ID swaps, blocked rows, isolation."""
import io
import re

import openpyxl
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from .models import AuditLog, Institution, InstitutionAccess, Student
from .student_id_update import SheetError, names_agree, read_sheet


def make_sheet(rows, headers=('Roll No.', 'ID No.', "Student's Name", 'Contact')):
    workbook = openpyxl.Workbook()
    workbook.active.append(list(headers))
    for row in rows:
        workbook.active.append(list(row))
    buffer = io.BytesIO()
    workbook.save(buffer)
    return SimpleUploadedFile('ids.xlsx', buffer.getvalue())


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
        self.user.user_permissions.clear()
        self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_bad_sheets_are_rejected_whole(self):
        for rows, expected in (
            ([(1, 'X1'), (1, 'X2')], 'Roll 1 is on the sheet 2 times'),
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
