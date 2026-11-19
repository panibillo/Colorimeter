#!/usr/bin/env python3
"""
Unit tests for desktop/merge_pi_db.py: the safety layer (step 1), the
schema comparison (step 2), keyed tables (step 3), settings and versioned
tables (step 4), log tables (step 5), the merge base (step 6), and
merging every table at once with --all (step 7).

What these tests hold the script to: the live database is written only by a
single os.replace of a checked staging copy, after a yes, with a backup that
never overwrites an older one.  Any "no", error, or change to the live file
while the run was working leaves the live file byte-for-byte as it was, with
no staging copy left behind.

The schema tests check that what the Pi has and the desktop lacks (a table,
a column, an index) is found from the databases themselves and added only
with the user's say-so, and that skipping or quitting undoes it.

The keyed-table tests check that rows are matched on the key the schema
declares (with its collation, never the rowid), that a field recorded on the
desktop is never overwritten unless chosen, and that each choice (apply the
suggestions, review, Pi / desktop for all the rest, skip, quit) does what it
says.

The settings tests use a small `config`-shaped table: rows named by (role,
name, value), with `active` and `isdefault` each marking one row per setting.
The versioned tests use a small `roi`-shaped table matched by rowid, in each
of its situations: the Pi ahead, the desktop ahead, only flags differing,
and both sides having added rows.

The log tests check that rows are matched by content (repeats counted), the
Pi's new rows are appended after the desktop's, and a second run finds
nothing more to do.

The merge-base tests (step 6) check that the base is saved only after a
completed, written (or already-equal) merge of a whole table, and that with
it each kind of table tells which side changed what: a value only the Pi
changed is suggested from the Pi, one only the desktop changed is kept, and
rows the desktop deleted are not brought back unless chosen.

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
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

_ROOT = Path(__file__).resolve().parent.parent
_SPEC = importlib.util.spec_from_file_location(
    "merge_pi_db", _ROOT / "desktop" / "merge_pi_db.py")
merge = importlib.util.module_from_spec(_SPEC)
# Registered before running it: dataclasses look their module up by name.
sys.modules[_SPEC.name] = merge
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


#: Start of the final question, before the live db is replaced.
WRITE_PROMPT = "Write these changes"


def yes_to_everything(prompt: str) -> str:
    """Apply every step ('a') and say yes to writing."""
    return "y" if WRITE_PROMPT in prompt else "a"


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

    def run_main(self, *extra, ask=None):
        """main() on the test dbs, output captured; returns the exit status."""
        argv = ["--from-file", str(self.pi), "--local-db", str(self.live),
                *extra]
        ask = ask or yes_to_everything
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
        self.assertEqual(self.run_main("C2", ask=Answers("a", "n")), 1)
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
            if WRITE_PROMPT not in prompt:
                return "a"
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


class Answers:
    """
    A stand-in for input(): hands out scripted answers in order.

    Attributes:
        prompts: Every prompt shown, for checking what was asked.
    """

    def __init__(self, *answers):
        self._answers = list(answers)
        self.prompts = []

    def __call__(self, prompt):
        self.prompts.append(prompt)
        if not self._answers:
            raise AssertionError(f"unexpected question: {prompt}")
        return self._answers.pop(0)


def columns(path: Path, table: str) -> list[str]:
    con = sqlite3.connect(path)
    try:
        return [r[1] for r in con.execute(f"PRAGMA table_info({table})")]
    finally:
        con.close()


def user_version(path: Path, version: int) -> None:
    con = sqlite3.connect(path)
    con.execute(f"PRAGMA user_version = {version}")
    con.close()


class SchemaStepTest(unittest.TestCase):
    """The Pi gained a column, a table and an index the desktop lacks."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.live = make_db(self.dir / "colorimeter.sqlite", {"C1": "12.8"})
        self.pi = make_db(self.dir / "pi_copy", {"C1": "12.8", "C2": "40"})
        con = sqlite3.connect(self.pi)
        con.executescript("""
            ALTER TABLE samples ADD COLUMN
                holder TEXT COLLATE NOCASE -- e.g. 'H1, cassette'
                DEFAULT 'none';
            UPDATE samples SET holder = 'H1' WHERE samp_no = 'C2';
            CREATE TABLE newlog (rowid INTEGER PRIMARY KEY, note TEXT);
            INSERT INTO newlog (rowid, note) VALUES (5, 'a'), (9, 'b');
            CREATE INDEX ix_newlog_note ON newlog (note);
            CREATE INDEX ix_samples_holder ON samples (holder);
        """)
        con.close()
        self.live_bytes = self.live.read_bytes()
        patcher = mock.patch.object(merge, "running_app_processes",
                                    return_value=[])
        patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        self._tmp.cleanup()

    def run_main(self, *extra, ask):
        argv = ["--from-file", str(self.pi), "--local-db", str(self.live),
                *extra]
        with contextlib.redirect_stdout(io.StringIO()) as out, \
                contextlib.redirect_stderr(io.StringIO()):
            status = merge.main(argv, ask=ask)
        self.stdout = out.getvalue()
        return status

    def holder_of(self, samp_no):
        con = sqlite3.connect(self.live)
        try:
            return con.execute("SELECT holder FROM samples WHERE samp_no = ?",
                               (samp_no,)).fetchone()[0]
        finally:
            con.close()

    def indexes(self):
        con = sqlite3.connect(self.live)
        try:
            return {r[0] for r in con.execute(
                "SELECT name FROM sqlite_master WHERE type = 'index' "
                "AND sql IS NOT NULL")}
        finally:
            con.close()

    def test_found_from_the_databases(self):
        rcon = sqlite3.connect(self.pi)
        lcon = sqlite3.connect(self.live)
        diff = merge.compare_schemas(rcon, lcon)
        rcon.close()
        lcon.close()
        text = [ch.description for ch in diff.changes]
        self.assertEqual(len(text), 3)
        self.assertIn("table `newlog`", text[0])            # tables first
        self.assertIn("`samples.holder`", text[1])          # then columns
        self.assertIn("COLLATE NOCASE", text[1])            # whole definition
        self.assertIn("index `ix_samples_holder`", text[2])  # then indexes

    def test_apply_all_adds_column_and_copies_into_it(self):
        ask = Answers("a", "a", "y")
        self.assertEqual(self.run_main("C2", ask=ask), 0)
        self.assertIn("holder", columns(self.live, "samples"))
        self.assertEqual(self.holder_of("C2"), "H1")
        self.assertEqual(self.holder_of("C1"), "none")      # its DEFAULT
        self.assertIn("ix_samples_holder", self.indexes())
        # Only samples' schema is compared on a --table samples run.
        self.assertNotIn("newlog", self.stdout)

    def test_column_keeps_its_collation(self):
        self.run_main("C2", ask=Answers("a", "a", "y"))
        con = sqlite3.connect(self.live)
        n = con.execute("SELECT COUNT(*) FROM samples "
                        "WHERE holder = 'h1'").fetchone()[0]
        con.close()
        self.assertEqual(n, 1)

    def test_review_and_decline_the_column(self):
        # column: no; index: no (it needs the column); then write.
        ask = Answers("r", "n", "n", "a", "y")
        self.assertEqual(self.run_main("C2", ask=ask), 0)
        self.assertNotIn("holder", columns(self.live, "samples"))
        self.assertEqual(read_samples(self.live), {"C1": "12.8", "C2": "40"})
        self.assertIn("left out, so not copied: holder", self.stdout)

    def test_skip_mid_review_undoes_the_step(self):
        ask = Answers("r", "y", "s", "a", "y")  # column yes, then skip step
        self.assertEqual(self.run_main("C2", ask=ask), 0)
        self.assertNotIn("holder", columns(self.live, "samples"))
        self.assertNotIn("ix_samples_holder", self.indexes())
        self.assertIn("C2", read_samples(self.live))

    def test_quit_writes_nothing(self):
        self.assertEqual(self.run_main("C2", ask=Answers("q")), 1)
        self.assertEqual(self.live.read_bytes(), self.live_bytes)
        self.assertEqual(list(self.dir.glob("*.merging*")), [])

    def test_new_table_is_created_with_rows_rowids_and_index(self):
        ask = Answers("a", "y")
        self.assertEqual(self.run_main("--table", "newlog", ask=ask), 0)
        con = sqlite3.connect(self.live)
        rows = con.execute("SELECT rowid, note FROM newlog").fetchall()
        con.close()
        self.assertEqual(rows, [(5, "a"), (9, "b")])
        self.assertIn("ix_newlog_note", self.indexes())

    def test_declining_new_table_stops(self):
        status = self.run_main("--table", "newlog", ask=Answers("s"))
        self.assertEqual(status, 1)
        self.assertEqual(self.live.read_bytes(), self.live_bytes)

    def test_schema_only_change_is_still_written(self):
        # No rows to copy (C99 isn't on the Pi), but the column is new.
        self.assertEqual(self.run_main("C99", ask=Answers("a", "y")), 0)
        self.assertIn("holder", columns(self.live, "samples"))

    def test_dry_run_asks_nothing_and_writes_nothing(self):
        self.assertEqual(self.run_main("C2", "--dry-run", ask=Answers()), 0)
        self.assertEqual(self.live.read_bytes(), self.live_bytes)
        self.assertIn("+ column `samples.holder`", self.stdout)

    def test_refused_column_is_reported_and_left_out(self):
        # A UNIQUE column can be made with its table but not added later,
        # so rebuild the Pi's table with one.
        con = sqlite3.connect(self.pi)
        con.executescript("""
            ALTER TABLE samples RENAME TO old;
            CREATE TABLE samples (rowid INTEGER PRIMARY KEY,
                samp_no TEXT UNIQUE NOT NULL COLLATE NOCASE,
                manual_read TEXT, holder TEXT, batch TEXT UNIQUE);
            INSERT INTO samples (samp_no, manual_read, holder)
                SELECT samp_no, manual_read, holder FROM old;
            DROP TABLE old;
        """)
        con.close()
        self.assertEqual(self.run_main("C2", ask=Answers("a", "a", "y")), 0)
        self.assertIn("couldn't add the column", self.stdout)
        self.assertNotIn("batch", columns(self.live, "samples"))
        self.assertIn("holder", columns(self.live, "samples"))

    def test_version_mismatch_asks_and_defaults_to_quit(self):
        user_version(self.pi, 3)
        self.assertEqual(self.run_main("C2", ask=Answers("")), 1)
        self.assertEqual(self.live.read_bytes(), self.live_bytes)

    def test_version_mismatch_continue(self):
        user_version(self.pi, 3)
        self.assertEqual(self.run_main("C2", ask=Answers("c", "a", "a", "y")),
                         0)
        self.assertIn("holder", columns(self.live, "samples"))

    def test_desktop_only_column_is_a_note_not_a_question(self):
        con = sqlite3.connect(self.pi)
        con.close()
        con = sqlite3.connect(self.live)
        con.execute("ALTER TABLE samples ADD COLUMN cap_style TEXT")
        con.close()
        self.run_main("C2", "--dry-run", ask=Answers())
        self.assertIn("`samples.cap_style` is only on the desktop", self.stdout)


