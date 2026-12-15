"""Top-pinned Save and navigation actions for long forms.

The toolbar is opt-in, always available while editing, and never prints. The
original controls remain in the form for browsers without JavaScript; footer
navigation is mirrored as real links, including marks' subject/exam routes.
"""
import re
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import Exam, Institution, Student, Subject, SubjectRequirement

APP_TEMPLATES = Path(settings.BASE_DIR) / 'students' / 'templates' / 'students'
PROJECT_TEMPLATES = Path(settings.BASE_DIR) / 'school_system' / 'templates' / 'students'
STATIC = Path(settings.BASE_DIR) / 'students' / 'static' / 'students'

FORM_RE = re.compile(r'<form\b[^>]*\bdata-sticky-save(?=\s|=|>)', re.IGNORECASE)
BUTTON_RE = re.compile(r'<button\b[^>]*\bdata-sticky-save-button(?=\s|=|>)', re.IGNORECASE)
LINK_RE = re.compile(r'<a\b[^>]*\bdata-sticky-save-link(?=\s|=|>)', re.IGNORECASE)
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

    def test_buttons_and_links_are_only_marked_inside_marked_templates(self):
        for path in template_paths():
            source = path.read_text(encoding='utf-8')
            if BUTTON_RE.search(source) or LINK_RE.search(source):
                self.assertIsNotNone(FORM_RE.search(source), path.name)

    def test_the_long_entry_screens_are_all_opted_in(self):
        expected = {
            'add_student.html', 'admission_application_form.html', 'add_exam.html',
            'enter_marks.html', 'mark_evaluation_settings.html', 'mark_attendance_bulk.html',
            'import_students.html', 'import_exam_marks.html', 'add_money_receipt.html',
            'add_voucher.html', 'add_salary_sheet.html', 'add_employee.html',
            'issue_tc.html', 'issue_certificate.html', 'student_promotion.html',
            'teacher_assignment_form.html', 'public_admission_form.html',
        }
        marked = {
            path.name for path in template_paths()
            if FORM_RE.search(path.read_text(encoding='utf-8'))
        }
        self.assertEqual(expected - marked, set(), 'these forms should offer the pinned Save bar')

    def test_marks_and_student_navigation_are_marked_for_the_top_bar(self):
        marks = (APP_TEMPLATES / 'enter_marks.html').read_text(encoding='utf-8')
        self.assertEqual(len(LINK_RE.findall(marks)), 2)
        self.assertIn('Back to Subjects', marks)
        self.assertIn('Exam List', marks)
        student = (PROJECT_TEMPLATES / 'add_student.html').read_text(encoding='utf-8')
        self.assertIsNotNone(LINK_RE.search(student))
        self.assertIn('Cancel', student)

    def test_row_action_and_toggle_forms_stay_untouched(self):
        for name in ('_exam_row_actions.html', 'notice_list.html',
                     'subject_requirement_list.html', 'salary_sheet_list.html'):
            source = (APP_TEMPLATES / name).read_text(encoding='utf-8')
            self.assertIsNone(FORM_RE.search(source), name)


