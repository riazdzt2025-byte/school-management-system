"""
Django settings for school_system project.
"""
from dotenv import load_dotenv
load_dotenv()

import os
import re
from pathlib import Path
import dj_database_url

BASE_DIR = Path(__file__).resolve().parent.parent

# SECRET_KEY: previously hardcoded in this file and committed to a public repo,
# so it has been rotated. Set a SECRET_KEY environment variable in production
# (e.g. Render > Environment) to override this fallback.
SECRET_KEY = os.environ.get(
    'SECRET_KEY',
    'django-insecure-Px=l@@UFK#iOpiH$2K5z!EkskBj_3%kpy!2)_kS-qRoF90+DuP',
)

# DEBUG: defaults to True to match previous behaviour for local development.
# Set DEBUG=False as an environment variable in production.
DEBUG = os.environ.get('DEBUG', 'True') == 'True'

# LOCAL_SERVER: this installation runs on one computer in the school office and
# is reached over the school's own Wi-Fi/LAN, with no internet and no HTTPS
# certificate. It is read here (before the production block) because it decides
# which production rules apply. See docs/OFFLINE_LOCAL_SERVER_BN.md.
LOCAL_SERVER = os.environ.get('LOCAL_SERVER', 'False') == 'True'

# A real installation — cloud or office — must have its own SECRET_KEY. The
# development fallback below is committed to a public repo, so a deployment
# booting with it would sign sessions with a known key. ALLOW_LOCAL_DEV_KEY=1
# accepts it explicitly for a throwaway training/demo install.
if not DEBUG and SECRET_KEY.startswith('django-insecure-'):
    if not (LOCAL_SERVER and os.environ.get('ALLOW_LOCAL_DEV_KEY') == '1'):
        from django.core.exceptions import ImproperlyConfigured
        raise ImproperlyConfigured(
            "SECRET_KEY is using the default fallback. Set a real SECRET_KEY environment "
            "variable before running with DEBUG=False (production). On the office "
            "computer, `python manage.py offline_setup` writes one into .env; a "
            "training/demo install may set ALLOW_LOCAL_DEV_KEY=1 instead."
        )

# Production hardening — only activates when DEBUG=False. Development / preview
# stays unchanged (DEBUG=True allows ALLOWED_HOSTS=['*'], no SSL redirect).
if not DEBUG:
    # These must be confirmed with a real HTTPS endpoint before raising HSTS
    # to a high value; 3600 is a safe starting point that can be increased.
    SECURE_HSTS_SECONDS = 3600
    SECURE_SSL_REDIRECT = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SESSION_COOKIE_SAMESITE = 'Lax'

# Vercel (serverless) — see docs/VERCEL_DEPLOY_BN.md.
#
# Vercel serves one project from several host names and rotates the deployment
# one on every push, so a hard-coded ALLOWED_HOSTS entry goes stale immediately.
# It publishes them as environment variables instead, all without a scheme:
#
#   VERCEL_URL                      this deployment (rotates every deploy)
#   VERCEL_BRANCH_URL               the branch alias
#   VERCEL_PROJECT_PRODUCTION_URL   the stable production domain
#
# They are read at request time, so previews work without touching settings.
# VERCEL=1 is set by the platform itself, which is what turns the serverless
# adjustments below on (and keeps them off on Render and on a laptop).
ON_VERCEL = os.environ.get('VERCEL', '').strip() == '1'


def vercel_hostnames(env=None):
    """Host names a Vercel deployment is served from, in priority order.

    Returns ``[]`` when nothing Vercel-shaped is configured. Only plain
    host names are accepted: a value that is not a hostname (a URL path, a
    wildcard) is dropped rather than trusted, because ALLOWED_HOSTS is the
    Host-header validation that protects password-reset and absolute URLs.
    """
    env = os.environ if env is None else env
    names = []
    for key in ('VERCEL_PROJECT_PRODUCTION_URL', 'VERCEL_BRANCH_URL', 'VERCEL_URL'):
        raw = (env.get(key) or '').strip().lower()
        for prefix in ('https://', 'http://'):
            if raw.startswith(prefix):
                raw = raw[len(prefix):]
        host = raw.split('/')[0].strip()
        if not host or not re.fullmatch(r'[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?', host):
            continue
        if host not in names:
            names.append(host)
    return names


