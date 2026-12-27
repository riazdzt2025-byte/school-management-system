#!/usr/bin/env bash
#
# Vercel Build Command — see docs/VERCEL_DEPLOY_BN.md.
#
# Vercel builds a serverless image: it runs this once, packages the result, and
# then executes api/index.py per request. There is no boot script (unlike
# Render's scripts/render_start.sh), so the two things that script does have to
# happen here instead:
#
#   1. collectstatic — DEBUG=False uses the manifest static storage, which
#      needs staticfiles/staticfiles.json to exist inside the function image.
#   2. migrate — only when VERCEL_RUN_MIGRATIONS=1 and DATABASE_URL is set.
#      Applying schema changes from a build is convenient for the first deploy
#      of a fresh database, but a build must never be the only thing that has
#      run migrations, and a build can race a running production deployment.
#      The default (0) leaves migrations to an explicit `python manage.py
#      migrate` run against the production database.
set -euo pipefail

cd "$(dirname "$0")/.."

PYTHON_BIN="${PYTHON:-}"
if [ -z "$PYTHON_BIN" ]; then
    if command -v python >/dev/null 2>&1; then
        PYTHON_BIN=python
    else
        PYTHON_BIN=python3
    fi
fi

echo "==> Collecting static files"
"$PYTHON_BIN" manage.py collectstatic --noinput

if [ "${VERCEL_RUN_MIGRATIONS:-0}" = "1" ]; then
    if [ -z "${DATABASE_URL:-}" ]; then
        echo "VERCEL_RUN_MIGRATIONS=1 but DATABASE_URL is not set." >&2
        exit 1
    fi
    echo "==> Applying database migrations"
    "$PYTHON_BIN" manage.py migrate --noinput
    echo "==> Ensuring baseline data (institutions fixture + superuser)"
    "$PYTHON_BIN" manage.py ensure_baseline_data
else
    echo "==> Skipping migrations (set VERCEL_RUN_MIGRATIONS=1 to run them here)"
fi

echo "==> Build finished"
