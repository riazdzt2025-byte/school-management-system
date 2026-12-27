"""Gate duty: roll lookup across classes, same-day save, month/week/year reports."""
import datetime as dt

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from .drive_storage import drive_enabled
from .gate_duty import _shift_month, _tri_state
from .models import GateDutyRecord, Institution, Student


def _grant(user, *codenames):
    for codename in codenames:
        user.user_permissions.add(Permission.objects.get(codename=codename))


class GateDutyHelperTests(SimpleTestCase):
    def test_tri_state_maps_form_values(self):
        self.assertIs(_tri_state('1'), True)
        self.assertIs(_tri_state('0'), False)
        self.assertIsNone(_tri_state(''))
        self.assertIsNone(_tri_state('garbage'))

    def test_shift_month_wraps_year(self):
        self.assertEqual(_shift_month(2026, 1, -1), (2025, 12))
        self.assertEqual(_shift_month(2026, 12, 1), (2027, 1))


class GateDutyViewTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username='gate', password='pw-123456')
        _grant(self.user, 'view_student', 'change_student')
        self.client.force_login(self.user)
        self.school = Institution.objects.create(name='Gate School', classes='6,9')
        self.six = self._student('Synthetic Six', '6', 'A', 5)
        self.nine = self._student('Synthetic Nine', '9', '', 5)
        self.other_roll = self._student('Synthetic Other', '6', 'B', 7)

    def _student(self, name, admission_class, section, roll):
        return Student.objects.create(
            institution=self.school, name=name, admission_class=admission_class,
            section=section, roll_no=roll, guardian_contact_no='01700000000',
            admission_year=2026,
        )

    def test_roll_lookup_shows_every_class_with_same_roll(self):
        response = self.client.get(reverse('gate_duty_entry'), {'roll': '৫'})
        self.assertEqual(response.status_code, 200)
        names = {s.name for s in response.context['matches']}
        self.assertEqual(names, {'Synthetic Six', 'Synthetic Nine'})

    def test_selecting_student_shows_input_and_month_record(self):
        response = self.client.get(reverse('gate_duty_entry'), {'roll': '5', 'student': self.six.pk})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['student'], self.six)
        self.assertContains(response, 'সেভ করুন')

    def test_post_saves_todays_record_and_redirects(self):
        today = dt.date.today()
        response = self.client.post(reverse('gate_duty_entry'), {
            'roll': '5', 'student': self.six.pk, 'date': today.isoformat(),
            'hair_cut': '0', 'nails_cut': '1', 'belt': '', 'on_time': '0', 'uniform_ok': '1',
            'note': 'synthetic note',
        })
        self.assertEqual(response.status_code, 302)
        record = GateDutyRecord.objects.get(student=self.six, date=today)
        self.assertIs(record.hair_cut, False)
        self.assertIs(record.nails_cut, True)
        self.assertIsNone(record.belt)
        self.assertIs(record.on_time, False)
        self.assertEqual(record.note, 'synthetic note')

    def test_same_day_resave_updates_instead_of_duplicating(self):
        today = dt.date.today().isoformat()
        for value in ('0', '1'):
            self.client.post(reverse('gate_duty_entry'), {
                'student': self.six.pk, 'date': today, 'hair_cut': value,
            })
        self.assertEqual(GateDutyRecord.objects.filter(student=self.six).count(), 1)
        self.assertIs(GateDutyRecord.objects.get(student=self.six).hair_cut, True)

    def test_future_date_is_rejected(self):
        future = (dt.date.today() + dt.timedelta(days=3)).isoformat()
        self.client.post(reverse('gate_duty_entry'), {
            'student': self.six.pk, 'date': future, 'belt': '0',
        })
        self.assertFalse(GateDutyRecord.objects.filter(student=self.six).exists())

    def test_student_from_other_institution_is_not_reachable(self):
        from .models import InstitutionAccess
        foreign = Institution.objects.create(name='Other School', classes='6')
        stranger = Student.objects.create(
            institution=foreign, name='Synthetic Stranger', admission_class='6',
            roll_no=5, guardian_contact_no='01700000001', admission_year=2026,
        )
        scoped = get_user_model().objects.create_user(username='scoped-gate', password='pw-123456')
        _grant(scoped, 'view_student', 'change_student')
        InstitutionAccess.objects.create(
            user=scoped, institution=self.school, department='Office', is_active=True,
        )
        self.client.force_login(scoped)
        session = self.client.session
        session['selected_institution_id'] = self.school.pk
        session['selected_department'] = 'Office'
        session.save()
        response = self.client.get(reverse('gate_duty_entry'), {'roll': '5', 'student': stranger.pk})
        self.assertIsNone(response.context['student'])
        response = self.client.get(reverse('gate_duty_entry'), {'roll': '5', 'student': self.six.pk})
        self.assertEqual(response.context['student'], self.six)

    def test_monthly_report_counts_problems(self):
        today = dt.date.today()
        GateDutyRecord.objects.create(
            institution=self.school, student=self.six, date=today,
            hair_cut=False, on_time=False, uniform_ok=True,
        )
        response = self.client.get(reverse('gate_duty_report'), {'period': 'month', 'date': today.isoformat()})
        self.assertEqual(response.status_code, 200)
        row = response.context['rows'][0]
        self.assertEqual(row['student__name'], 'Synthetic Six')
        self.assertEqual(row['hair_bad'], 1)
        self.assertEqual(row['late'], 1)
        self.assertEqual(row['total'], 2)

    def test_report_class_filter(self):
        today = dt.date.today()
        GateDutyRecord.objects.create(institution=self.school, student=self.nine, date=today, belt=False)
        response = self.client.get(reverse('gate_duty_report'), {
            'period': 'year', 'date': today.isoformat(), 'admission_class': '6',
        })
        self.assertEqual(response.context['rows'], [])

    def test_week_report_uses_saturday_start(self):
        response = self.client.get(reverse('gate_duty_report'), {'period': 'week', 'date': '2026-12-27'})
        self.assertEqual(response.status_code, 200)
        self.assertIn('26/12/2026', response.context['label'])

    def test_requires_login(self):
        self.client.logout()
        response = self.client.get(reverse('gate_duty_entry'))
        self.assertEqual(response.status_code, 302)


class DriveSyncDisabledTests(SimpleTestCase):
    @override_settings(GOOGLE_DRIVE_ENABLED=False)
    def test_drive_is_off_by_default(self):
        self.assertFalse(drive_enabled())