# ALLOWED_HOSTS: comma-separated list via env var, e.g. "myapp.onrender.com,mydomain.com"
_allowed_hosts = os.environ.get('ALLOWED_HOSTS', '')
ALLOWED_HOSTS = [h.strip() for h in _allowed_hosts.split(',') if h.strip()]
# Render supplies the service's own public hostname. Include this exact host
# even when ALLOWED_HOSTS names an older deployment or custom domain. Do not
# trust arbitrary patterns, URLs or a blanket .onrender.com wildcard here.
_render_hostname = os.environ.get('RENDER_EXTERNAL_HOSTNAME', '').strip().lower()
if re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.onrender\.com', _render_hostname):
    if _render_hostname not in ALLOWED_HOSTS:
        ALLOWED_HOSTS.append(_render_hostname)
# Same rule for Vercel: trust the deployment's own host names, nothing else.
if ON_VERCEL:
    for _vercel_host in vercel_hostnames():
        if _vercel_host not in ALLOWED_HOSTS:
            ALLOWED_HOSTS.append(_vercel_host)
ALLOWED_HOSTS = ALLOWED_HOSTS or ['*']
# CSRF_TRUSTED_ORIGINS: comma-separated origins including scheme,
# e.g. "https://myapp.onrender.com,https://*.e2b.app"
_csrf_origins = os.environ.get('CSRF_TRUSTED_ORIGINS', '')
CSRF_TRUSTED_ORIGINS = [o.strip() for o in _csrf_origins.split(',') if o.strip()]
# Vercel terminates TLS for every deployment and every alias, so the matching
# https origin has to be trusted or every form POST (login included) fails the
# CSRF origin check with a 403.
if ON_VERCEL:
    for _vercel_host in vercel_hostnames():
        _origin = f'https://{_vercel_host}'
        if _origin not in CSRF_TRUSTED_ORIGINS:
            CSRF_TRUSTED_ORIGINS.append(_origin)

# HTTPS behind a reverse proxy (Render, Nginx, Caddy).
#
# The proxy terminates TLS and forwards the request to Django over plain http.
# Django then sees an http origin for a POST that came from an https page, and
# the CSRF check fails with "Origin checking failed" (a 403 on login) while
# redirects are built with the wrong scheme. Opting in with
# TRUST_FORWARDED_PROTO=True makes Django read the proxy's
# X-Forwarded-Proto header instead of the connection.
#
# Both flags stay off by default: trusting these headers on a directly exposed
# port would let a client spoof the scheme/host. On Render set
# TRUST_FORWARDED_PROTO=True (and USE_X_FORWARDED_HOST=True so absolute URLs
# use the public hostname).
#
# Vercel is always the proxy: the function never sees a raw client connection
# and the platform sets X-Forwarded-Proto/Host itself, so both default to on
# there (still overridable with the same env vars).
_proxy_default = 'True' if ON_VERCEL else 'False'
_TRUST_FORWARDED_PROTO = os.environ.get('TRUST_FORWARDED_PROTO', _proxy_default) == 'True'
USE_X_FORWARDED_HOST = os.environ.get('USE_X_FORWARDED_HOST', _proxy_default) == 'True'
if _TRUST_FORWARDED_PROTO:
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
    # Safe only because the scheme is now known to be https at the proxy.
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SESSION_COOKIE_SAMESITE = 'Lax'

LOGIN_URL = 'login'
LOGIN_REDIRECT_URL = 'dashboard'
INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'students',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'school_system.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'school_system' / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'students.context_processors.school_info',
            ],
        },
    },
]

