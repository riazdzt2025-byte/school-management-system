"""Isolated, read-only public demo. Never use these settings for real data."""
import os

# Do not even initialise the real database or remote media configuration.
os.environ.pop('DATABASE_URL', None)
os.environ['USE_S3'] = 'False'
from .settings import *  # noqa: F403,F401,E402

DEMO_MODE = True
DATABASES = {'default': {'ENGINE': 'django.db.backends.sqlite3', 'NAME': BASE_DIR / 'demo.sqlite3'}}  # noqa: F405
MEDIA_ROOT = BASE_DIR / 'demo_media'  # noqa: F405
EMAIL_BACKEND = 'django.core.mail.backends.locmem.EmailBackend'
MIDDLEWARE = MIDDLEWARE + ['students.demo.DemoMiddleware']  # noqa: F405
