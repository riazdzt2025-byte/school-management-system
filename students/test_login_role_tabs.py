"""The eSkooly-style role-tab sign-in page.

/login/ offers three doors — Admin, Employee, Student — each with its own
avatar. Admin and Employee post the same credentials form (the Admin door
pins Department to Office; employees pick theirs); the Student door is an
information panel linking to the public admission services, because
students do not hold login accounts. The sign-up page shares the same light
split-card theme.
"""
from django.contrib.staticfiles import finders
from django.test import TestCase
from django.urls import reverse

from .models import Institution


class LoginRoleTabTests(TestCase):
    def setUp(self):
        self.institution = Institution.objects.create(name='Tab School', classes='8')

    def test_three_role_tabs_with_their_avatars(self):
        response = self.client.get(reverse('login'))
        self.assertEqual(response.status_code, 200)
        content = response.content.decode()
        self.assertIn('data-role="admin"', content)
        self.assertIn('data-role="employee"', content)
        self.assertIn('data-role="student"', content)
        self.assertIn('students/img/login/admin.jpg', content)
        self.assertIn('students/img/login/employee.jpg', content)
        self.assertIn('students/img/login/student.png', content)
        # The branding panel and its illustration.
        self.assertIn('Continue Managing!', content)
        self.assertIn('students/img/login/hero.webp', content)

    def test_avatar_files_exist(self):
        for name in ('admin.jpg', 'employee.jpg', 'student.png', 'hero.webp'):
            self.assertTrue(
                finders.find(f'students/img/login/{name}'),
                f'students/img/login/{name} is missing from static files',
            )

    def test_student_door_links_to_public_admission_services(self):
        response = self.client.get(reverse('login'))
        self.assertContains(response, 'id="student-panel"')
        self.assertContains(response, reverse('public_admission_apply'))
        self.assertContains(response, reverse('public_admission_status'))

    def test_credentials_form_still_posts_the_same_contract(self):
        response = self.client.get(reverse('login'))
        self.assertContains(response, '<select name="institution_id"')
        self.assertContains(response, '<select name="department"')
        self.assertContains(response, 'name="username"')
        self.assertContains(response, 'name="password"')
        self.assertContains(response, 'name="save_username"')
        self.assertContains(response, reverse('signup'))

    def test_signup_page_shares_the_theme(self):
        response = self.client.get(reverse('signup'))
        self.assertEqual(response.status_code, 200)
        content = response.content.decode()
        self.assertIn('Hello, New Staff!', content)
        self.assertIn('students/img/login/hero.webp', content)
        self.assertIn('side-panel', content)