WSGI_APPLICATION = 'school_system.wsgi.application'

# Database
DATABASES = {
    'default': dj_database_url.config(
        default=f'sqlite:///{BASE_DIR / "db.sqlite3"}',
        conn_max_age=600,
        # Serverless Postgres (e.g. Neon) suspends idle computes, which kills
        # pooled connections kept alive by conn_max_age. Health checks make
        # Django drop and reopen a dead connection instead of raising
        # "connection already closed" on the first request after a cold start.
        conn_health_checks=True,
    )
}

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

LANGUAGE_CODE = 'en-us'
# Everything the school types ("today", attendance dates, "publish on") is a
# Dhaka date, so the app clock has to be Dhaka time, not UTC. Stored timestamps
# stay UTC in the database (USE_TZ=True); only the local rendering/`localdate()`
# follows this. Without it, work saved after 6pm Dhaka time was stamped and
# dated as the previous day — see docs/OFFLINE_LOCAL_SERVER_BN.md §5.
TIME_ZONE = os.environ.get('TIME_ZONE', 'Asia/Dhaka')
USE_I18N = True
USE_TZ = True

STATIC_URL = 'static/'
# Static files are copied here by `collectstatic`. Overridable through the
# environment for a deployment that keeps them on another disk; unset means the
# historical `<project>/staticfiles`, which is what every existing deployment
# uses.
STATIC_ROOT = Path(os.environ.get('STATIC_ROOT', str(BASE_DIR / 'staticfiles')))


# ---------------------------------------------------------------------------
# Media (student photos, imported spreadsheets) — must survive a redeploy (D-7)
# ---------------------------------------------------------------------------
# Render's free tier has no persistent disk: the container filesystem, and so
# BASE_DIR/media, is wiped on every deploy and every restart. Uploads written
# there vanish — the student keeps the record but loses the photo. The fix is
# S3-compatible object storage (Cloudflare R2, Backblaze B2, AWS S3, Wasabi,
# a MinIO box...) behind django-storages.
#
# It is opt-in through env, so local development and the preview keep the plain
# filesystem they have always had:
#
#   USE_S3=True   → media is written to the bucket; URLs come from that bucket
#   unset/false   → FileSystemStorage under MEDIA_ROOT (previous behaviour)
#
# Static files are deliberately untouched: they are baked into the build image
# and served by whitenoise, which is correct and costs nothing per request.
def _env_flag(name, env=None, default=False):
    """Read a boolean-ish environment variable ('True'/'1'/'yes'/'on')."""
    raw = (os.environ if env is None else env).get(name)
    if raw is None or raw.strip() == '':
        return default
    return raw.strip().lower() in ('1', 'true', 'yes', 'on')