def make_keyed_dbs(folder: Path) -> tuple[Path, Path]:
    """
    A desktop db and a Pi db whose `samples` rows differ in every way a
    keyed merge has to handle.

    Desktop: C1 12.8 | C2 (empty) | C3 x | C5 '' | X1 (desktop only),
             plus a desktop-only column cap_style.
    Pi:      c1 12.8 (key in lower case) | C2 40 | C3 y | C4 5 (new) |
             C5 NULL (NULL vs '': no difference).
    """
    live = folder / "colorimeter.sqlite"
    con = sqlite3.connect(live)
    con.execute(_SCHEMA)
    con.execute("ALTER TABLE samples ADD COLUMN cap_style TEXT")
    con.executemany(
        "INSERT INTO samples (rowid, samp_no, manual_read, cap_style) "
        "VALUES (?, ?, ?, ?)",
        [(10, "C1", "12.8", "H1"), (11, "C2", None, "H1"),
         (12, "C3", "x", "H1"), (13, "C5", "", "H1"), (14, "X1", "1", None)])
    con.commit()
    con.close()
    pi = folder / "pi_copy"
    con = sqlite3.connect(pi)
    con.execute(_SCHEMA)
    con.executemany(            # rowids deliberately clash with the desktop's
        "INSERT INTO samples (rowid, samp_no, manual_read) VALUES (?, ?, ?)",
        [(10, "c1", "12.8"), (11, "C3", "y"), (12, "C2", "40"),
         (13, "C4", "5"), (14, "C5", None)])
    con.commit()
    con.close()
    return live, pi


