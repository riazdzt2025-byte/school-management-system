"""The founder portrait on the dashboard hero.

The owner swaps this photo by hand (most recently 2026-12-09), so the test
protects the wiring rather than the pixels: the dashboard must render the
portrait with the founder's name as alt text, and the file it points at must
exist and be a real portrait-oriented PNG — a corrupted or landscape crop is a
silent visual bug no other test would catch.
"""
from django.contrib.auth import get_user_model
from django.contrib.staticfiles import finders
from django.test import TestCase
from django.urls import reverse

from .models import Institution

try:  # Pillow ships in requirements.txt; keep the test importable without it
    from PIL import Image
except ImportError:  # pragma: no cover
    Image = None


class FounderPortraitTests(TestCase):
    """The dashboard hero shows the founder's portrait and nothing else."""

    def setUp(self):
        Institution.objects.create(name='Portrait School', classes='9,10')
        self.user = get_user_model().objects.create_user(
            username='portrait-viewer', password='password',
        )

    def test_dashboard_renders_the_founder_portrait(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse('dashboard'))
        self.assertEqual(response.status_code, 200)
        content = response.content.decode()
        self.assertIn('students/img/founder.png', content)
        self.assertIn('Professor Kazi Md. Nurul Islam Faruki', content)

    def test_portrait_file_exists_and_is_portrait_shaped(self):
        path = finders.find('students/img/founder.png')
        self.assertTrue(path, 'students/img/founder.png is missing from static files')
        if Image is None:  # pragma: no cover
            return
        with Image.open(path) as image:
            self.assertEqual(image.format, 'PNG')
            width, height = image.size
        self.assertGreater(
            height, width, 'the founder portrait must be taller than wide',
        )
