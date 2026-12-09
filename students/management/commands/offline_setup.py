"""Prepare one computer to run the school system without internet.

The office install is a normal copy of this project, but it needs a handful of
decisions made once, correctly, before anybody relies on it:

* its **own** SECRET_KEY (the cloud deployment's is a different installation and
  must not be reused — a leaked key is a leaked key everywhere);
* `LOCAL_SERVER=True` so LAN addresses are accepted and login works over plain
  http inside the school network;
* `DEBUG=False` — it is a real installation, not a laptop experiment;
* a migrated database, an admin account, and the static files that DEBUG=False
  serves from a manifest.

Doing that by hand, in the right order, on Windows, with the file paths this
project uses, is where an owner setup goes wrong. This command does it, prints
what it did, and will not silently replace a `.env` that already has a key.

Run it again after any code update on the office computer: `.env` is kept
unchanged and only migrate + collectstatic are redone.

Usage on the office computer (from the project folder)::

    python manage.py offline_setup                  # first run: configure + create admin
    python manage.py offline_setup --write-env      # only (re)write the .env block

The admin account is created here (username + password typed in, or taken from
``--username``/``--password`` for a scripted install) rather than through
``ensure_baseline_data``, because that command reads ``DJANGO_SUPERUSER_*`` from
the environment — which a freshly written ``.env`` only reaches on the NEXT
start, so the first install would otherwise end with no way to log in.

It never touches a remote database: if DATABASE_URL points anywhere other than
sqlite/the local machine it stops and asks, because this command writes a
database and an account.
"""
import getpass
import os
import secrets
from pathlib import Path

from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import connection

ENV_MARKER = '# --- offline / office (LAN) install — written by `manage.py offline_setup` ---'

TEMPLATE = """{marker}
# This computer serves the app to the school's own Wi-Fi/LAN. See
# docs/OFFLINE_LOCAL_SERVER_BN.md. Keep this file out of Git and off chat apps.
SECRET_KEY={secret}
DEBUG=False
# Office mode: accept LAN addresses, no HTTPS redirect, cookies not Secure,
# student photos on this computer's disk (that disk is the durable copy here).
LOCAL_SERVER=True
# LAN addresses are dynamic unless the router reserves one for this PC; '*' is
# the honest answer on a network the school controls. To pin it instead:
#   ALLOWED_HOSTS=192.168.0.10,pc.local,localhost
ALLOWED_HOSTS={allowed_hosts}
CSRF_TRUSTED_ORIGINS={csrf_origins}
# The Bengali "no connection to the school server" page in a browser tab that
# is already open (it caches nothing but that page).
OFFLINE_SHELL=True
TIME_ZONE=Asia/Dhaka
# CSS/icons live here, so a project folder that is replaced on update does not
# take them with it. `offline_setup` always re-collects into this folder.
STATIC_ROOT={static_root}
"""


def _local_database():
    """True only when the configured database is a file on this machine."""
    engine = connection.settings_dict.get('ENGINE', '')
    if 'sqlite' in engine:
        return True
    host = (connection.settings_dict.get('HOST') or '').strip().lower()
    return host in ('', 'localhost', '127.0.0.1')


