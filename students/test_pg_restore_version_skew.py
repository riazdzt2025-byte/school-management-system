"""pg_restore version-skew tolerance (pg_dump >= 17 archive vs pre-17 server).

`SET transaction_timeout = 0;` was added in PostgreSQL 17; a newer pg_dump
writes it into the archive unconditionally, and an older server answers
"unrecognized configuration parameter". pg_restore then exits non-zero with
"errors ignored on restore: 1" while every other statement restored.

The backup tooling must forgive exactly that one benign error — and nothing
else — so a genuinely broken restore still fails loudly. This is what kept
the CI postgres backup smoke test red on main for weeks (runner client ahead
of the postgres:16 service image).
"""
from io import StringIO
from pathlib import Path
from unittest import mock

from django.core.management.base import CommandError, OutputWrapper
from django.test import SimpleTestCase

from students import backup_utils as bak
from students.management.commands.restore_backup import Command

BENIGN_STDERR = (
    'pg_restore: error: could not execute query: ERROR:  unrecognized '
    'configuration parameter "transaction_timeout"\n'
    'Command was: SET transaction_timeout = 0;\n'
    'pg_restore: warning: errors ignored on restore: 1\n'
)

REAL_ERROR_STDERR = (
    BENIGN_STDERR
    + 'pg_restore: error: could not execute query: ERROR:  relation '
    '"public.students_student" does not exist\n'
)


class PgRestoreVersionSkewHelperTests(SimpleTestCase):
    def test_benign_transaction_timeout_only_is_recognised(self):
        self.assertTrue(bak.pg_restore_stderr_is_version_skew(BENIGN_STDERR))

    def test_any_additional_error_keeps_the_strict_behaviour(self):
        self.assertFalse(bak.pg_restore_stderr_is_version_skew(REAL_ERROR_STDERR))

    def test_unrelated_single_error_is_not_forgiven(self):
        self.assertFalse(bak.pg_restore_stderr_is_version_skew(
            'pg_restore: error: input file does not appear to be a valid '
            'archive\n',
        ))

    def test_empty_or_warning_only_stderr_is_not_skew(self):
        self.assertFalse(bak.pg_restore_stderr_is_version_skew(''))
        self.assertFalse(bak.pg_restore_stderr_is_version_skew(
            'pg_restore: warning: errors ignored on restore: 1\n',
        ))


class RestoreCommandSkewTests(SimpleTestCase):
    def _command(self):
        command = Command()
        command.stdout = OutputWrapper(StringIO())
        return command

    @mock.patch('shutil.which', return_value='/usr/bin/pg_restore')
    @mock.patch('subprocess.run')
    def test_restore_completes_on_benign_skew(self, run, _which):
        run.return_value = mock.Mock(returncode=1, stderr=BENIGN_STDERR)
        out = StringIO()
        command = self._command()
        command.stdout = OutputWrapper(out)
        command._restore_postgres(Path('/tmp/drill.dump'))
        self.assertIn('transaction_timeout', out.getvalue())
        self.assertIn('Postgres restore complete.', out.getvalue())

    @mock.patch('shutil.which', return_value='/usr/bin/pg_restore')
    @mock.patch('subprocess.run')
    def test_restore_still_raises_on_a_real_error(self, run, _which):
        run.return_value = mock.Mock(returncode=1, stderr=REAL_ERROR_STDERR)
        with self.assertRaises(CommandError):
            self._command()._restore_postgres(Path('/tmp/drill.dump'))

    @mock.patch('shutil.which', return_value=None)
    def test_missing_pg_restore_still_reports_clearly(self, _which):
        with self.assertRaises(CommandError) as ctx:
            self._command()._restore_postgres(Path('/tmp/drill.dump'))
        self.assertIn('pg_restore is not installed', str(ctx.exception))