def media_storage_config(env=None):
    """Resolve where uploaded media is stored, from `env` (default: os.environ).

    Returns ``{'backend': 'filesystem'}`` when S3 is off, else a dict with the
    bucket, credentials, endpoint, key prefix and (optional) public base URL.

    A half-configured bucket must not boot: with the filesystem fallback it
    would keep writing photos to a disk that gets wiped, which is exactly the
    bug this block exists to fix. So missing pieces raise immediately, the same
    way the default SECRET_KEY does above.
    """
    env = os.environ if env is None else env
    if not _env_flag('USE_S3', env):
        return {'backend': 'filesystem'}

    def _get(name, fallback=''):
        return (env.get(name) or fallback).strip()

    bucket = _get('AWS_STORAGE_BUCKET_NAME')
    access_key = _get('AWS_ACCESS_KEY_ID')
    secret_key = _get('AWS_SECRET_ACCESS_KEY')
    missing = [
        name for name, value in (
            ('AWS_STORAGE_BUCKET_NAME', bucket),
            ('AWS_ACCESS_KEY_ID', access_key),
            ('AWS_SECRET_ACCESS_KEY', secret_key),
        ) if not value
    ]
    if missing:
        from django.core.exceptions import ImproperlyConfigured
        raise ImproperlyConfigured(
            "USE_S3 is set but these are missing: " + ", ".join(missing)
            + ". Set all three, or unset USE_S3 to keep local file uploads. "
              "See docs/FREE_TIER_MEDIA_STORAGE.md."
        )

    return {
        'backend': 's3',
        'bucket': bucket,
        'access_key': access_key,
        'secret_key': secret_key,
        # R2 wants 'auto'; AWS S3 wants the real region name. Left unset,
        # boto3's own default applies — which is what AWS users want and why
        # 'auto' is NOT the fallback here.
        'region': _get('AWS_S3_REGION_NAME') or None,
        # Unset for real AWS; https://<account>.r2.cloudflarestorage.com for R2.
        'endpoint_url': _get('AWS_S3_ENDPOINT_URL') or None,
        # Key prefix inside the bucket, so one bucket can hold several apps.
        # An explicitly empty AWS_LOCATION means "no prefix" (files at the
        # bucket root), so it must not fall back to 'media'.
        'location': (
            env.get('AWS_LOCATION', 'media').strip().strip('/')
            if 'AWS_LOCATION' in env else 'media'
        ),
        # Public/CDN mode is not permitted for student photos; the deploy check
        # rejects it so generated photo URLs remain signed and private.
        'public_base_url': _get('AWS_S3_PUBLIC_BASE_URL') or None,
        # Public ACLs are prohibited for student photos; E012 enforces private
        # ACL configuration during deploy checks.
        'default_acl': _get('AWS_DEFAULT_ACL') or None,
        # Student photos are private PII; do not let shared caches retain them.
        'cache_control': _get('AWS_S3_CACHE_CONTROL', 'private, no-store'),
        # Signed media URLs must outlive a school day of open tabs/printing.
        'querystring_expire': int(_get('AWS_S3_QUERYSTRING_EXPIRE', '86400')),
    }


def media_public_url(config, env=None):
    """The URL prefix media files are served from, matching `config`.

    For S3 the app can no longer serve `/media/` itself (Django is not a file
    server and `static()` only maps the local disk), so this has to be an
    absolute URL on the bucket/CDN.
    """
    env = os.environ if env is None else env
    # An explicit MEDIA_URL always wins — that is how a CDN with its own
    # domain, or a proxy path, is plugged in without touching code.
    override = (env.get('MEDIA_URL') or '').strip()
    if config['backend'] == 'filesystem':
        return override or '/media/'
    if override:
        return override
    prefix = config['location']
    if config['public_base_url']:
        base = config['public_base_url'].rstrip('/')
        return f"{base}/{prefix}/" if prefix else f"{base}/"
    if config['endpoint_url']:
        # Path-style addressing, which is what R2/B2/MinIO expect.
        base = config['endpoint_url'].rstrip('/')
        return f"{base}/{config['bucket']}/{prefix}/" if prefix else f"{base}/{config['bucket']}/"
    base = f"https://{config['bucket']}.s3.amazonaws.com"
    return f"{base}/{prefix}/" if prefix else f"{base}/"


MEDIA_CONFIG = media_storage_config()
MEDIA_BACKEND = MEDIA_CONFIG['backend']
MEDIA_IS_REMOTE = MEDIA_BACKEND == 's3'

MEDIA_URL = media_public_url(MEDIA_CONFIG)
# MEDIA_ROOT is configurable via env so production can point it at a persistent
# disk (Render) or an object-storage mount. It is unused when media goes to a
# bucket, but the backup tooling still reads it, and the local default keeps
# development working with no setup at all.
MEDIA_ROOT = Path(os.environ.get('MEDIA_ROOT', str(BASE_DIR / 'media')))
# On Vercel the container filesystem is read-only apart from /tmp, and /tmp is
# per instance and wiped on every cold start. Point the filesystem backend at
# /tmp so a demo deployment can still accept an upload without a 500 — but a
# real installation must use the S3 block above (students.E012 refuses a
# production deploy that serves photos from the local disk).
if ON_VERCEL and MEDIA_BACKEND == 'filesystem':
    MEDIA_ROOT = Path(os.environ.get('MEDIA_ROOT', '/tmp/vercel-media'))

