#!/usr/bin/env bash
# Run as a separate service, never as the production start command.
set -euo pipefail
export DJANGO_SETTINGS_MODULE=school_system.demo_settings
python manage.py migrate --noinput
python manage.py seed_demo
python manage.py collectstatic --noinput
exec gunicorn school_system.wsgi:application --bind "0.0.0.0:${PORT:-8000}" --workers "${WEB_CONCURRENCY:-2}" --timeout 60
