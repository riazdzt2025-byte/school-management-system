"""Bottom-pinned Save bar for long forms (2026-12-14 owner request).

The owner's complaint: on the long data-entry screens the Save button sits at
the very bottom, so filing a student, a marks sheet or a receipt meant
scrolling to the end of the page first.

The fix is one shared, opt-in mechanism:

* ``students/static/students/css/sticky_form_actions.css`` styles the bar,
  ``students/static/students/js/sticky_form_actions.js`` builds it, and both
  are loaded by ``base.html`` (and by the standalone public admission page);
* a template opts in with ``data-sticky-save`` on the form and
  ``data-sticky-save-button`` on the button(s) to mirror.

These tests pin the contracts that keep that mechanism honest: every opted-in
form has at least one button to mirror, the assets are actually loaded, the
bar never prints, and the real buttons stay in the form untouched.
"""
import re
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

APP_TEMPLATES = Path(settings.BASE_DIR) / 'students' / 'templates' / 'students'
PROJECT_TEMPLATES = Path(settings.BASE_DIR) / 'school_system' / 'templates' / 'students'
STATIC = Path(settings.BASE_DIR) / 'students' / 'static' / 'students'

FORM_MARKER = 'data-sticky-save'
BUTTON_MARKER = 'data-sticky-save-button'
# Prose and comments mention the attribute names too, so look for them where
# they matter: on a real <form> / <button> tag.
FORM_RE = re.compile(r'<form\b[^>]*\bdata-sticky-save\b', re.IGNORECASE)
BUTTON_RE = re.compile(r'<button\b[^>]*\bdata-sticky-save-button\b', re.IGNORECASE)
CSS_PATH = STATIC / 'css' / 'sticky_form_actions.css'
JS_PATH = STATIC / 'js' / 'sticky_form_actions.js'


def template_paths():
    return sorted(list(APP_TEMPLATES.glob('*.html')) + list(PROJECT_TEMPLATES.glob('*.html')))


class StickyFormMarkerTests(TestCase):
    def test_every_opted_in_form_has_a_button_to_mirror(self):
        offenders = []
        for path in template_paths():
            source = path.read_text(encoding='utf-8')
            if FORM_RE.search(source) and not BUTTON_RE.search(source):
                offenders.append(path.name)
        self.assertEqual(offenders, [], 'a marked form with nothing to mirror')

    def test_buttons_are_only_marked_inside_marked_templates(self):
        offenders = [
            path.name for path in template_paths()
            if BUTTON_RE.search(path.read_text(encoding='utf-8'))
            and not FORM_RE.search(path.read_text(encoding='utf-8'))
        ]
        self.assertEqual(offenders, [], 'a mirrored button on a form that never gets the bar')

    def test_the_long_entry_screens_are_all_opted_in(self):
        expected = {
            'add_student.html',              # school_system/templates — student admission
            'admission_application_form.html',
            'add_exam.html',
            'enter_marks.html',
            'mark_evaluation_settings.html',
            'mark_attendance_bulk.html',
            'import_students.html',
            'import_exam_marks.html',
            'add_money_receipt.html',
            'add_voucher.html',
            'add_salary_sheet.html',
            'add_employee.html',
            'issue_tc.html',
            'issue_certificate.html',
            'student_promotion.html',
            'teacher_assignment_form.html',
            'public_admission_form.html',
        }
        marked = {
            path.name for path in template_paths()
            if FORM_RE.search(path.read_text(encoding='utf-8'))
        }
        self.assertEqual(expected - marked, set(), 'these forms should offer the pinned Save bar')

    def test_row_action_and_toggle_forms_stay_untouched(self):
        # Small inline forms (publish toggle, row buttons) must never grow a
        # floating bar — they are always in view where they are used.
        for name in ('_exam_row_actions.html', 'notice_list.html',
                     'subject_requirement_list.html', 'salary_sheet_list.html'):
            source = (APP_TEMPLATES / name).read_text(encoding='utf-8')
            self.assertIsNone(FORM_RE.search(source), name)


class StickyFormAssetTests(TestCase):
    def test_base_layout_loads_the_bar_css_and_script(self):
        base = (APP_TEMPLATES / 'base.html').read_text(encoding='utf-8')
        self.assertIn("students/css/sticky_form_actions.css", base)
        self.assertIn("students/js/sticky_form_actions.js", base)

    def test_the_public_admission_page_loads_them_too(self):
        page = (APP_TEMPLATES / 'public_admission_form.html').read_text(encoding='utf-8')
        self.assertIn("students/css/sticky_form_actions.css", page)
        self.assertIn("students/js/sticky_form_actions.js", page)

    def test_bar_css_is_fixed_to_the_bottom_and_never_prints(self):
        css = CSS_PATH.read_text(encoding='utf-8')
        bar_block = css.split('.sticky-form-bar {', 1)[1].split('}', 1)[0]
        self.assertIn('position: fixed', bar_block)
        self.assertIn('bottom: 0', bar_block)
        self.assertIn('.sticky-form-bar.is-visible', css)
        print_block = css.split('@media print {', 1)[1]
        self.assertIn('.sticky-form-bar { display: none !important; }', print_block)

    def test_phone_bar_clears_the_teacher_bottom_nav(self):
        css = CSS_PATH.read_text(encoding='utf-8')
        self.assertIn('body.has-teacher-bottomnav .sticky-form-bar', css)
        self.assertIn('body.has-sticky-form-bar .main', css)

    def test_the_page_reserves_room_so_the_bar_never_covers_the_last_field(self):
        css = CSS_PATH.read_text(encoding='utf-8')
        space_block = css.split('@media screen {', 1)[1].split('}', 1)[0]
        self.assertIn('padding-bottom', space_block)

    def test_the_script_shows_the_bar_only_while_the_real_buttons_are_off_screen(self):
        script = JS_PATH.read_text(encoding='utf-8')
        self.assertIn('IntersectionObserver', script)
        self.assertIn('form[data-sticky-save]', script)
        self.assertIn('[data-sticky-save-button]', script)


class StickyFormRenderTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_superuser(
            username='sticky-forms-admin', password='password',
        )
        self.client.force_login(self.user)

    def test_add_student_page_mirrors_both_save_buttons(self):
        response = self.client.get(reverse('add_student'))
        self.assertEqual(response.status_code, 200)
        html = response.content.decode('utf-8')
        self.assertIn('data-sticky-save', html)
        self.assertIn('data-sticky-save-button', html)
        # The real buttons keep their own behaviour.
        self.assertIn('name="save_add_another"', html)
        self.assertIn('Save Student', html)

    def test_expense_voucher_form_is_opted_in(self):
        response = self.client.get(reverse('add_voucher'))
        self.assertEqual(response.status_code, 200)
        html = response.content.decode('utf-8')
        self.assertIn('<form method="post" data-sticky-save>', html)
        self.assertIn('data-sticky-save-button', html)

    def test_usage_guide_mentions_the_pinned_save_button(self):
        response = self.client.get(reverse('usage_guide'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="sticky-save-tip"')