# DELETE_MEDIA_ON_PURGE: when a student is permanently purged (archive purge),
# also delete their photo file from storage. Default True (delete); set to
# False to retain photos for audit/legal reasons even after student deletion.
# Configurable via DELETE_MEDIA_ON_PURGE env var.
DELETE_MEDIA_ON_PURGE = os.environ.get('DELETE_MEDIA_ON_PURGE', 'True') == 'True'

if MEDIA_IS_REMOTE:
    AWS_ACCESS_KEY_ID = MEDIA_CONFIG['access_key']
    AWS_SECRET_ACCESS_KEY = MEDIA_CONFIG['secret_key']
    AWS_STORAGE_BUCKET_NAME = MEDIA_CONFIG['bucket']
    # None means 'let boto3 decide' (the AWS path); R2/B2 want an
    # explicit value, e.g. AWS_S3_REGION_NAME=auto.
    AWS_S3_REGION_NAME = MEDIA_CONFIG['region']
    AWS_S3_ENDPOINT_URL = MEDIA_CONFIG['endpoint_url']
    AWS_S3_SIGNATURE_VERSION = 's3v4'
    # Third-party endpoints (R2, B2, MinIO) need path-style addressing; AWS
    # ignores this because it accepts both styles for virtual-host buckets.
    AWS_S3_ADDRESSING_STYLE = os.environ.get('AWS_S3_ADDRESSING_STYLE', 'path')
    AWS_LOCATION = MEDIA_CONFIG['location']
    AWS_S3_OBJECT_PARAMETERS = {'CacheControl': MEDIA_CONFIG['cache_control']}
    AWS_DEFAULT_ACL = MEDIA_CONFIG['default_acl']
    AWS_S3_FILE_OVERWRITE = False
    if MEDIA_CONFIG['public_base_url']:
        # Public bucket / CDN: hand storages the host so generated URLs match
        # MEDIA_URL, and skip signing (a public object needs no signature).
        from urllib.parse import urlsplit
        _split = urlsplit(MEDIA_CONFIG['public_base_url'])
        AWS_S3_CUSTOM_DOMAIN = _split.netloc or MEDIA_CONFIG['public_base_url'].rstrip('/')
        AWS_QUERYSTRING_AUTH = False
    else:
        # Private bucket: every photo is served through a signed URL.
        AWS_S3_CUSTOM_DOMAIN = None
        AWS_QUERYSTRING_AUTH = True
        AWS_QUERYSTRING_EXPIRE = MEDIA_CONFIG['querystring_expire']

# Manifest static storage hashes and verifies asset URLs — it needs
# `collectstatic` to have run, so it is only enabled when DEBUG is off.
# With it on in development (or under the test runner) every {% static %} tag
# raises "Missing staticfiles manifest entry" because no manifest exists yet.
STORAGES = {
    "default": {
        # django-storages 1.14 renamed S3Boto3Storage -> S3Storage (the old
        # path still resolves via storages.backends.s3boto3, but it is the
        # deprecated alias). Pinned in requirements.txt, so the new name is
        # what this build gets.
        "BACKEND": (
            "storages.backends.s3.S3Storage"
            if MEDIA_IS_REMOTE
            else "django.core.files.storage.FileSystemStorage"
        ),
    },
    "staticfiles": {
        "BACKEND": (
            "django.contrib.staticfiles.storage.StaticFilesStorage"
            if DEBUG
            else "whitenoise.storage.CompressedManifestStaticFilesStorage"
        ),
    },
}

