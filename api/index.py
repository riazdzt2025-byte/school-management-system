"""Vercel entry point — the Django WSGI application as a serverless function.

Vercel's Python runtime looks for a WSGI/ASGI callable named ``app`` in a file
under ``api/``; everything else (routing, static files, rewrites) is in
``vercel.json`` at the project root. See docs/VERCEL_DEPLOY_BN.md.

Keep this file tiny. Anything slow here is paid on every cold start, and
anything that fails here takes the whole deployment down with an opaque 500 —
so the settings module (:mod:`school_system.vercel_settings`) is where the
production/demo decision lives, and it fails with an explicit message.
"""
import os
import sys
from pathlib import Path

# The project root has to be importable: Vercel runs this file from the
# deployment directory, but the WSGI path is not on sys.path automatically.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

# school_system.vercel_settings picks production (DATABASE_URL) or the
# read-only demo (VERCEL_DEMO=1) and raises with an actionable message when
# neither is configured.
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'school_system.vercel_settings')

import django  # noqa: E402  (settings must be selected before Django imports)

django.setup()

from school_system import vercel_settings  # noqa: E402
from django.core.wsgi import get_wsgi_application  # noqa: E402

# Demo mode has no database of its own: this instance's /tmp copy is migrated
# and seeded with fictional rows before the first request is served.
vercel_settings.ensure_demo_database()

app = get_wsgi_application()
