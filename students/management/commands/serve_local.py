"""Run the school system on the office computer for the school's own network.

`runserver` is a development server: single-threaded-ish, no timeouts, no
process supervision, and it loudly tells every visitor not to use it in
production. That is fine on a laptop and not fine on the machine the office
depends on — but the production answer (`gunicorn` behind Nginx) is a lot of
setup for a school that just wants the app running on the desk PC.

`manage.py serve_local` is the middle path: waitress (a small, pure-Python,
production-capable WSGI server that installs an extra on Windows where gunicorn
does not run) serving the LAN on 0.0.0.0, with a startup banner that prints the
address every other device should use, plus a reminder where the backups and
the database are.

It is deliberately NOT part of requirements.txt: a cloud deployment has no use
for it, and it must never be the thing that decides whether `pip install`
succeeds. Install it on the office computer only:

    pip install waitress
    python manage.py offline_setup      # once: writes .env, DB, admin, demo data
    python manage.py serve_local        # every day

See docs/OFFLINE_LOCAL_SERVER_BN.md.
"""
import socket

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError


def lan_addresses():
    """Every IPv4 address this machine can be reached at, best first.

    Uses the UDP-connect trick (no packet is sent) because `gethostbyname` on
    Windows/Linux often returns 127.0.0.1 even when a real LAN address exists.
    """
    found = []
    for target in ('10.255.255.255', '192.168.255.255', '8.8.8.8'):
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.settimeout(0.2)
            sock.connect((target, 1))
            address = sock.getsockname()[0]
        except OSError:
            continue
        finally:
            sock.close()
        if address and not address.startswith('127.') and address not in found:
            found.append(address)
    return found


class Command(BaseCommand):
    help = (
        'Serve the app to the school LAN (0.0.0.0) with waitress — the office '
        'computer setup for internet-free working. Needs `pip install waitress`.'
    )

    def add_arguments(self, parser):
        parser.add_argument('--port', type=int, default=8000, help='Port to listen on (default 8000).')
        parser.add_argument('--host', default='0.0.0.0', help='Interface to bind (default 0.0.0.0 = all).')
        parser.add_argument(
            '--threads', type=int, default=8,
            help='Worker threads (default 8; the office has a handful of users).',
        )

    def handle(self, *args, **options):
        try:
            from waitress import serve
        except ImportError:
            raise CommandError(
                "waitress is not installed. On the office computer run:\n"
                "    pip install waitress\n"
                "then run this command again. (It is intentionally not in "
                "requirements.txt — see docs/OFFLINE_LOCAL_SERVER_BN.md.)"
            )

        host = options['host']
        port = options['port']
        addresses = lan_addresses()
        base = settings.BASE_DIR

        self.stdout.write('')
        self.stdout.write(self.style.SUCCESS('  School Management System — office (LAN) server'))
        self.stdout.write('  ' + '-' * 60)
        self.stdout.write(f'  Listening on        : http://{host}:{port}/')
        if addresses:
            for address in addresses:
                self.stdout.write(
                    self.style.SUCCESS(f'  Other devices use   : http://{address}:{port}/')
                )
        else:
            self.stdout.write(
                '  Other devices use   : http://<this computer\'s IP>:' + f'{port}/ '
                '(not connected to a network yet)'
            )
        self.stdout.write(f'  Database            : {settings.DATABASES["default"].get("NAME")}')
        self.stdout.write(f'  Uploaded photos     : {settings.MEDIA_ROOT}')
        from students import backup_utils as bak
        self.stdout.write(f'  Backups             : {bak.backup_root()}')
        if not getattr(settings, 'LOCAL_SERVER', False):
            self.stdout.write(self.style.WARNING(
                '  LOCAL_SERVER is not set — set LOCAL_SERVER=True in .env so the '
                'LAN addresses work and login does not require HTTPS.'
            ))
        manifest = settings.STATIC_ROOT / 'staticfiles.json'
        if not getattr(settings, 'DEBUG', True) and not manifest.exists():
            self.stdout.write(self.style.ERROR(
                '  Static files are not collected, so the pages will load without CSS. '
                'Run: python manage.py collectstatic'
            ))
        if getattr(settings, 'DEBUG', True):
            self.stdout.write(self.style.WARNING(
                '  DEBUG=True — fine for a first test, set DEBUG=False in .env '
                'for the real office install (offline_setup does this).'
            ))
        self.stdout.write('  ' + '-' * 60)
        self.stdout.write('  Keep this window open. Close it (or press Ctrl+C) to stop the server.')
        self.stdout.write('  Backups: run `python manage.py backup_data` at the end of each day.')
        self.stdout.write('')

        # `settings.WSGI_APPLICATION` is the dotted path, not the callable;
        # waitress needs the WSGI application object itself.
        from django.core.wsgi import get_wsgi_application

        serve(
            get_wsgi_application(),
            host=host,
            port=port,
            threads=options['threads'],
            ident='school-management-system',
            # A LAN user on a phone can be slow; a page request should not be
            # killed at gunicorn's 60s default while a report builds.
            channel_timeout=180,
        )