# Django 6.0+ reads the MAILERS setting and ships a deploy system check
# (mail.E001) that fails `manage.py check --deploy` when the default mailer
# uses a development-only backend (console/filebased/locmem/dummy). Nothing in
# this codebase sends email yet, so console stays the default everywhere —
# identical behaviour to before on Django 5.2, where no mail check exists.
# A production deployment that runs the deploy checks on Django 6+ must set
# MAILERS_BACKEND to a real backend (e.g. django.core.mail.backends.smtp.
# EmailBackend) before `check --deploy` will pass.
MAILERS = {
    'default': {
        'BACKEND': os.environ.get(
            'MAILERS_BACKEND',
            'django.core.mail.backends.console.EmailBackend',
        ),
    },
}

# NCTB/SSC reading of an un-entered subject: a candidate who did not sit an
# assigned subject has not passed it, so that subject is graded F and the
# result becomes Fail (GPA 0.00). Set EXAM_ABSENT_SUBJECT_FAILS=False to ignore
# un-entered subjects instead — they then print a dash and stay out of the
# total. See RESULT_PUBLISHING_GUIDE.md.
EXAM_ABSENT_SUBJECT_FAILS = os.environ.get('EXAM_ABSENT_SUBJECT_FAILS', 'True') == 'True'

# A published exam's marks are the record its printed result sheets, tabulations
# and result cards were built from, so editing them afterwards quietly rewrites
# history. With the default (True) a published exam's marks are locked: the
# marks pages refuse writes until the user explicitly unlocks them, and both the
# unlock and any blocked write go to the audit log. Set EXAM_LOCK_PUBLISHED=False
# to let marks be edited freely after publishing. See RESULT_PUBLISHING_GUIDE.md.
EXAM_LOCK_PUBLISHED = os.environ.get('EXAM_LOCK_PUBLISHED', 'True') == 'True'

SCHOOL_INFO = {
    # Kept for the app chrome. A *document* never prints this combined form:
    # school papers show 'school_name', college papers 'college_name'.
    'name': 'Principal Kazi Faruky School And College',
    'school_name': 'Principal Kazi Faruky School',
    'college_name': 'Principal Kazi Faruky College',
    'address': 'West Rakhalia, Raipur, Lakshmipur-3700',
    # The school and the college each have their own number; printed sheets
    # show both, so they are kept apart and combined only for display.
    'school_phone': '01309134783',
    'college_phone': '01309135326',
    'phone': 'School 01309134783 · College 01309135326',
}

# Default branding shown in footers and printed sheets. A super admin can
# override both from the Django admin ("Site branding"); these values are the
# fallback used until that row exists.
DEVELOPER_NAME = 'riOn Dev'
COPYRIGHT_HOLDER = 'PKFSC'

# Optional public URL of the separate read-only demo deployment (see docs/DEMO_BN.md).
# Only http/https or root-relative paths are exposed to templates.
# Default is the owner's live demo service. CAREFUL with the host name:
# it ends in "471x" (digit 1), NOT "47lx" (letter l) — the two look alike
# and the wrong one is a dead link. Set DEMO_URL='' in the environment to
# hide the demo buttons entirely.
_raw_demo_url = os.environ.get(
    'DEMO_URL', 'https://school-management-system-1-471x.onrender.com/'
).strip()
DEMO_URL = (
    _raw_demo_url
    if _raw_demo_url.startswith(('https://', 'http://', '/'))
    else ''
)

# ---------------------------------------------------------------------------
# Cache for the rate-limit and login-lockout counters (SEC-FU-1)
#
#   RATE_LIMIT_CACHE=locmem  (default) counters live in each server process's
#                            memory: fine for one worker, lost on restart.
#   RATE_LIMIT_CACHE=db      counters live in the database table
#                            "django_cache": shared by every worker and kept
#                            across restarts. The table is created by the
#                            normal `migrate`; no extra service is needed.
#
# Set it as an environment variable (for example in the Render dashboard).
# Lockout thresholds are unchanged; only where the counters are stored differs.
# ---------------------------------------------------------------------------
RATE_LIMIT_CACHE = os.environ.get('RATE_LIMIT_CACHE', 'locmem').strip().lower()