class KeyedTableTest(unittest.TestCase):
    """`samples` merged on samp_no, field by field."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.live, self.pi = make_keyed_dbs(self.dir)
        self.live_bytes = self.live.read_bytes()
        patcher = mock.patch.object(merge, "running_app_processes",
                                    return_value=[])
        patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        self._tmp.cleanup()

    def run_main(self, *extra, ask):
        argv = ["--from-file", str(self.pi), "--local-db", str(self.live),
                *extra]
        with contextlib.redirect_stdout(io.StringIO()) as out, \
                contextlib.redirect_stderr(io.StringIO()) as err:
            status = merge.main(argv, ask=ask)
        self.stdout, self.stderr = out.getvalue(), err.getvalue()
        return status

    def plan(self, wanted=()):
        rcon, lcon = sqlite3.connect(self.pi), sqlite3.connect(self.live)
        try:
            kind, key = merge.table_kind(rcon, lcon, "samples")
            cols, _, local_only = merge.shared_columns(rcon, lcon, "samples")
            return kind, merge.plan_keyed(rcon, lcon, "samples", key, cols,
                                          local_only, list(wanted))
        finally:
            rcon.close()
            lcon.close()

    def test_plan(self):
        kind, plan = self.plan()
        self.assertEqual(kind, "keyed")
        self.assertEqual(plan.key.columns, ("samp_no",))
        self.assertEqual([plan.label(r) for r in plan.inserts], ["C4"])
        self.assertEqual(plan.same, 2)                  # c1 = C1; C5 NULL = ''
        self.assertEqual(plan.local_only, ["X1"])
        found = {(d.label, d.column, d.suggest) for d in plan.diffs}
        self.assertEqual(found, {("C2", "manual_read", "p"),    # fills blank
                                 ("C3", "manual_read", "l")})   # real conflict

    def test_apply_suggestions(self):
        self.assertEqual(self.run_main(ask=Answers("a", "y")), 0)
        self.assertEqual(read_samples(self.live),
                         {"C1": "12.8", "C2": "40", "C3": "x", "C4": "5",
                          "C5": "", "X1": "1"})
        con = sqlite3.connect(self.live)
        rows = dict(con.execute("SELECT samp_no, cap_style FROM samples"))
        con.close()
        self.assertEqual(rows["C1"], "H1")              # desktop-only kept
        self.assertIsNone(rows["C4"])                   # new row: empty
        self.assertIn("have no cap_style", self.stdout)

    def test_review_each(self):
        # C2: keep the desktop's empty field; C3: take the Pi's.
        self.assertEqual(self.run_main(ask=Answers("r", "l", "p", "y")), 0)
        got = read_samples(self.live)
        self.assertIsNone(got["C2"])
        self.assertEqual(got["C3"], "y")

    def test_pi_for_all_the_rest(self):
        self.assertEqual(self.run_main(ask=Answers("r", "P", "y")), 0)
        got = read_samples(self.live)
        self.assertEqual((got["C2"], got["C3"]), ("40", "y"))

    def test_enter_takes_the_suggestion(self):
        self.assertEqual(self.run_main(ask=Answers("r", "", "", "y")), 0)
        got = read_samples(self.live)
        self.assertEqual((got["C2"], got["C3"]), ("40", "x"))

    def test_skip_table_writes_nothing(self):
        self.assertEqual(self.run_main(ask=Answers("s")), 0)
        self.assertIn("Nothing changed", self.stdout)
        self.assertEqual(self.live.read_bytes(), self.live_bytes)

    def test_skip_during_review_writes_nothing(self):
        self.assertEqual(self.run_main(ask=Answers("r", "p", "s")), 0)
        self.assertEqual(self.live.read_bytes(), self.live_bytes)

    def test_quit_during_review(self):
        self.assertEqual(self.run_main(ask=Answers("r", "q")), 1)
        self.assertEqual(self.live.read_bytes(), self.live_bytes)
        self.assertEqual(list(self.dir.glob("*.merging*")), [])

    def test_named_keys_only(self):
        self.assertEqual(self.run_main("c4", "C3", "C9", ask=Answers("a", "y")),
                         0)
        self.assertIn("C9: not on the Pi", self.stdout)
        got = read_samples(self.live)
        self.assertEqual(got["C4"], "5")
        self.assertIsNone(got["C2"])        # not named, so not touched
        self.assertEqual(got["C3"], "x")    # named: suggestion keeps desktop

    def test_yes_takes_suggestions_without_asking(self):
        def ask(prompt):
            raise AssertionError("asked despite --yes")
        self.assertEqual(self.run_main("--yes", ask=ask), 0)
        got = read_samples(self.live)
        self.assertEqual((got["C2"], got["C3"], got["C4"]), ("40", "x", "5"))

    def test_dry_run_lists_and_asks_nothing(self):
        self.assertEqual(self.run_main("--dry-run", ask=Answers()), 0)
        self.assertIn("1 to add, 2 the same, 2 differing", self.stdout)
        self.assertIn("C3 manual_read", self.stdout)
        self.assertEqual(self.live.read_bytes(), self.live_bytes)

    def test_refused_row_is_reported_and_others_kept(self):
        # A second UNIQUE column on both sides: the Pi's new C4 collides
        # with desktop C1 on it.
        for path, values in ((self.live, {"C1": "k1"}),
                             (self.pi, {"c1": "k0", "C4": "k1"})):
            con = sqlite3.connect(path)
            con.execute("ALTER TABLE samples ADD COLUMN tag TEXT")
            con.execute("CREATE UNIQUE INDEX ux_tag ON samples (tag)")
            con.executemany("UPDATE samples SET tag = ? WHERE samp_no = ?",
                            [(v, k) for k, v in values.items()])
            con.commit()
            con.close()
        # Questions in key order: C1 tag (keep k1), C2, C3 (take the Pi's).
        self.assertEqual(self.run_main(ask=Answers("r", "l", "p", "p", "y")),
                         0)
        self.assertIn("couldn't add C4", self.stdout)
        got = read_samples(self.live)
        self.assertNotIn("C4", got)
        self.assertEqual((got["C2"], got["C3"]), ("40", "y"))

    def test_many_column_key_refuses_named_keys(self):
        for path in (self.live, self.pi):
            con = sqlite3.connect(path)
            con.execute("CREATE TABLE cells (a TEXT, b TEXT, v REAL, "
                        "UNIQUE (a, b))")
            con.close()
        status = self.run_main("--table", "cells", "x", ask=Answers())
        self.assertEqual(status, 1)
        self.assertIn("one-column key", self.stderr)


class TableKindTest(unittest.TestCase):
    """table_kind reads how to merge a table from its schema alone."""

    CASES = {
        "keyed": "CREATE TABLE t (rowid INTEGER PRIMARY KEY, "
                 "code TEXT UNIQUE, active INTEGER)",
        "keyed2": "CREATE TABLE t (samp_no TEXT, section TEXT, v REAL, "
                  "PRIMARY KEY (samp_no, section))",
        "settings": "CREATE TABLE t (role TEXT, name TEXT, value TEXT, "
                    "active INTEGER, UNIQUE (role, name, value)); "
                    "CREATE UNIQUE INDEX ux ON t (role, name) "
                    "WHERE active = 1",
        "versioned": "CREATE TABLE t (rowid INTEGER PRIMARY KEY, led TEXT, "
                     "active INTEGER); CREATE UNIQUE INDEX ux "
                     "ON t (led, active)",
        "log": "CREATE TABLE t (rowid INTEGER PRIMARY KEY, note TEXT)",
    }

    def kind(self, ddl):
        con = sqlite3.connect(":memory:")
        con.executescript(ddl)
        try:
            return merge.table_kind(con, con, "t")
        finally:
            con.close()

    def test_kinds(self):
        for expected, ddl in self.CASES.items():
            with self.subTest(expected):
                kind, key = self.kind(ddl)
                self.assertEqual(kind, expected.rstrip("2"))
        self.assertEqual(self.kind(self.CASES["keyed2"])[1].columns,
                         ("samp_no", "section"))

    def test_key_must_be_on_both_sides(self):
        pi = sqlite3.connect(":memory:")
        pi.execute("CREATE TABLE t (code TEXT, active INTEGER)")
        desk = sqlite3.connect(":memory:")
        desk.execute("CREATE TABLE t (code TEXT UNIQUE, active INTEGER)")
        self.assertEqual(merge.table_kind(pi, desk, "t"), ("versioned", None))

    def test_collation_comes_with_the_key(self):
        con = sqlite3.connect(":memory:")
        con.execute(_SCHEMA)
        [key] = merge.natural_keys(con, "samples")
        self.assertEqual(key.collations, ("NOCASE",))


class MergeRun:
    """Mixin: a temp folder, a stubbed program check, and main() runs."""

    def make_folder(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)
        self.live = self.dir / "colorimeter.sqlite"
        self.pi = self.dir / "pi_copy"
        patcher = mock.patch.object(merge, "running_app_processes",
                                    return_value=[])
        patcher.start()
        self.addCleanup(patcher.stop)

    def run_main(self, *extra, ask):
        argv = ["--from-file", str(self.pi), "--local-db", str(self.live),
                *extra]
        with contextlib.redirect_stdout(io.StringIO()) as out, \
                contextlib.redirect_stderr(io.StringIO()) as err:
            status = merge.main(argv, ask=ask)
        self.stdout, self.stderr = out.getvalue(), err.getvalue()
        return status

    def query(self, sql):
        con = sqlite3.connect(self.live)
        try:
            return con.execute(sql).fetchall()
        finally:
            con.close()


#: A config-shaped settings table, as in src/db_DDL.sql.
_CONFIG = """
CREATE TABLE config (
    rowid     INTEGER PRIMARY KEY NOT NULL,
    active    INTEGER NOT NULL DEFAULT 1,
    isdefault INTEGER NOT NULL DEFAULT 0,
    role      TEXT NOT NULL COLLATE NOCASE,
    name      TEXT NOT NULL COLLATE NOCASE,
    value     TEXT NOT NULL DEFAULT '',
    remark    TEXT,
    CONSTRAINT un_config_value UNIQUE (role, name, value));
