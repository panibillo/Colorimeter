#!/usr/bin/env python3
"""
Unit tests for desktop/merge_pi_db.py: the safety layer (step 1).

What these tests hold the script to: the live database is written only by a
single os.replace of a checked staging copy, after a yes, with a backup that
never overwrites an older one.  Any "no", error, or change to the live file
while the run was working leaves the live file byte-for-byte as it was, with
no staging copy left behind.

The databases are tiny `samples` tables made in a temporary folder.  The
check for a running Colorimeter program is replaced by a stub, so a program
running on this machine can't change the result.

Run from the project root:
    python test/run_tests.py test_merge_pi_db
"""

import contextlib
import importlib.util
import io
import sqlite3
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

_ROOT = Path(__file__).resolve().parent.parent
_SPEC = importlib.util.spec_from_file_location(
    "merge_pi_db", _ROOT / "desktop" / "merge_pi_db.py")
merge = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(merge)

#: Schema of the stand-in `samples` table: the natural key plus one field.
_SCHEMA = ("CREATE TABLE samples (rowid INTEGER PRIMARY KEY, "
           "samp_no TEXT UNIQUE NOT NULL COLLATE NOCASE, manual_read TEXT)")


def make_db(path: Path, samples: dict[str, str]) -> Path:
    """Write a db holding `samples` ({samp_no: manual_read}) at `path`."""
    con = sqlite3.connect(path)
    con.execute(_SCHEMA)
    con.executemany("INSERT INTO samples (samp_no, manual_read) VALUES (?, ?)",
                    samples.items())
    con.commit()
    con.close()
    return path


def read_samples(path: Path) -> dict[str, str]:
    """{samp_no: manual_read} from the db at `path`."""
    con = sqlite3.connect(path)
    try:
        return dict(con.execute("SELECT samp_no, manual_read FROM samples"))
    finally:
        con.close()