class StickyFormAssetTests(TestCase):
    def test_base_layout_loads_the_bar_css_and_script(self):
        base = (APP_TEMPLATES / 'base.html').read_text(encoding='utf-8')
        self.assertIn('students/css/sticky_form_actions.css', base)
        self.assertIn('students/js/sticky_form_actions.js', base)

    def test_the_public_admission_page_loads_them_too(self):
        page = (APP_TEMPLATES / 'public_admission_form.html').read_text(encoding='utf-8')
        self.assertIn('students/css/sticky_form_actions.css', page)
        self.assertIn('students/js/sticky_form_actions.js', page)
        self.assertIn('<body class="public-admission">', page)

    def test_bar_css_is_fixed_to_the_top_and_never_prints(self):
        css = CSS_PATH.read_text(encoding='utf-8')
        bar_block = css.split('.sticky-form-bar {', 1)[1].split('}', 1)[0]
        self.assertIn('position: fixed', bar_block)
        self.assertIn('top: 0', bar_block)
        self.assertNotRegex(bar_block, r'(?<![-\w])bottom:')
        self.assertIn('.sticky-form-bar.is-visible', css)
        print_block = css.split('@media print {', 1)[1]
        self.assertIn('.sticky-form-bar { display: none !important; }', print_block)

    def test_phone_bar_reserves_the_hamburger_but_public_page_uses_full_width(self):
        css = CSS_PATH.read_text(encoding='utf-8')
        mobile = css.split('@media (max-width: 768px) {', 1)[1].split('@media print', 1)[0]
        self.assertIn('left: 68px', mobile)
        self.assertIn('body.public-admission .sticky-form-bar { left: 0; }', mobile)
        self.assertIn('flex-wrap: wrap', css)
        self.assertNotIn('body.has-teacher-bottomnav .sticky-form-bar', css)

    def test_page_and_sticky_headers_reserve_room_for_the_top_bar(self):
        css = CSS_PATH.read_text(encoding='utf-8')
        screen = css.split('@media screen {', 1)[1].split('@media (max-width', 1)[0]
        self.assertIn('body.has-sticky-form-bar { padding-top: var(--sticky-form-bar-height', screen)
        self.assertIn('body.has-sticky-form-bar .page-header { top: var(--sticky-form-bar-height', screen)
        self.assertIn('scroll-padding-top', screen)
        self.assertIn('scroll-margin-top', screen)

    def test_table_headers_are_not_pushed_down_inside_their_scrollable_cards(self):
        """The bar must never offset thead th by its own height.

        .table-card (overflow: hidden) and .table-responsive (overflow-x: auto)
        are scroll containers, so position: sticky on thead th binds to the
        card, not the page. A positive top then pushes the column header down
        inside the card and it floats in the middle of the table over the
        student rows — the misplaced Roll / Student ID / Name / Marks Obtained
        row seen on Enter Marks. The candidate table in add_exam has the same
        wrapper (max-height scroll box), so it must keep top: 0 too.
        """
        css = re.sub(r'/\*.*?\*/', '', CSS_PATH.read_text(encoding='utf-8'), flags=re.S)
        screen = css.split('@media screen {', 1)[1].split('@media (max-width', 1)[0]
        self.assertNotRegex(
            screen, r'(?:table-card|cand-table)\s+thead\s+th\s*\{[^}]*\btop\s*:',
            'sticky table headers inside a scrollable card must keep their own top edge',
        )

    def test_marks_grid_keeps_the_sticky_header_rule_from_base(self):
        base = (APP_TEMPLATES / 'base.html').read_text(encoding='utf-8')
        self.assertIn('position: sticky; top: 0; z-index: 10;', base)
        marks = (APP_TEMPLATES / 'enter_marks.html').read_text(encoding='utf-8')
        self.assertIn('<div class="table-card">', marks)
        self.assertIn('<div class="table-responsive">', marks)

    def test_original_controls_are_only_hidden_on_screen_after_js_is_ready(self):
        css = CSS_PATH.read_text(encoding='utf-8')
        screen = css.split('@media screen {', 1)[1].split('@media (max-width', 1)[0]
        self.assertIn('form.sticky-form-actions-ready .sticky-form-original-control', screen)
        self.assertIn('form.sticky-form-actions-ready .sticky-form-original-actions', screen)
        self.assertIn('display: none !important', screen)
        self.assertNotIn('sticky-form-original-control', css.split('@media print {', 1)[1])

    def test_script_always_shows_marked_forms_and_measures_responsive_layout(self):
        script = JS_PATH.read_text(encoding='utf-8')
        self.assertIn('form[data-sticky-save]', script)
        self.assertIn('[data-sticky-save-button]', script)
        self.assertIn('a[data-sticky-save-link]', script)
        self.assertIn('ResizeObserver', script)
        self.assertIn('MutationObserver', script)
        self.assertIn('built.bar.classList.add(VISIBLE_CLASS)', script)


class StickyFormRenderTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_superuser(
            username='sticky-forms-admin', password='password',
        )
        self.client.force_login(self.user)

    def test_add_student_page_mirrors_both_save_buttons_and_cancel(self):
        response = self.client.get(reverse('add_student'))
        self.assertEqual(response.status_code, 200)
        html = response.content.decode('utf-8')
        self.assertIn('data-sticky-save', html)
        self.assertIn('data-sticky-save-button', html)
        self.assertIn('name="save_add_another"', html)
        self.assertIn('Save Student', html)
        self.assertIn(f'data-sticky-save-link href="{reverse("student_list")}"', html)

    def test_expense_voucher_form_is_opted_in(self):
        response = self.client.get(reverse('add_voucher'))
        self.assertEqual(response.status_code, 200)
        html = response.content.decode('utf-8')
        self.assertIn('<form method="post" data-sticky-save>', html)
        self.assertIn('data-sticky-save-button', html)
        self.assertIn(f'data-sticky-save-link href="{reverse("voucher_list")}"', html)

    def test_marks_page_exposes_subject_and_exam_navigation_with_group(self):
        institution = Institution.objects.create(name='Top Actions School', classes='9')
        subject = Subject.objects.create(code='TOP1', name='Top Paper', full_marks=100)
        SubjectRequirement.objects.create(
            institution=institution, admission_class='9', group='SCI',
            subject=subject, requirement_type='MANDATORY',
        )
        exam = Exam.objects.create(
            name='Top Exam', exam_type='FIRST_TERM', institution=institution,
            admission_class='9', session='2026',
        )
        Student.objects.create(
            institution=institution, student_id='TOP001', name='Top Student',
            admission_class='9', section='A', roll_no=1, group='SCI', admission_year=2026,
        )
        response = self.client.get(reverse('enter_marks', args=[exam.pk, subject.pk]), {'group': 'SCI'})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f'href="{reverse("select_marks_subject", args=[exam.pk])}?group=SCI"')
        self.assertContains(response, f'href="{reverse("exam_list")}"')
        self.assertContains(response, 'data-sticky-save-link')
        self.assertContains(response, 'Back to Subjects')
        self.assertContains(response, 'Exam List')

    def test_public_admission_keeps_its_original_submit_as_a_fallback(self):
        response = self.client.get(reverse('public_admission_apply'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'data-sticky-save-button')
        self.assertContains(response, 'Submit Application')
        self.assertContains(response, 'class="public-admission"')

    def test_usage_guide_explains_top_save_and_navigation(self):
        response = self.client.get(reverse('usage_guide'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="sticky-save-tip"')
        self.assertContains(response, 'উপরে ভেসে থাকা সেভ ও পেজের লিংক')
        self.assertContains(response, 'Back to Subjects / Exam List')
