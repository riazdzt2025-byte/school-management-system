"""Settings for the Vercel deployment — docs/VERCEL_DEPLOY_BN.md.

Vercel runs the app as a *serverless function*: the code directory is
read-only apart from ``/tmp``, nothing in ``/tmp`` survives a cold start, and
no process stays alive between requests. That is a different shape from the
Render/office deployments, so this module exists to pick one of two shapes
from the environment and to bootstrap the throwaway one:

* **Production** — ``DATABASE_URL`` is set (Neon, or any Postgres). The normal
  :mod:`school_system.settings` are used unchanged, so every production rule
  (real SECRET_KEY, explicit ALLOWED_HOSTS, private S3 photos) still applies.
* **Demo** — ``VERCEL_DEMO=1`` and no ``DATABASE_URL``. The isolated read-only
  demo settings (:mod:`school_system.demo_settings`) are used with a throwaway
  SQLite file under ``/tmp``, migrated and seeded with fictional rows on the
  first request of each instance. Student photos have no durable home there,
  which is fine: the demo middleware refuses every write, so nothing is ever
  uploaded, and nothing real is ever at risk.

Having neither variable set is a misconfiguration, not a fallback. A public
host with no database would answer every page with a 500, so it fails at boot
instead, with a message that names the fix.

Nothing here is imported by ``manage.py``: the default settings stay
``school_system.settings``, and Render / local runs are untouched.
"""
import os
import threading
from pathlib import Path

DATABASE_URL = (os.environ.get('DATABASE_URL') or '').strip()
VERCEL_DEMO = os.environ.get('VERCEL_DEMO', '').strip() == '1'

if not DATABASE_URL and not VERCEL_DEMO:
    from django.core.exceptions import ImproperlyConfigured

    raise ImproperlyConfigured(
        'The Vercel deployment has neither DATABASE_URL nor VERCEL_DEMO=1. '
        'For a real installation set DATABASE_URL to a Postgres connection '
        'string (Neon / Vercel Postgres); for the read-only demo with '
        'fictional data set VERCEL_DEMO=1. '
        'See docs/VERCEL_DEPLOY_BN.md.'
    )

#: True when this process serves the throwaway demo instead of a real school.
#: A configured DATABASE_URL always wins over VERCEL_DEMO, so flipping the demo
#: switch on by mistake can never shadow a real database that is also present.
DEMO_MODE = VERCEL_DEMO and not DATABASE_URL

#: Path of the demo SQLite file (None in production mode). Overridable so a
#: local smoke test can use a scratch directory instead of /tmp.
DEMO_DATABASE_PATH = None

if DEMO_MODE:
    from .demo_settings import *  # noqa: F401,F403

    DEMO_DATABASE_PATH = Path(
        os.environ.get('VERCEL_DEMO_DB', '/tmp/vercel-demo/demo.sqlite3')
    )
    # SQLite cannot create its own directory, and Django's system checks open
    # the configured database. Without this, a bare `manage.py check` in demo
    # mode fails with "unable to open database file" instead of bootstrapping.
    DEMO_DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': str(DEMO_DATABASE_PATH),
            # Two cold starts never share a container, but one instance can
            # serve requests while the bootstrap still commits.
            'OPTIONS': {'timeout': 20},
        }
    }
    MEDIA_ROOT = Path(os.environ.get('MEDIA_ROOT', '/tmp/vercel-media'))
    DEMO_MODE = True
else:
    from .settings import *  # noqa: F401,F403

    DEMO_MODE = False


_bootstrap_lock = threading.Lock()
_bootstrap_done = False


def ensure_demo_database():
    """Migrate and seed the throwaway demo database. Demo mode only.

    Called once per function instance from ``api/index.py``, before the WSGI
    application is handed to Vercel. It is idempotent and cheap after the
    first call: the flag short-circuits, and ``seed_demo`` only creates rows
    that are missing. In production mode it is a no-op, so it can never touch
    a real database by accident.
    """
    global _bootstrap_done
    if not DEMO_MODE or _bootstrap_done:
        return _bootstrap_done

    with _bootstrap_lock:
        if _bootstrap_done:
            return True
        from django.contrib.auth import get_user_model
        from django.core.management import call_command

        DEMO_DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
        call_command('migrate', interactive=False, verbosity=0)
        if not get_user_model().objects.filter(username='demo').exists():
            call_command('seed_demo', verbosity=0)
        _bootstrap_done = True
    return True
