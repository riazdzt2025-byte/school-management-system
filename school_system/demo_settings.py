"""Isolated, read-only public demo. Never use these settings for real data."""
import os

# Do not even initialise the real database or remote media configuration.
os.environ.pop('DATABASE_URL', None)
os.environ['USE_S3'] = 'False'
from .settings import *  # noqa: F403,F401,E402

DEMO_MODE = True
DATABASES = {'default': {'ENGINE': 'django.db.backends.sqlite3', 'NAME': BASE_DIR / 'demo.sqlite3'}}  # noqa: F405
MEDIA_ROOT = BASE_DIR / 'demo_media'  # noqa: F405
# Keep demo email in memory using Django 6+'s MAILERS setting. Do not set the
# deprecated EMAIL_BACKEND alongside MAILERS; Django 6.1 rejects that conflict.
MAILERS = {
    'default': {
        'BACKEND': 'django.core.mail.backends.locmem.EmailBackend',
    },
}
# Allow the read-only demo to render inside live preview / embedded iframes.
MIDDLEWARE = [m for m in MIDDLEWARE if m != 'django.middleware.clickjacking.XFrameOptionsMiddleware'] + [  # noqa: F405
    'students.demo.DemoMiddleware',
]