_RATE_LIMIT_CACHE_BACKENDS = {
    'locmem': {
        'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
        'LOCATION': 'ratelimit',
    },
    'db': {
        'BACKEND': 'django.core.cache.backends.db.DatabaseCache',
        'LOCATION': 'django_cache',
        # Keep far more entries than the default 300 so an attack from many
        # addresses cannot push live lockout counters out of the table.
        'OPTIONS': {'MAX_ENTRIES': 20000, 'CULL_FREQUENCY': 4},
    },
}

if RATE_LIMIT_CACHE not in _RATE_LIMIT_CACHE_BACKENDS:
    from django.core.exceptions import ImproperlyConfigured
    raise ImproperlyConfigured(
        "RATE_LIMIT_CACHE must be 'locmem' or 'db', got %r." % RATE_LIMIT_CACHE
    )

CACHES = {
    'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache'},
    'ratelimit': _RATE_LIMIT_CACHE_BACKENDS[RATE_LIMIT_CACHE],
}

# ---------------------------------------------------------------------------
# LOCAL_SERVER mode — the internet-free arrangement (docs/OFFLINE_LOCAL_SERVER_BN.md)
# ---------------------------------------------------------------------------
# The school's alternative to "the website is down because the ISP is down" is
# to run THIS app on one computer in the office and let staff reach it over the
# office Wi-Fi/LAN. Nothing reaches the internet then, so three production
# assumptions are relaxed on purpose — and only when LOCAL_SERVER is on:
#
#   * the app is reached by a LAN IP (192.168.x.x) or a name (office-pc.local),
#     which ALLOWED_HOSTS has to accept;
#   * there is no HTTPS certificate on a LAN address, so the HTTPS redirect and
#     the Secure cookies are off (a browser drops a Secure cookie over plain
#     http and login would loop);
#   * student photos are private PII, but this computer's disk IS the durable
#     storage (nothing redeploys and wipes it), so the S3 requirement is dropped.
#
# `manage.py check` warns (students.W016) whenever this mode is on, and
# `check --deploy` FAILS (students.E017) if a public host name is configured —
# so the relaxations cannot be shipped to the internet by accident.
if LOCAL_SERVER:
    SECURE_SSL_REDIRECT = False
    SESSION_COOKIE_SECURE = False
    CSRF_COOKIE_SECURE = False
    SESSION_COOKIE_SAMESITE = 'Lax'

# The service worker / offline fallback page. OFF by default so every existing
# deployment behaves exactly as before: with the flag unset the app exposes an
# empty `/sw.js` and no browser ever registers a worker. Set OFFLINE_SHELL=True
# on the office (local) install — and optionally on the cloud copy — to make a
# refresh with no server answer show the Bengali "no connection" page instead of
# the browser's own error. It caches NOTHING but that one page: no student data,
# no HTML pages, no API responses are ever stored on the device.
OFFLINE_SHELL_ENABLED = _env_flag('OFFLINE_SHELL', default=False)

# Google Drive photo mirror (students.drive_storage). Off by default; when on,
# each uploaded student photo is copied to the school's Drive folder and its
# share link is stored on Student.photo_drive_url. See .env.example.
GOOGLE_DRIVE_ENABLED = _env_flag('GOOGLE_DRIVE_ENABLED', default=False)
GOOGLE_DRIVE_FOLDER_ID = os.environ.get('GOOGLE_DRIVE_FOLDER_ID', '')
GOOGLE_DRIVE_CREDENTIALS_JSON = os.environ.get('GOOGLE_DRIVE_CREDENTIALS_JSON', '')
GOOGLE_DRIVE_CREDENTIALS_FILE = os.environ.get('GOOGLE_DRIVE_CREDENTIALS_FILE', '')
OFFLINE_SHELL_URL = '/offline/'