class MergeSafetyTest(unittest.TestCase):
    """End-to-end runs of main() against a pulled copy (--from-file)."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.live = make_db(self.dir / "colorimeter.sqlite", {"C1": "12.8"})
        self.pi = make_db(self.dir / "pi_copy", {"C1": "12.8", "C2": "40"})
        self.live_bytes = self.live.read_bytes()
        patcher = mock.patch.object(merge, "running_app_processes",
                                    return_value=[])
        self.app_check = patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        self._tmp.cleanup()

    def run_main(self, *extra, ask=lambda prompt: "y"):
        """main() on the test dbs, output captured; returns the exit status."""
        argv = ["--from-file", str(self.pi), "--local-db", str(self.live),
                *extra]
        with contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()) as err:
            status = merge.main(argv, ask=ask)
        self.stderr = err.getvalue()
        return status

    def backups(self):
        return sorted(self.dir.glob("colorimeter.sqlite.bak-*"))

    def assert_live_untouched(self):
        self.assertEqual(self.live.read_bytes(), self.live_bytes)
        self.assertEqual(self.backups(), [])
        self.assert_no_staging()

    def assert_no_staging(self):
        self.assertEqual(list(self.dir.glob("*.merging*")), [])

    # ── writing ───────────────────────────────────────────────────────────

    def test_yes_writes_and_backs_up(self):
        self.assertEqual(self.run_main("C2"), 0)
        self.assertEqual(read_samples(self.live), {"C1": "12.8", "C2": "40"})
        [bak] = self.backups()
        self.assertEqual(bak.read_bytes(), self.live_bytes)
        self.assert_no_staging()

    def test_yes_flag_does_not_ask(self):
        def ask(prompt):
            raise AssertionError("asked despite --yes")
        self.assertEqual(self.run_main("C2", "--yes", ask=ask), 0)
        self.assertIn("C2", read_samples(self.live))

    def test_no_backup_flag(self):
        self.assertEqual(self.run_main("C2", "--no-backup"), 0)
        self.assertEqual(self.backups(), [])

    def test_two_runs_keep_two_backups(self):
        self.assertEqual(self.run_main("C2"), 0)
        first = self.live.read_bytes()
        make_db(self.pi.with_name("pi2"), {"C3": "600"})
        self.pi = self.pi.with_name("pi2")
        self.assertEqual(self.run_main("C3"), 0)
        baks = self.backups()
        self.assertEqual(len(baks), 2)
        self.assertEqual({b.read_bytes() for b in baks},
                         {self.live_bytes, first})

    def test_stale_staging_is_replaced(self):
        merge.staging_path(self.live).write_bytes(b"left by a crash")
        self.assertEqual(self.run_main("C2"), 0)
        self.assertIn("C2", read_samples(self.live))
        self.assert_no_staging()

    # ── stopping without writing ──────────────────────────────────────────

    def test_no_answer_writes_nothing(self):
        self.assertEqual(self.run_main("C2", ask=lambda p: "n"), 1)
        self.assert_live_untouched()

    def test_end_of_input_counts_as_no(self):
        def ask(prompt):
            raise EOFError
        self.assertEqual(self.run_main("C2", ask=ask), 1)
        self.assert_live_untouched()

    def test_dry_run_writes_nothing(self):
        self.assertEqual(self.run_main("C2", "--dry-run"), 0)
        self.assert_live_untouched()

    def test_nothing_to_copy_writes_nothing(self):
        self.assertEqual(self.run_main("C99"), 0)
        self.assert_live_untouched()

    def test_live_changed_meanwhile_is_not_overwritten(self):
        def ask(prompt):
            con = sqlite3.connect(self.live)
            con.execute("INSERT INTO samples (samp_no) VALUES ('C9')")
            con.commit()
            con.close()
            return "y"
        self.assertEqual(self.run_main("C2", ask=ask), 1)
        self.assertEqual(read_samples(self.live), {"C1": "12.8", "C9": None})
        self.assertEqual(self.backups(), [])
        self.assert_no_staging()

    def test_journal_file_refuses(self):
        self.live.with_name(self.live.name + "-journal").write_bytes(b"")
        self.assertEqual(self.run_main("C2"), 1)
        self.assertIn("in progress", self.stderr)
        self.assertEqual(self.live.read_bytes(), self.live_bytes)
        self.assert_no_staging()

    def test_running_program_refuses(self):
        self.app_check.return_value = ["4242 python3 src/main.py"]
        self.assertEqual(self.run_main("C2"), 1)
        self.assertIn("4242", self.stderr)
        self.assert_live_untouched()

    def test_damaged_pi_copy_refuses(self):
        self.pi.write_bytes(b"not a database" * 100)
        self.assertEqual(self.run_main("C2"), 1)
        self.assert_live_untouched()

    def test_missing_pi_copy_refuses(self):
        self.pi = self.dir / "nowhere"
        self.assertEqual(self.run_main("C2"), 1)
        self.assert_live_untouched()


class BackupNameTest(unittest.TestCase):
    """backup_path / write_backup never reuse a name."""

    def test_minute_then_seconds_then_counter(self):
        with tempfile.TemporaryDirectory() as d:
            live = Path(d) / "db.sqlite"
            live.write_bytes(b"x")
            now = datetime(2026, 11, 18, 17, 45, 9)
            names = [merge.write_backup(live, now).name for _ in range(3)]
            self.assertEqual(names, ["db.sqlite.bak-2026-11-18-1745",
                                     "db.sqlite.bak-2026-11-18-174509",
                                     "db.sqlite.bak-2026-11-18-174509-2"])


class RunningProgramFilterTest(unittest.TestCase):
    """running_app_processes keeps only programs run from this project."""

    def fake_pgrep(self, stdout):
        return mock.patch.object(
            merge.subprocess, "run",
            return_value=mock.Mock(stdout=stdout))

    def test_command_naming_project_counts(self):
        line = f"4242 python3 {merge.PROJECT_ROOT}/src/main.py"
        with self.fake_pgrep(line + "\n"):
            self.assertEqual(merge.running_app_processes(), [line])

    def test_other_project_ignored(self):
        with self.fake_pgrep("4243 python3 /elsewhere/main.py\n"), \
                mock.patch.object(merge.os, "readlink",
                                  return_value="/elsewhere"):
            self.assertEqual(merge.running_app_processes(), [])

    def test_pgrep_missing_reports_unknown(self):
        with mock.patch.object(merge.subprocess, "run",
                               side_effect=FileNotFoundError):
            self.assertIsNone(merge.running_app_processes())


if __name__ == "__main__":
    unittest.main()