CREATE UNIQUE INDEX ux_config_one_active ON config (role, name)
    WHERE active = 1;
CREATE UNIQUE INDEX ux_config_one_default ON config (role, name)
    WHERE isdefault = 1;
"""


def make_config(path: Path, rows) -> None:
    """rows: (rowid, role, name, value, active, isdefault)."""
    con = sqlite3.connect(path)
    con.executescript(_CONFIG)
    con.executemany("INSERT INTO config (rowid, role, name, value, active, "
                    "isdefault) VALUES (?, ?, ?, ?, ?, ?)", rows)
    con.commit()
    con.close()


class SettingsTableTest(MergeRun, unittest.TestCase):
    """
    Desktop: a.x = 1 (active, default) | a.y = 5 (active), 6 (history) |
             a.z = 7 (active; desktop-only setting)
    Pi:      a.x = 1 (retired), 2 (active, default; new row) |
             A.Y = 5 (active; role in other case) | a.w = 9 (new setting)
    Rowids clash on purpose: config rowids differ between the databases.
    """

    def setUp(self):
        self.make_folder()
        make_config(self.live, [(1, "a", "x", "1", 1, 1),
                                (2, "a", "y", "5", 1, 0),
                                (3, "a", "y", "6", 0, 0),
                                (4, "a", "z", "7", 1, 0)])
        make_config(self.pi, [(1, "a", "x", "1", 0, 0),
                              (2, "A", "Y", "5", 1, 0),
                              (3, "a", "x", "2", 1, 1),
                              (4, "a", "w", "9", 1, 0)])
        self.live_bytes = self.live.read_bytes()

    def active(self, flag="active"):
        return dict(self.query(f"SELECT name, value FROM config "
                               f"WHERE {flag} = 1"))

    def test_found_from_the_schema(self):
        rcon, lcon = sqlite3.connect(self.pi), sqlite3.connect(self.live)
        kind, spec = merge.table_kind(rcon, lcon, "config")
        diffs = merge.plan_flags(rcon, lcon, "config", spec)
        rcon.close()
        lcon.close()
        self.assertEqual(kind, "settings")
        self.assertEqual(spec.identity.columns, ("role", "name", "value"))
        self.assertEqual(sorted(spec.flags), ["active", "isdefault"])
        self.assertEqual([(d.label, d.column, d.local, d.pi, d.suggest)
                          for d in diffs],
                         [("a.w", "[active]", "(none)", "9", "p"),
                          ("a.x", "[active]", "1", "2", "l"),
                          ("a.x", "[isdefault]", "1", "2", "l")])

    def test_apply_suggestions(self):
        self.assertEqual(self.run_main("--table", "config",
                                       ask=Answers("a", "y")), 0)
        # New rows arrive as history; a.w (new setting) becomes active.
        self.assertEqual(self.active(), {"x": "1", "y": "5", "z": "7",
                                         "w": "9"})
        self.assertEqual(self.active("isdefault"), {"x": "1"})
        self.assertEqual(self.query("SELECT active, isdefault FROM config "
                                    "WHERE name = 'x' AND value = '2'"),
                         [(0, 0)])

    def test_take_the_pi_for_every_setting(self):
        self.assertEqual(self.run_main("--table", "config",
                                       ask=Answers("r", "P", "y")), 0)
        self.assertEqual(self.active(), {"x": "2", "y": "5", "z": "7",
                                         "w": "9"})
        self.assertEqual(self.active("isdefault"), {"x": "2"})
        # The desktop's old values stay, as history.
        self.assertEqual(self.query("SELECT value FROM config WHERE "
                                    "name = 'y' ORDER BY value"),
                         [("5",), ("6",)])

    def test_review_mixed(self):
        # a.w: Pi; a.x active: Pi; a.x default: desktop.
        self.assertEqual(self.run_main("--table", "config",
                                       ask=Answers("r", "p", "p", "l", "y")),
                         0)
        self.assertEqual(self.active()["x"], "2")
        self.assertEqual(self.active("isdefault"), {"x": "1"})

    def test_skip_and_quit_write_nothing(self):
        self.assertEqual(self.run_main("--table", "config",
                                       ask=Answers("s")), 0)
        self.assertEqual(self.live.read_bytes(), self.live_bytes)
        self.assertEqual(self.run_main("--table", "config",
                                       ask=Answers("r", "q")), 1)
        self.assertEqual(self.live.read_bytes(), self.live_bytes)

    def test_dry_run(self):
        self.assertEqual(self.run_main("--table", "config", "--dry-run",
                                       ask=Answers()), 0)
        self.assertIn("2 to add", self.stdout)
        self.assertIn("a.x [active]", self.stdout)
        self.assertEqual(self.live.read_bytes(), self.live_bytes)


def make_versioned(path: Path, rows) -> None:
    """rows: (rowid, name, x, active) in a roi-shaped table."""
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE v (rowid INTEGER PRIMARY KEY, name TEXT, "
                "x REAL, active INTEGER NOT NULL DEFAULT 1)")
    con.executemany("INSERT INTO v VALUES (?, ?, ?, ?)", rows)
    con.commit()
    con.close()


class VersionedTableTest(MergeRun, unittest.TestCase):
    """A roi-shaped table: rows matched by rowid, rowids never changed."""

    BASE = [(1, "bound", 1.0, 0), (2, "bound", 2.0, 1), (3, "chip", 5.0, 1)]

    def setUp(self):
        self.make_folder()

    def rows(self):
        return self.query("SELECT rowid, name, x, active FROM v ORDER BY 1")

    def plan(self):
        rcon, lcon = sqlite3.connect(self.pi), sqlite3.connect(self.live)
        try:
            self.assertEqual(merge.table_kind(rcon, lcon, "v")[0],
                             "versioned")
            cols, _, _ = merge.shared_columns(rcon, lcon, "v")
            return merge.plan_versioned(rcon, lcon, "v", cols)
        finally:
            rcon.close()
            lcon.close()

    def setup_pi_ahead(self):
        make_versioned(self.live, self.BASE)
        pi = [(1, "bound", 1.0, 0), (2, "bound", 2.0, 0), (3, "chip", 5.0, 1),
              (4, "bound", 3.0, 1)]
        make_versioned(self.pi, pi)
        return pi

    def test_pi_ahead_takes_rows_and_flags(self):
        pi = self.setup_pi_ahead()
        plan = self.plan()
        self.assertEqual(plan.situation, "pi_ahead")
        self.assertEqual(plan.flag_diffs, [(2, 1, 0)])
        self.assertEqual(self.run_main("--table", "v",
                                       ask=Answers("a", "y")), 0)
        self.assertEqual(self.rows(), pi)

    def test_pi_ahead_skip(self):
        self.setup_pi_ahead()
        self.assertEqual(self.run_main("--table", "v", ask=Answers("s")), 0)
        self.assertEqual(self.rows(), self.BASE)

    def test_desktop_ahead_keeps_by_default(self):
        desk = self.BASE[:1] + [(2, "bound", 2.0, 0), self.BASE[2],
                                (4, "bound", 9.0, 1)]
        make_versioned(self.live, desk)
        make_versioned(self.pi, self.BASE)
        self.assertEqual(self.plan().situation, "desktop_ahead")
        self.assertEqual(self.run_main("--table", "v", ask=Answers("")), 0)
        self.assertEqual(self.rows(), desk)
        self.assertIn("Push it to the Pi", self.stdout)

    def test_desktop_ahead_replace_names_what_it_drops(self):
        make_versioned(self.live, self.BASE + [(4, "bound", 9.0, 0)])
        make_versioned(self.pi, self.BASE)
        ask = Answers("m", "y")
        self.assertEqual(self.run_main("--table", "v", ask=ask), 0)
        self.assertIn("drops desktop rowids 4", ask.prompts[0])
        self.assertEqual(self.rows(), self.BASE)

    def test_flags_only(self):
        make_versioned(self.live, self.BASE)
        make_versioned(self.pi, [(1, "bound", 1.0, 1), (2, "bound", 2.0, 0),
                                 self.BASE[2]])
        self.assertEqual(self.plan().situation, "flags_only")
        # --no-base: who changed the flags stays unknown on the second run
        # too (MergeBaseTest covers what the base adds).
        self.assertEqual(self.run_main("--table", "v", "--no-base",
                                       ask=Answers("k")), 0)
        self.assertEqual(self.rows(), self.BASE)
        self.assertEqual(self.run_main("--table", "v", "--no-base",
                                       ask=Answers("p", "y")), 0)
        self.assertEqual([r[3] for r in self.rows()], [1, 0, 1])

    def test_diverged(self):
        make_versioned(self.live, self.BASE + [(4, "desk", 4.0, 1)])
        make_versioned(self.pi, self.BASE + [(4, "pi", 4.5, 1),
                                             (5, "pi", 5.5, 1)])
        plan = self.plan()
        self.assertEqual(plan.situation, "diverged")
        self.assertEqual(plan.collisions, [4])
        self.assertEqual(self.run_main("--table", "v", "--no-base",
                                       ask=Answers("")), 0)
        self.assertEqual(self.rows()[-1], (4, "desk", 4.0, 1))
        self.assertEqual(self.run_main("--table", "v", "--no-base",
                                       ask=Answers("m", "y")), 0)
        self.assertEqual(self.rows()[-1], (5, "pi", 5.5, 1))

    def test_refused_change_leaves_table_as_it_was(self):
        # A unique index the Pi's rows would break on the desktop.
        make_versioned(self.live, self.BASE)
        make_versioned(self.pi, self.BASE + [(4, "chip", 5.0, 0)])
        con = sqlite3.connect(self.live)
        con.execute("CREATE UNIQUE INDEX ux_v ON v (name, x)")
        con.close()
        con = sqlite3.connect(self.pi)
        con.execute("CREATE UNIQUE INDEX ux_v ON v (name, x, active)")
        con.close()
        status = self.run_main("--table", "v", ask=Answers("a"))
        self.assertEqual(status, 0)
        self.assertIn("couldn't change v", self.stdout)
        self.assertEqual(self.rows(), self.BASE)

    def test_rowid_ranges(self):
        self.assertEqual(merge.rowid_ranges([41, 43, 42, 80, 7]),
                         "7, 41-43, 80")


def make_log(path: Path, rows, ddl="CREATE TABLE lg (rowid INTEGER PRIMARY "
             "KEY, msg TEXT, n INTEGER)") -> None:
    """rows: (rowid, msg, n) in a log-shaped table."""
    con = sqlite3.connect(path)
    con.execute(ddl)
    con.executemany("INSERT INTO lg VALUES (?, ?, ?)", rows)
    con.commit()
    con.close()


class LogTableTest(MergeRun, unittest.TestCase):
    """
    Desktop: A, B.   Pi: A, C, C (a repeat), all under clashing rowids.
    """

    def setUp(self):
        self.make_folder()
        make_log(self.live, [(1, "A", 1), (2, "B", 2)])
        make_log(self.pi, [(1, "A", 1), (2, "C", 3), (3, "C", 3)])

    def rows(self):
        return self.query("SELECT rowid, msg, n FROM lg ORDER BY rowid")

    def test_kind_and_plan(self):
        rcon, lcon = sqlite3.connect(self.pi), sqlite3.connect(self.live)
        try:
            self.assertEqual(merge.table_kind(rcon, lcon, "lg"), ("log", None))
            plan = merge.plan_log(rcon, lcon, "lg", ["msg", "n"])
        finally:
            rcon.close()
            lcon.close()
        self.assertEqual((plan.same, plan.appends, plan.local_only),
                         (1, [("C", 3), ("C", 3)], 1))

    def test_append_after_the_desktops_rows(self):
        self.assertEqual(self.run_main("--table", "lg",
                                       ask=Answers("a", "y")), 0)
        self.assertEqual(self.rows(), [(1, "A", 1), (2, "B", 2),
                                       (3, "C", 3), (4, "C", 3)])

    def test_second_run_finds_nothing_more(self):
        self.run_main("--table", "lg", ask=Answers("a", "y"))
        before = self.live.read_bytes()
        self.assertEqual(self.run_main("--table", "lg", ask=Answers()), 0)
        self.assertIn("nothing to do", self.stdout)
        self.assertEqual(self.live.read_bytes(), before)

    def test_replace_drops_the_desktops_own(self):
        ask = Answers("m", "y")
        self.assertEqual(self.run_main("--table", "lg", ask=ask), 0)
        self.assertIn("drops the desktop's 1 row(s)", ask.prompts[0])
        self.assertEqual(self.rows(), [(1, "A", 1), (2, "C", 3), (3, "C", 3)])

    def test_skip(self):
        before = self.live.read_bytes()
        self.assertEqual(self.run_main("--table", "lg", ask=Answers("s")), 0)
        self.assertEqual(self.live.read_bytes(), before)

    def test_mode_mirror_replaces_unasked(self):
        self.assertEqual(self.run_main("--table", "lg", "--mode", "mirror",
                                       ask=Answers("y")), 0)
        self.assertEqual(self.rows(), [(1, "A", 1), (2, "C", 3), (3, "C", 3)])


class RowidAliasTest(MergeRun, unittest.TestCase):
    """An INTEGER PRIMARY KEY under another name is the rowid: never matched."""

    def setUp(self):
        self.make_folder()

    def test_log_with_id_column(self):
        ddl = "CREATE TABLE lg (id INTEGER PRIMARY KEY, msg TEXT, n INTEGER)"
        make_log(self.live, [(1, "A", 1)], ddl)
        make_log(self.pi, [(7, "A", 1), (1, "C", 3)], ddl)
        self.assertEqual(self.run_main("--table", "lg",
                                       ask=Answers("a", "y")), 0)
        self.assertEqual(self.query("SELECT id, msg FROM lg ORDER BY id"),
                         [(1, "A"), (2, "C")])

    def test_keyed_with_id_column(self):
        ddl = ("CREATE TABLE eq (id INTEGER PRIMARY KEY, code TEXT UNIQUE, "
               "v TEXT)")
        for path, rows in ((self.live, [(1, "G1", "x")]),
                           (self.pi, [(5, "G1", "x"), (1, "G2", "y")])):
            con = sqlite3.connect(path)
            con.execute(ddl)
            con.executemany("INSERT INTO eq VALUES (?, ?, ?)", rows)
            con.commit()
            con.close()
        self.assertEqual(self.run_main("--table", "eq",
                                       ask=Answers("a", "y")), 0)
        self.assertIn("1 to add, 1 the same, 0 differing", self.stdout)
        self.assertEqual(self.query("SELECT id, code FROM eq ORDER BY id"),
                         [(1, "G1"), (2, "G2")])


def set_rows(path: Path, *statements) -> None:
    """Run SQL statements on the db at `path` and commit."""
    con = sqlite3.connect(path)
    for stmt in statements:
        con.execute(stmt)
    con.commit()
    con.close()


class MergeBaseTest(MergeRun, unittest.TestCase):
    """
    The merge base: each table as the Pi had it at its last merge, saved
    beside the live db, used to tell which side changed what.
    """

    def setUp(self):
        self.make_folder()
        self.base = self.dir / "colorimeter.pi-base.sqlite"
        make_db(self.live, {"C1": "a", "C2": "b"})
        make_db(self.pi, {"C1": "a", "C2": "b"})

    def first_merge(self, table="samples"):
        """A merge with nothing to do: saves the base without writing."""
        live_bytes = self.live.read_bytes()
        self.assertEqual(self.run_main("--table", table, ask=Answers()), 0)
        self.assertEqual(self.live.read_bytes(), live_bytes)
        self.assertTrue(self.base.is_file())

    def base_rows(self, sql):
        con = sqlite3.connect(self.base)
        try:
            return con.execute(sql).fetchall()
        finally:
            con.close()

    # ── when it is saved ──────────────────────────────────────────────────

    def test_saved_after_a_written_merge(self):
        set_rows(self.pi, "INSERT INTO samples (samp_no, manual_read) "
                          "VALUES ('C3', 'c')")
        self.assertEqual(self.run_main("--table", "samples",
                                       ask=Answers("a", "y")), 0)
        self.assertIn("no merge base yet", self.stdout)
        self.assertEqual(self.base_rows(
            "SELECT samp_no FROM samples ORDER BY 1"),
            [("C1",), ("C2",), ("C3",)])
        [(tbl, source)] = self.base_rows(
            "SELECT tbl, source FROM _merge_base")
        self.assertEqual((tbl, Path(source)), ("samples", self.pi))

    def test_not_saved_when_nothing_was_settled_or_written(self):
        set_rows(self.pi, "UPDATE samples SET manual_read = 'z' "
                          "WHERE samp_no = 'C1'")
        cases = [(("--dry-run",), Answers()),
                 ((), Answers("s")),                    # skipped
                 ((), Answers("r", "p", "n")),          # not written
                 (("C1",), Answers("a", "y")),          # some keys only
                 (("--no-base",), Answers("a", "y"))]
        for extra, ask in cases:
            with self.subTest(extra=extra):
                self.run_main("--table", "samples", *extra, ask=ask)
                self.assertFalse(self.base.exists())
        self.assertEqual(list(self.dir.glob("*.merging*")), [])

    def test_damaged_base_is_ignored(self):
        self.base.write_bytes(b"not a database" * 100)
        set_rows(self.pi, "UPDATE samples SET manual_read = 'z' "
                          "WHERE samp_no = 'C1'")
        self.assertEqual(self.run_main("--table", "samples", "--dry-run",
                                       ask=Answers()), 0)
        self.assertIn("damaged and is ignored", self.stdout)
        self.assertNotIn("changed on", self.stdout)

    def test_list_tables_shows_last_merged(self):
        self.first_merge()
        self.run_main("--list-tables", ask=Answers())
        line = next(l for l in self.stdout.splitlines()
                    if l.startswith("samples"))
        self.assertRegex(line, r"\d{4}-\d\d-\d\d \d\d:\d\d")

    # ── keyed tables ──────────────────────────────────────────────────────

    def test_keyed_side_decides_the_suggestion(self):
        self.first_merge()
        # Only the Pi changed C1: the Pi's value is suggested and taken.
        set_rows(self.pi, "UPDATE samples SET manual_read = 'pi' "
                          "WHERE samp_no = 'C1'")
        self.assertEqual(self.run_main("--table", "samples",
                                       ask=Answers("a", "y")), 0)
        self.assertIn("C1 manual_read  (changed on the Pi)", self.stdout)
        self.assertEqual(read_samples(self.live)["C1"], "pi")
        # Only the desktop changed C2: kept without asking.
        set_rows(self.live, "UPDATE samples SET manual_read = 'desk' "
                            "WHERE samp_no = 'C2'")
        self.assertEqual(self.run_main("--table", "samples", ask=Answers()),
                         0)
        self.assertIn("changed only on the desktop since the last merge, "
                      "kept: C2 manual_read", self.stdout)
        self.assertIn("nothing to do", self.stdout)
        self.assertEqual(read_samples(self.live)["C2"], "desk")
        # --no-base shows it as a plain difference again.
        self.run_main("--table", "samples", "--dry-run", "--no-base",
                      ask=Answers())
        self.assertIn("-> desktop: desk", self.stdout)
        # Both changed C2: a real conflict, the desktop's suggested.
        set_rows(self.pi, "UPDATE samples SET manual_read = 'pi2' "
                          "WHERE samp_no = 'C2'")
        self.run_main("--table", "samples", "--dry-run", ask=Answers())
        self.assertIn("C2 manual_read  (changed on both sides)", self.stdout)
        self.assertIn("-> desktop: desk", self.stdout)

    def test_keyed_pi_clearing_a_value_is_suggested(self):
        self.first_merge()
        set_rows(self.pi, "UPDATE samples SET manual_read = NULL "
                          "WHERE samp_no = 'C1'")
        self.run_main("--table", "samples", "--dry-run", ask=Answers())
        self.assertIn("-> Pi:      (empty)", self.stdout)

    def test_keyed_row_deleted_on_the_desktop_is_not_brought_back(self):
        self.first_merge()
        set_rows(self.live, "DELETE FROM samples WHERE samp_no = 'C2'")
        live_bytes = self.live.read_bytes()
        self.assertEqual(self.run_main("--table", "samples",
                                       ask=Answers("a")), 0)
        self.assertIn("the desktop deleted since the last merge", self.stdout)
        self.assertEqual(self.live.read_bytes(), live_bytes)
        self.assertEqual(self.run_main("--table", "samples",
                                       ask=Answers("b", "y")), 0)
        self.assertEqual(read_samples(self.live), {"C1": "a", "C2": "b"})

    def test_keyed_row_deleted_on_the_pi_is_kept(self):
        self.first_merge()
        set_rows(self.pi, "DELETE FROM samples WHERE samp_no = 'C2'")
        self.run_main("--table", "samples", ask=Answers())
        self.assertIn("the Pi deleted since the last merge, kept on the "
                      "desktop: C2", self.stdout)
        self.assertIn("C2", read_samples(self.live))

    # ── settings ──────────────────────────────────────────────────────────

    def test_settings_flag_moved_on_the_pi_is_suggested(self):
        rows = [(1, "a", "x", "1", 1, 1), (2, "a", "x", "2", 0, 0)]
        for path in (self.live, self.pi):
            path.unlink()
            make_config(path, rows)
        self.first_merge("config")
        set_rows(self.pi, "UPDATE config SET active = 0 WHERE rowid = 1",
                 "UPDATE config SET active = 1 WHERE rowid = 2")
        self.assertEqual(self.run_main("--table", "config",
                                       ask=Answers("a", "y")), 0)
        self.assertIn("a.x [active]  (changed on the Pi)", self.stdout)
        self.assertEqual(self.query("SELECT value FROM config "
                                    "WHERE active = 1"), [("2",)])

    def test_settings_flag_moved_on_the_desktop_is_kept_unasked(self):
        rows = [(1, "a", "x", "1", 1, 1), (2, "a", "x", "2", 0, 0)]
        for path in (self.live, self.pi):
            path.unlink()
            make_config(path, rows)
        self.first_merge("config")
        set_rows(self.live, "UPDATE config SET active = 0 WHERE rowid = 1",
                 "UPDATE config SET active = 1 WHERE rowid = 2")
        self.assertEqual(self.run_main("--table", "config", ask=Answers()),
                         0)
        self.assertIn("kept: a.x [active]", self.stdout)
        self.assertEqual(self.query("SELECT value FROM config "
                                    "WHERE active = 1"), [("2",)])

    # ── versioned ─────────────────────────────────────────────────────────

    def test_versioned_each_side_changed_different_rows(self):
        base = VersionedTableTest.BASE
        for path in (self.live, self.pi):
            path.unlink()
            make_versioned(path, base)
        self.first_merge("v")
        # The Pi retired row 2; the desktop added row 4.
        set_rows(self.pi, "UPDATE v SET active = 0 WHERE rowid = 2")
        set_rows(self.live, "INSERT INTO v VALUES (4, 'bound', 9.0, 1)")
        self.assertEqual(self.run_main("--table", "v",
                                       ask=Answers("a", "y")), 0)
        self.assertIn("Each side changed different rows", self.stdout)
        self.assertEqual(self.query("SELECT rowid, active FROM v ORDER BY 1"),
                         [(1, 0), (2, 0), (3, 1), (4, 1)])

    def test_versioned_flag_changed_on_the_desktop_is_kept(self):
        base = VersionedTableTest.BASE
        for path in (self.live, self.pi):
            path.unlink()
            make_versioned(path, base)
        self.first_merge("v")
        set_rows(self.live, "UPDATE v SET active = 1 WHERE rowid = 1")
        self.assertEqual(self.run_main("--table", "v", ask=Answers()), 0)
        self.assertIn("Only the desktop changed this table since the last "
                      "merge", self.stdout)
        self.assertEqual(self.query("SELECT active FROM v WHERE rowid = 1"),
                         [(1,)])

    # ── log ───────────────────────────────────────────────────────────────

    def test_log_rows_deleted_on_the_desktop_are_not_appended_again(self):
        for path in (self.live, self.pi):
            path.unlink()
        make_log(self.live, [(1, "A", 1)])
        make_log(self.pi, [(1, "A", 1), (2, "B", 2)])
        self.assertEqual(self.run_main("--table", "lg",
                                       ask=Answers("a", "y")), 0)
        set_rows(self.live, "DELETE FROM lg WHERE msg = 'B'")
        set_rows(self.pi, "INSERT INTO lg VALUES (3, 'C', 3)")
        self.assertEqual(self.run_main("--table", "lg",
                                       ask=Answers("a", "y")), 0)
        self.assertIn("1 Pi row(s) the desktop deleted", self.stdout)
        self.assertEqual(self.query("SELECT msg FROM lg ORDER BY rowid"),
                         [("A",), ("C",)])


class AllTablesTest(MergeRun, unittest.TestCase):
    """
    --all: every table both sides have, each merged its own way, one write.
    Desktop: samples C1 | lg A | local_t (desktop only).
    Pi:      samples C1, C2 | lg A, B.
    """

    def setUp(self):
        self.make_folder()
        make_db(self.live, {"C1": "a"})
        make_db(self.pi, {"C1": "a", "C2": "b"})
        make_log(self.live, [(1, "A", 1)],
                 ddl="CREATE TABLE lg (rowid INTEGER PRIMARY KEY, msg TEXT, "
                     "n INTEGER)")
        make_log(self.pi, [(1, "A", 1), (2, "B", 2)])
        set_rows(self.live, "CREATE TABLE local_t (x)",
                 "INSERT INTO local_t VALUES (1)")
        self.base = self.dir / "colorimeter.pi-base.sqlite"

    def test_every_table_and_one_write(self):
        ask = Answers("a", "a", "y")            # lg, samples, then write
        self.assertEqual(self.run_main("--all", ask=ask), 0)
        self.assertEqual(sum(WRITE_PROMPT in p for p in ask.prompts), 1)
        self.assertEqual(read_samples(self.live), {"C1": "a", "C2": "b"})
        self.assertEqual(self.query("SELECT msg FROM lg ORDER BY rowid"),
                         [("A",), ("B",)])
        self.assertEqual(self.query("SELECT x FROM local_t"), [(1,)])
        self.assertIn("desktop-only table(s) left alone: local_t",
                      self.stdout)
        self.assertIn("2 of 2 merged", self.stdout)
        con = sqlite3.connect(self.base)
        self.assertEqual(sorted(r[0] for r in con.execute(
            "SELECT tbl FROM _merge_base")), ["lg", "samples"])
        con.close()

    def test_skipping_one_table_keeps_the_others(self):
        self.assertEqual(self.run_main("--all", ask=Answers("s", "a", "y")),
                         0)
        self.assertEqual(self.query("SELECT msg FROM lg"), [("A",)])
        self.assertEqual(read_samples(self.live), {"C1": "a", "C2": "b"})
        self.assertIn("skipped or refused: lg", self.stdout)
        con = sqlite3.connect(self.base)
        self.assertEqual([r[0] for r in con.execute(
            "SELECT tbl FROM _merge_base")], ["samples"])
        con.close()

    def test_quit_writes_nothing(self):
        before = self.live.read_bytes()
        self.assertEqual(self.run_main("--all", ask=Answers("a", "q")), 1)
        self.assertEqual(self.live.read_bytes(), before)
        self.assertFalse(self.base.exists())

    def test_not_combined_with_a_table_mode_or_keys(self):
        for extra in (["--table", "lg"], ["--mode", "mirror"], ["C1"]):
            with self.subTest(extra=extra), \
                    contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):
                    merge.parse_args(["--all", *extra])


class ColumnDefinitionTest(unittest.TestCase):
    """column_definition reads a column out of a CREATE TABLE statement."""

    SQL = """CREATE TABLE treatments (
        rowid    INTEGER PRIMARY KEY NOT NULL,
        samp_no  TEXT UNIQUE NOT NULL COLLATE NOCASE,  -- samples.samp_no
        "test equip" TEXT,  -- code + description, e.g. 'B 250 Ehrl, unprot'
        ratio    REAL CHECK (ratio IN (1, 2)) /* a, b */ DEFAULT 1,
        note     TEXT DEFAULT 'a, ''b'' (c)',
        UNIQUE (samp_no, ratio)
    , standard_conc REAL)"""

    def test_columns(self):
        get = lambda c: merge.column_definition(self.SQL, c)
        self.assertEqual(get("samp_no"),
                         "samp_no TEXT UNIQUE NOT NULL COLLATE NOCASE")
        self.assertEqual(get("test equip"), '"test equip" TEXT')
        self.assertEqual(get("ratio"),
                         "ratio REAL CHECK (ratio IN (1, 2)) DEFAULT 1")
        self.assertEqual(get("note"), "note TEXT DEFAULT 'a, ''b'' (c)'")
        self.assertEqual(get("standard_conc"), "standard_conc REAL")
        self.assertEqual(get("SAMP_NO"),
                         "samp_no TEXT UNIQUE NOT NULL COLLATE NOCASE")
        self.assertIsNone(get("unique"))     # a constraint, not a column
        self.assertIsNone(get("missing"))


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