class Command(BaseCommand):
    help = (
        'One-time setup of this computer as the internet-free office server: '
        'write .env (SECRET_KEY, LOCAL_SERVER, DEBUG=False), migrate, create the '
        'admin, load practice data. See docs/OFFLINE_LOCAL_SERVER_BN.md.'
    )

    def add_arguments(self, parser):
        parser.add_argument('--write-env', action='store_true',
                            help='Only write/refresh the offline block in .env, nothing else.')
        parser.add_argument('--force', action='store_true',
                            help='Replace an existing offline block (generates a new SECRET_KEY; '
                                 'existing sessions are logged out).')
        parser.add_argument('--username', default='admin',
                            help='Admin username to create when none exists (default: admin).')
        parser.add_argument('--password', default=None,
                            help='Admin password (omit to be asked, hidden, at the prompt).')
        parser.add_argument('--skip-admin', action='store_true',
                            help='Do not create/check the admin account.')
        parser.add_argument('--lan-host', action='append', default=[],
                            help='Extra host name to accept, e.g. --lan-host 192.168.0.10 '
                                 '(may be repeated). Default: ALLOWED_HOSTS=* on the LAN.')

    # -- helpers ----------------------------------------------------------
    def _env_path(self):
        from django.conf import settings
        return Path(settings.BASE_DIR) / '.env'

    @staticmethod
    def _static_root():
        """Where collectstatic output lives; keeps an already-configured path."""
        from django.conf import settings
        return str(Path(settings.STATIC_ROOT))

    def _write_env(self, force, lan_hosts=()):
        env_path = self._env_path()
        existing = env_path.read_text(encoding='utf-8') if env_path.exists() else ''

        marker_at = existing.find(ENV_MARKER)
        if marker_at != -1 and not force:
            self.stdout.write(f'  .env already has the offline block — left untouched ({env_path}).')
            return
        if marker_at != -1:
            existing = existing[:marker_at]

        # A real key already configured (for example a PC that also holds the
        # cloud values) is kept: silently replacing it logs every session out.
        has_real_key = any(
            line.startswith('SECRET_KEY=') and 'django-insecure-' not in line
            for line in existing.splitlines()
        )
        generate_key = force or not has_real_key
        if has_real_key and not force:
            self.stdout.write(self.style.WARNING(
                '  .env already sets a SECRET_KEY — keeping it (use --force to generate a new one).'
            ))

        # Settings read the LAST assignment in the file, so the lines this block
        # owns are removed first to make the values below the effective ones.
        owned = ('DEBUG=', 'LOCAL_SERVER=', 'ALLOWED_HOSTS=', 'CSRF_TRUSTED_ORIGINS=',
                 'OFFLINE_SHELL=', 'TIME_ZONE=')
        if generate_key:
            owned += ('SECRET_KEY=',)
        kept = '\n'.join(
            line for line in existing.splitlines()
            if not line.startswith(owned)
        ).rstrip()

        hosts = list(lan_hosts)
        allowed_hosts = ','.join(hosts) if hosts else '*'
        csrf_origins = ','.join(f'http://{h}' for h in hosts) if hosts else ''

        block = TEMPLATE.format(
            marker=ENV_MARKER,
            secret=secrets.token_urlsafe(64),
            allowed_hosts=allowed_hosts,
            csrf_origins=csrf_origins,
            static_root=self._static_root(),
        )
        if not generate_key:
            block = '\n'.join(
                line for line in block.splitlines() if not line.startswith('SECRET_KEY=')
            )

        env_path.write_text((kept + '\n\n' + block).lstrip(), encoding='utf-8')
        try:
            os.chmod(env_path, 0o600)
        except OSError:
            pass  # Windows: no POSIX modes; the folder is the protection there.
        self.stdout.write(self.style.SUCCESS(f'  Wrote the offline block to {env_path}'))

    # -- command ----------------------------------------------------------
    def handle(self, *args, **options):
        self.stdout.write('')
        self.stdout.write(self.style.SUCCESS('  Preparing this computer as the school office server'))
        self.stdout.write('  ' + '-' * 60)

        if not _local_database():
            raise CommandError(
                'The configured database is NOT on this computer '
                f'({connection.settings_dict.get("HOST")}). `offline_setup` creates an '
                'admin account and a database, so it refuses to run against a '
                'shared/remote database. Remove DATABASE_URL from .env first, or run '
                'this command on the office computer with its own local database.'
            )

        env_path = self._write_env(options['force'], options['lan_host'])
        self.stdout.write('')
        if options['write_env']:
            self.stdout.write('  Done (--write-env). Restart the server to pick the values up.')
            return

        self.stdout.write('  Applying database migrations…')
        call_command('migrate', interactive=False, verbosity=1)
        self.stdout.write('  Ensuring baseline data (institutions fixture)…')
        call_command('ensure_baseline_data', verbosity=1)

        if not options['skip_admin']:
            self._ensure_admin(options['username'], options['password'])

        # DEBUG=False means whitenoise serves the collected, hashed assets from a
        # manifest: without this step the screens load with no CSS. `--clear`
        # removes stale hashed files from an earlier release, which the manifest
        # storage does not prune by itself.
        self.stdout.write('  Collecting static files (CSS/icons for DEBUG=False)…')
        call_command('collectstatic', interactive=False, clear=True, verbosity=0)

        self.stdout.write('')
        self.stdout.write('  ' + '-' * 60)
        self.stdout.write(self.style.SUCCESS('  This computer is ready.'))
        self.stdout.write('  Next: double-click scripts\start_local.bat (Windows) or run')
        self.stdout.write('        ./scripts/start_local.sh  — then open the address it prints')
        self.stdout.write('        from a phone connected to the school Wi-Fi.')
        self.stdout.write('')
        self.stdout.write('  First-day checklist: docs/OFFLINE_LOCAL_SERVER_BN.md §4')
        self.stdout.write('  End-of-day backup  : python manage.py backup_data')
        self.stdout.write('')

    def _ensure_admin(self, username, password):
        """Create the first superuser, so the install is usable straight away."""
        from django.contrib.auth import get_user_model

        User = get_user_model()
        if User.objects.filter(is_superuser=True, is_active=True).exists():
            self.stdout.write('  Admin account: already exists — nothing to do.')
            return
        password = password or os.environ.get('DJANGO_SUPERUSER_PASSWORD') or ''
        if not password:
            self.stdout.write(f'  Creating the admin account "{username}". Choose a password:')
            first = getpass.getpass('    Password: ')
            if not first or first != getpass.getpass('    Again   : '):
                raise CommandError('The two passwords did not match (or were empty). Run again.')
            password = first
        User.objects.create_superuser(
            username=username,
            email=f'{username}@example.com',
            password=password,
        )
        self.stdout.write(self.style.SUCCESS(f'  Admin account "{username}" created.'))
