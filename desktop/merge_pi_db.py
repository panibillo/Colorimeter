#!/usr/bin/env python3
"""
merge_pi_db.py — merge rows FROM the Pi's database INTO the local one.
------------------------------------------------------------------------------
Usage:
    ./merge_pi_db.py --all                             # every table
    ./merge_pi_db.py --from-file rpizero3_2026-11-18 --all
    ./merge_pi_db.py                                   # samples, all rows
    ./merge_pi_db.py C1015 C1016 ...                   # samples, by samp_no
    ./merge_pi_db.py --from-file rpizero3_2026-11-18 C1056   # a pulled copy
    ./merge_pi_db.py --table roi                       # roi, whole table
    ./merge_pi_db.py --list-tables
    ./merge_pi_db.py --table roi --dry-run
    ./merge_pi_db.py --remote rpizero3 C1015

(Formerly fetch_samplerows_from_pi.py.)

Reads the Pi's colorimeter.sqlite, either a file already pulled
(`--from-file`) or a throwaway copy fetched with scp from the same remote
path pulldb.sh/pushdb.sh use, and copies rows out of it into
src/colorimeter.sqlite here.  How each table is merged is read from its
schema; there is no list of tables to keep up to date.

  **keyed** — a table with a natural key: a UNIQUE constraint or index on
    plain columns that both databases have (`samp_no` for `samples` and
    `treatments`, `code` for `test_equip`), compared with its collation, so
    `samp_no` matches regardless of case.  Rowids are ignored: they differ
    between the two databases.
      - A Pi row the desktop lacks is added (new rowid).
      - A desktop row the Pi lacks is kept.
      - A field that differs is listed with a suggestion: the side that has
        a value when the other is blank, otherwise the desktop's, so nothing
        recorded on the desktop (e.g. `manual_read`) changes unless chosen.
    Choices: apply the suggestions, review each difference (Pi / desktop,
    or Pi / desktop for all the rest), skip the table, or quit.

  **settings** — a keyed table whose flags mark one row per group, found
    from partial UNIQUE indexes like `ON config (role, name) WHERE active =
    1`.  `config` is one: rows named by (role, name, value); `active` and
    `isdefault` each mark one value per setting.  The Pi's rows the desktop
    lacks are added as history (flags off), then each setting whose flagged
    value differs is listed, suggesting the desktop's unless only the Pi
    has one.  Same choices as keyed.  A flag is cleared across the setting
    before it is set on one row, so the one-per-setting index is never
    broken.

  **versioned** — an `active` column and no natural key (`roi`, `exposure`,
    `layermodels`).  These tables only gain rows, and other tables point at
    their rowids (`layermodels.roisamp/roi1/roi2/roibound` -> `roi.rowid`),
    so rows are matched by rowid and rowids are never changed.  What is
    offered depends on what happened:
      - only the Pi added rows: take them with the Pi's `active` flags;
      - only the desktop added rows (e.g. a flat-field fit): keep the
        desktop's, and push it to the Pi when it should be used there;
      - only `active` flags differ: keep the desktop's or take the Pi's;
      - both added rows: keep the desktop's table or replace it with the
        Pi's, which lists the desktop rowids it would drop.

  **log** — any other table (`exposure_log`, `data`): rows are matched by
    content (every shared column but the rowid, repeats counted), and the
    Pi's rows the desktop lacks are appended after the desktop's with new
    rowids.  Desktop-only rows are kept.  A second run finds nothing more
    to append.  Choices: append, replace with the Pi's table (naming how
    many desktop rows that drops), skip, or quit.

In every kind, a column that is the rowid under another name (a single
INTEGER PRIMARY KEY) is treated like the rowid: never compared or copied,
because its values differ between the databases.

The merge base: which side changed what
--------------------------------------
Two copies alone can't say whether a value differs because the Pi changed
it or the desktop did.  So after each merge the Pi's version of every table
that was fully merged is saved in `src/colorimeter.pi-base.sqlite` (beside
the live db; not under version control).  The next merge compares both sides
with it:

  * keyed and settings tables: a field or flag only the Pi changed is
    suggested from the Pi; one only the desktop changed is kept without
    asking (named in one line; `--no-base` to review it); one both changed
    is listed as "changed on both sides" with the desktop's suggested.  A Pi row the desktop deleted is not added back unless
    chosen ('b'); a desktop row the Pi deleted is kept.
  * versioned tables: rows and flags changed on one side are told apart
    from rows both sides added, so "each side changed different rows" can
    be merged (take the Pi's changes, keep the desktop's) instead of
    forcing one side's whole table.  When only the desktop changed the
    table, it is kept without asking (`--mode mirror` takes the Pi's).
  * log tables: Pi rows the desktop deleted are not appended again.

A table counts as fully merged when every difference was decided (applied,
or knowingly kept), the run was written or had nothing to write, and it was
not limited to some keys.  Skipped tables, dry runs and runs answered "no"
leave the base as it was.  Without a base (the first merge, or after
deleting it), the two-sided rules above apply.  After pushdb.sh, or after
restoring the desktop db from a backup, delete the base, since it no longer
matches what the two sides last agreed on.  `--no-base` neither uses nor
updates it.

`--all` merges every table both databases have, alphabetically, each the
way its schema calls for, after one schema step covering the whole
database.  Each table is its own step (skip one, and the others still
merge); quit stops everything; the live db is written once at the end.
Desktop-only tables are left alone.  It can't be combined with --table,
--mode or key values.

`--mode keyed` forces matching on a natural key; `--mode mirror` replaces
the whole local table with the Pi's, rowids and all, without asking (it
discards desktop-only rows).  Key values on the
command line (C1015 ...) limit a keyed table with a one-column key to those
rows.

Schema differences
------------------
Before any rows move, the two schemas are compared, read from the databases
themselves on every run, so later schema changes need no edit here.  What the
Pi has and the desktop lacks can be added to the staging copy:

  * a table: created from the Pi's own CREATE statement, with its indexes
    and triggers, and its rows copied with their rowids;
  * a column: added with ALTER TABLE using its full definition from the Pi
    (COLLATE, CHECK and DEFAULT included).  If SQLite can't add it to an
    existing table (e.g. UNIQUE), that is reported and it is left out;
  * an index, trigger or view.

The choices are apply all, review one by one (yes / no each), skip the step,
or quit.  Skipping undoes whatever the step had already added.  Nothing on
the desktop is ever removed or redefined: desktop-only tables and columns
(`sample_roi`, `samples.cap_style`) and definitions that differ are only
reported.  A different PRAGMA user_version is a warning that needs a
'continue'.  With `--table`, only that table's schema is compared;
`--list-tables` shows the whole comparison.

Only columns present in both databases' copy of the table are copied, so a
column left out above is not copied, and the run says so.

How the local db is kept safe
-----------------------------
The live file is never written while rows are being copied.  The steps:

  1. Refuse to start if the Colorimeter program is running from this
     project, or if a `-journal` / `-wal` file sits beside the live db (a
     write is in progress, or a crashed one was never cleaned up).
  2. Check the Pi copy's integrity, and note the live file's size, time
     stamp and checksum.
  3. Copy the live db to `<db>.merging` (the staging copy) and make every
     change there, schema first, then rows.
  4. Check the staging copy's integrity, then ask before writing.
  5. Check the live file still matches what was noted in step 2, so a
     change made meanwhile is never silently overwritten.
  6. Back up the live file as `<db>.bak-<YYYY-MM-DD-HHMM>` (seconds are added
     if that name is taken; an existing backup is never overwritten).
  7. Swap the staging copy in with os.replace, which happens in one step.

Answering no, an error, or Ctrl-C at any point deletes the staging copy and
leaves the live db exactly as it was.

A table that exists only locally — `sample_roi`, written by
desktop/padanalysis/analysis_1.py — has no remote counterpart and this tool
refuses it rather than empty it.

What this does NOT fix: a capture archive was cropped against whatever
`bound` was in force when it was taken, and that rect is recorded in the
archive's own `/meta`.  Syncing `roi` makes the *current* rects agree with
the instrument; it cannot tell you what a past capture's bound was.  Read
geometry for a past archive from the archive.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Callable, Iterator

PROJECT_ROOT = Path(__file__).resolve().parent.parent
LOCAL_DB = PROJECT_ROOT / "src" / "colorimeter.sqlite"
REMOTE = "rpizero3"
REMOTE_DB = "~/pi/Colorimeter/src/colorimeter.sqlite"
#: Where scp puts the throwaway Pi copy.  A RAM drive (tmpfs) on this
#: desktop, which suits a file that is deleted when the run ends.
TEMPDIR = "/home/bill/R"
SCP_TIMEOUT = 60  # seconds — a bare db file, not the captures/ tree

#: Suffix of the staging copy, `<db>.merging`, beside the live db.  It must
#: be on the same filesystem as the live db, or os.replace cannot swap it in
#: as a single step.
STAGING_SUFFIX = ".merging"

#: Files SQLite leaves beside a db while a write is in progress (rollback
#: journal, or write-ahead log and its index).  Either one present means the
#: live db is mid-write, or a crashed writer left it so.
SIDECAR_SUFFIXES = ("-journal", "-wal", "-shm")

#: Matches the command line of a running Colorimeter program (main.py or
#: arbiter.py under any python).  Candidates are then kept only if they run
#: from this project, so another project's main.py doesn't block a merge.
APP_CMD_RE = r"python[0-9.]*\s+.*\b(main|arbiter)\.py\b"

DEFAULT_TABLE = "samples"


class MergeAborted(Exception):
    """The run stopped before writing; the live db is unchanged."""


def fetch_remote_copy(remote: str, remote_db: str, dest: Path) -> None:
    """
    scp the Pi's database into a local scratch file.

    Args:
        remote: ssh host alias.
        remote_db: Path to the database on the remote.
        dest: Where to put the copy.

    Raises:
        subprocess.CalledProcessError: scp failed.
        subprocess.TimeoutExpired: scp took longer than SCP_TIMEOUT.
    """
    print(f">>> Pulling {remote}:{remote_db} -> {dest} ...")
    subprocess.run(["scp", f"{remote}:{remote_db}", str(dest)],
                   check=True, timeout=SCP_TIMEOUT)


def table_columns(con: sqlite3.Connection, table: str) -> list[str]:
    """Column names of `table`, or [] if there is no such table."""
    return [row[1] for row in con.execute(f"PRAGMA table_info({table})")]


def table_names(con: sqlite3.Connection) -> list[str]:
    """Every ordinary table in the database, alphabetically."""
    return [r[0] for r in con.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' "
        "AND name NOT LIKE 'sqlite_%' ORDER BY name")]


# ── Safety: checks, staging copy, backup, swap ─────────────────────────────

def ro_uri(path: Path) -> str:
    """
    A read-only SQLite URI for `path`.

    Path.as_uri() percent-encodes the path, so a name holding `?` or `#`
    can't be mistaken for URI parameters.
    """
    return Path(path).resolve().as_uri() + "?mode=ro"


def running_app_processes(root: Path = PROJECT_ROOT) -> list[str] | None:
    """
    Colorimeter programs running from this project.

    Args:
        root: The project root.  A candidate counts only if its command line
            names this folder or its working folder is inside it.

    Returns:
        One 'pid command' line per program found ([] if none), or None if
        pgrep couldn't be run, so the caller can say it didn't check.
    """
    try:
        out = subprocess.run(["pgrep", "-af", APP_CMD_RE],
                             capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return None
    root_s = str(root)
    found = []
    for line in out.stdout.splitlines():
        pid, _, cmd = line.partition(" ")
        if not pid.isdigit() or int(pid) == os.getpid():
            continue
        try:
            cwd = os.readlink(f"/proc/{pid}/cwd")
        except OSError:
            cwd = ""
        if (root_s in cmd or cwd == root_s
                or cwd.startswith(root_s + os.sep)):
            found.append(line)
    return found


def sidecar_files(db: Path) -> list[Path]:
    """The `-journal` / `-wal` / `-shm` files beside `db` that exist now."""
    return [p for p in (db.with_name(db.name + s) for s in SIDECAR_SUFFIXES)
            if p.exists()]


def fingerprint(path: Path) -> tuple[int, int, str]:
    """
    What the file looks like now: size, change time and contents.

    Returns:
        (size in bytes, modification time in ns, SHA-256 of the contents).
        The checksum catches a rewrite that kept the size and time stamp.
    """
    st = path.stat()
    with open(path, "rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    return st.st_size, st.st_mtime_ns, digest


def integrity_problems(con: sqlite3.Connection) -> list[str]:
    """
    Problems SQLite finds in a database; [] means it is sound.

    Runs `PRAGMA integrity_check` (structure and indexes) and
    `PRAGMA foreign_key_check` (rows pointing at missing parents).

    Raises:
        sqlite3.DatabaseError: The file isn't a SQLite database at all.
    """
    rows = [r[0] for r in con.execute("PRAGMA integrity_check")]
    problems = [] if rows == ["ok"] else rows
    for table, rowid, parent, _ in con.execute("PRAGMA foreign_key_check"):
        problems.append(f"{table} rowid {rowid}: no matching row in {parent}")
    return problems


def open_pi_copy(path: Path) -> sqlite3.Connection:
    """
    Open the Pi's copy read-only, after checking it is a sound database.

    Raises:
        MergeAborted: The file is missing, not a database, or damaged.
    """
    if not path.is_file():
        raise MergeAborted(f"Pi copy not found: {path}")
    con = sqlite3.connect(ro_uri(path), uri=True)
    try:
        problems = integrity_problems(con)
    except sqlite3.DatabaseError as e:
        con.close()
        raise MergeAborted(f"{path} isn't a readable SQLite database: {e}")
    if problems:
        con.close()
        raise MergeAborted(f"the Pi copy {path} failed its integrity check:\n  "
                           + "\n  ".join(problems[:10]))
    return con


def preflight(live: Path) -> None:
    """
    Refuse to start a merge the live db isn't ready for.

    Raises:
        MergeAborted: The db is missing, mid-write, or the program is running.
    """
    if not live.is_file():
        raise MergeAborted(f"local db not found: {live}")
    sidecars = sidecar_files(live)
    if sidecars:
        raise MergeAborted(
            "a write to the local db is in progress or was interrupted ("
            + ", ".join(p.name for p in sidecars) + " exists).  Stop the "
            "program using it; if none is, open the db once with sqlite3 so "
            "it can recover, then run this again.")
    procs = running_app_processes()
    if procs is None:
        print("Warning: couldn't run pgrep to check whether the Colorimeter "
              "program is running.  Make sure it isn't.")
    elif procs:
        raise MergeAborted("the Colorimeter program is running from this "
                           "project; stop it first:\n  " + "\n  ".join(procs))


def staging_path(live: Path) -> Path:
    """Where the staging copy of `live` goes: `<db>.merging` beside it."""
    return live.with_name(live.name + STAGING_SUFFIX)


def remove_staging(staging: Path) -> None:
    """Delete a staging copy and any journal files SQLite left beside it."""
    for p in [staging] + [staging.with_name(staging.name + s)
                          for s in SIDECAR_SUFFIXES]:
        p.unlink(missing_ok=True)


def make_staging(live: Path) -> Path:
    """
    Copy the live db to its staging path, where all changes are made.

    Uses SQLite's backup interface, which copies a consistent snapshot.  A
    staging copy left by an earlier run is deleted first: the live db was
    never touched by it, so nothing is lost.

    Returns:
        The staging path.
    """
    staging = staging_path(live)
    if staging.exists():
        print(f"Note: deleting {staging.name} left by an earlier run "
              f"(the live db was never changed by it).")
    remove_staging(staging)
    src = sqlite3.connect(ro_uri(live), uri=True)
    dst = sqlite3.connect(staging)
    try:
        src.backup(dst)
    finally:
        src.close()
        dst.close()
    shutil.copymode(live, staging)
    return staging


def backup_path(live: Path, now: datetime) -> Path:
    """
    A backup name for `live` that no file has yet.

    `<db>.bak-YYYY-MM-DD-HHMM`; if that's taken (two runs in one minute),
    seconds are added, then a counter.  A backup is never overwritten.
    """
    stem = f"{live.name}.bak-{now:%Y-%m-%d-%H%M}"
    candidates = [stem, f"{stem}{now:%S}"]
    candidates += [f"{stem}{now:%S}-{n}" for n in range(2, 100)]
    for name in candidates:
        path = live.with_name(name)
        if not path.exists():
            return path
    raise MergeAborted(f"no free backup name beside {live}")


def write_backup(live: Path, now: datetime) -> Path:
    """
    Copy `live` to a new backup file, refusing to overwrite any file.

    Returns:
        The backup path.
    """
    dest = backup_path(live, now)
    with open(live, "rb") as src, open(dest, "xb") as dst:
        shutil.copyfileobj(src, dst)
    shutil.copystat(live, dest)
    return dest


def commit_staging(live: Path, staging: Path,
                   before: tuple[int, int, str], *, backup: bool,
                   assume_yes: bool, ask: Callable[[str], str]) -> Path | None:
    """
    Check the staging copy, ask, back up the live db, and swap.

    Args:
        live: The live db.
        staging: The staging copy holding the changes.
        before: fingerprint(live) taken before staging was made.
        backup: Back up the live db first (False only for --no-backup).
        assume_yes: Don't ask (--yes).
        ask: Shows a prompt and returns the answer; `input` normally.

    Returns:
        The backup path, or None if no backup was made.

    Raises:
        MergeAborted: A check failed or the answer wasn't yes.  The live db
            is unchanged.
    """
    con = sqlite3.connect(staging)
    try:
        problems = integrity_problems(con)
    finally:
        con.close()
    if problems:
        raise MergeAborted("the merged copy failed its integrity check:\n  "
                           + "\n  ".join(problems[:10]))
    if not assume_yes:
        try:
            answer = ask(f"Write these changes to {live}? [y/N] ")
        except EOFError:
            answer = ""
        if answer.strip().lower() not in ("y", "yes"):
            raise MergeAborted("not written (answer was not yes)")
    if sidecar_files(live) or fingerprint(live) != before:
        raise MergeAborted("the local db changed while this run was working; "
                           "not overwriting it.  Run again to merge into "
                           "the new state.")
    bak = write_backup(live, datetime.now()) if backup else None
    os.replace(staging, live)
    return bak


@contextlib.contextmanager
def pi_copy(args) -> Iterator[Path]:
    """
    The Pi's database as a local file, for the length of the `with` block.

    With --from-file, that file.  Otherwise a throwaway scp copy in
    TEMPDIR, deleted afterwards.

    Raises:
        MergeAborted: scp failed or timed out.
    """
    if args.from_file:
        path = Path(args.from_file).expanduser().resolve()
        print(f">>> Using the pulled copy {path}")
        yield path
        return
    with tempfile.TemporaryDirectory(dir=TEMPDIR,
                                     prefix="merge_pi_db_") as tmpdir:
        dest = Path(tmpdir) / "pi_colorimeter.sqlite"
        try:
            fetch_remote_copy(args.remote, args.remote_db, dest)
        except subprocess.CalledProcessError as e:
            raise MergeAborted(f"scp from {args.remote} failed: {e}")
        except subprocess.TimeoutExpired:
            raise MergeAborted(f"scp from {args.remote} timed out after "
                               f"{SCP_TIMEOUT}s")
        yield dest


# ── The merge base: each table as the Pi had it at its last merge ──────────

#: The base file is `<db stem>` + this, beside the live db:
#: src/colorimeter.pi-base.sqlite.  Not a RAM-drive file: it must outlive a
#: reboot, or the next merge loses track of which side changed what.
BASE_SUFFIX = ".pi-base.sqlite"

#: Table in the base file recording when each table was saved, and from
#: which Pi copy.
BASE_META = "_merge_base"

#: Why a value differs, from comparing both sides with the base.
SIDE_TEXT = {"pi": "changed on the Pi", "desktop": "changed on the desktop",
             "both": "changed on both sides"}

#: A value the base can't supply: the table, row or column isn't in it.
_ABSENT = object()


def base_path(live: Path) -> Path:
    """Where the merge base for `live` is kept."""
    return live.with_name(live.stem + BASE_SUFFIX)


def open_base(path: Path) -> sqlite3.Connection | None:
    """
    Open the merge base read-only, or None if there is none to use.

    A damaged base is reported and ignored: it only steers suggestions, so
    the merge goes on comparing the two sides alone.
    """
    if not path.is_file():
        print(f"Note: no merge base yet ({path.name}), so which side changed "
              f"a value can't be told; suggestions favor the desktop.  It is "
              f"saved after this merge is written.")
        return None
    con = sqlite3.connect(ro_uri(path), uri=True)
    try:
        ok = con.execute("PRAGMA quick_check").fetchone()[0] == "ok"
    except sqlite3.DatabaseError:
        ok = False
    if not ok:
        con.close()
        print(f"Warning: the merge base {path.name} is damaged and is "
              f"ignored.  Delete it; a new one is saved after this merge.")
        return None
    return con


def base_tables(bcon: sqlite3.Connection | None) -> dict[str, tuple[str, str]]:
    """{table: (source, saved_at)} for every table the base holds."""
    if bcon is None or BASE_META not in table_names(bcon):
        return {}
    return {t: (src, at) for t, src, at in bcon.execute(
        f'SELECT tbl, source, saved_at FROM "{BASE_META}"')}


def base_has(bcon: sqlite3.Connection | None, table: str,
             cols: list[str]) -> bool:
    """True if the base holds `table` with every column in `cols`."""
    if table not in base_tables(bcon):
        return False
    return set(cols) <= set(table_columns(bcon, table))


def same_value(a: object, b: object) -> bool:
    """Equal, counting NULL and blank text as the same (nothing recorded)."""
    return a == b or (is_blank(a) and is_blank(b))


def changed_side(local: object, pi: object, base: object) -> str | None:
    """
    Which side changed a value since the last merge.

    Returns:
        'pi' if the desktop still has the base's value, 'desktop' if the Pi
        does, 'both' if neither does, or None if the base has no value
        (`_ABSENT`) to tell by.
    """
    if base is _ABSENT:
        return None
    if same_value(local, base):
        return "pi"
    if same_value(pi, base):
        return "desktop"
    return "both"


def save_base(path: Path, rcon: sqlite3.Connection, tables: list[str],
              source: str) -> None:
    """
    Record `tables` as the Pi has them now, after a completed merge.

    Each table is copied whole (rowids kept) from the Pi copy into a staging
    copy of the base, which is then swapped in, so a failure leaves the old
    base as it was.  Tables not named keep their earlier base.  Failing
    here never undoes the merge: it is reported, and the next merge just
    has less to go on.
    """
    if not tables:
        return
    tmp = path.with_name(path.name + STAGING_SUFFIX)
    remove_staging(tmp)
    try:
        dst = sqlite3.connect(tmp, isolation_level=None)
        try:
            if path.is_file():
                src = sqlite3.connect(ro_uri(path), uri=True)
                try:
                    src.backup(dst)
                finally:
                    src.close()
            dst.execute(f'CREATE TABLE IF NOT EXISTS "{BASE_META}" ('
                        f'tbl TEXT PRIMARY KEY, source TEXT, saved_at TEXT)')
            now = datetime.now().isoformat(timespec="seconds")
            dst.execute("BEGIN")
            for t in tables:
                sql = rcon.execute("SELECT sql FROM sqlite_master WHERE "
                                   "type = 'table' AND name = ?",
                                   (t,)).fetchone()[0]
                dst.execute(f'DROP TABLE IF EXISTS "{t}"')
                dst.execute(sql)
                copy_whole_table(rcon, dst, t)
                dst.execute(f'INSERT OR REPLACE INTO "{BASE_META}" '
                            f'VALUES (?, ?, ?)', (t, source, now))
            dst.execute("COMMIT")
        finally:
            dst.close()
        os.replace(tmp, path)
    except (sqlite3.Error, OSError, TypeError) as e:
        remove_staging(tmp)
        print(f"Warning: couldn't save the merge base {path.name} ({e}).  "
              f"The merge itself is written.")
        return
    print(f"    saved the merge base for {', '.join(tables)} in {path.name}")


# ── Asking the user ────────────────────────────────────────────────────────

#: Answer offered in every step's choices that stops the whole run.
QUIT = "q"

#: Unrecognized answers allowed in a row before the run stops, so input
#: from a file or a stuck caller can't loop forever.
MAX_BAD_ANSWERS = 10


class SkipStep(Exception):
    """The user chose to skip the current step; undo what it did so far."""


@dataclass(frozen=True)
class StepResult:
    """
    How one table's step ended.

    Attributes:
        written: Rows written (0 for a dry run).
        settled: True if every difference was decided (applied, kept, or
            there was nothing to do), so the merge base may record this
            table as merged.  False if it was skipped or SQLite refused it.
    """
    written: int
    settled: bool


SKIPPED = StepResult(0, False)


def choose(ask: Callable[[str], str], question: str,
           options: list[tuple[str, str]], default: str) -> str:
    """
    Ask until one of `options` is typed; Enter picks `default`.

    Args:
        ask: Shows a prompt and returns the answer; `input` normally.
        question: The line shown above the choices.
        options: (key, label) pairs, e.g. [("y", "yes"), ("q", "quit")].
        default: The key Enter stands for.

    Returns:
        The chosen key.  QUIT is never returned: it raises instead.

    Raises:
        MergeAborted: The answer was QUIT, or input ended.
    """
    keys = [k for k, _ in options]
    menu = "  ".join(f"[{k}] {label}" for k, label in options)
    for _ in range(MAX_BAD_ANSWERS):
        try:
            answer = ask(f"{question}\n    {menu}  (Enter = {default}): ")
        except EOFError:
            raise MergeAborted("input ended before an answer was given")
        answer = answer.strip() or default
        if answer == QUIT:
            raise MergeAborted("quit at your request")
        if answer in keys:
            return answer
        print(f"    Please type one of: {', '.join(keys)}")
    raise MergeAborted(f"no valid answer after {MAX_BAD_ANSWERS} tries")


# ── Schema comparison (tables, columns, indexes, triggers, views) ──────────

def normalize_sql(sql: str | None) -> str:
    """SQL with runs of white space collapsed, for comparing definitions."""
    return " ".join((sql or "").split())


def table_sql(con: sqlite3.Connection, table: str) -> str:
    """The CREATE TABLE statement SQLite stored for `table`."""
    return con.execute("SELECT sql FROM sqlite_master WHERE type = 'table' "
                       "AND name = ?", (table,)).fetchone()[0]


def schema_objects(con: sqlite3.Connection) -> dict[str, tuple[str, str, str]]:
    """
    Indexes, triggers and views that have SQL of their own.

    Indexes SQLite makes for UNIQUE or PRIMARY KEY constraints have no SQL;
    they come with their table, so they are left out here.

    Returns:
        {name: (type, table it belongs to, CREATE statement)}.
    """
    return {name: (kind, tbl, sql) for name, kind, tbl, sql in con.execute(
        "SELECT name, type, tbl_name, sql FROM sqlite_master "
        "WHERE type IN ('index', 'trigger', 'view') AND sql IS NOT NULL")}


def column_info(con: sqlite3.Connection,
                table: str) -> dict[str, tuple[str, int, str | None, int]]:
    """
    {column: (declared type, NOT NULL flag, default SQL, primary-key
    position)} for `table`, in column order.
    """
    return {r[1]: (r[2], r[3], r[4], r[5])
            for r in con.execute(f'PRAGMA table_info("{table}")')}


def split_table_definition(create_sql: str) -> list[str]:
    """
    The comma-separated parts of a CREATE TABLE statement's body.

    Each part is one column definition or one table constraint, with
    comments removed and white space collapsed.  Quoted text and nested
    parentheses (CHECK, DEFAULT expressions, type sizes) are kept whole, so
    a comma inside them or inside a comment doesn't split a part.

    Args:
        create_sql: The statement as sqlite_master stores it.

    Returns:
        The parts, in order; [] if there is no parenthesized body.
    """
    sql = create_sql
    parts: list[str] = []
    buf: list[str] = []
    depth = 0
    i, n = 0, len(sql)
    while i < n:
        ch = sql[i]
        if sql.startswith("--", i):                 # comment to end of line
            j = sql.find("\n", i)
            i = n if j < 0 else j
            continue
        if sql.startswith("/*", i):                 # block comment
            j = sql.find("*/", i + 2)
            i = n if j < 0 else j + 2
            buf.append(" ")
            continue
        if ch in "'\"`[":                           # quoted text, kept whole
            close = "]" if ch == "[" else ch
            j = i + 1
            while j < n:
                if sql[j] == close:
                    if close != "]" and sql.startswith(close * 2, j):
                        j += 2                      # doubled quote = escape
                        continue
                    break
                j += 1
            if depth >= 1:
                buf.append(sql[i:j + 1])
            i = j + 1
            continue
        if ch == "(":
            depth += 1
            if depth == 1:
                i += 1
                continue
        elif ch == ")":
            depth -= 1
            if depth == 0:
                parts.append("".join(buf))
                break
        elif ch == "," and depth == 1:
            parts.append("".join(buf))
            buf = []
            i += 1
            continue
        if depth >= 1:
            buf.append(ch)
        i += 1
    return [" ".join(p.split()) for p in parts if p.strip()]


#: First words of a table-constraint part, as opposed to a column definition.
_CONSTRAINT_WORDS = {"constraint", "primary", "unique", "check", "foreign"}


def _first_identifier(part: str) -> str:
    """The leading name of a definition part, with any quotes removed."""
    if part[:1] in "\"`[":
        close = "]" if part[0] == "[" else part[0]
        return part[1:part.find(close, 1)]
    return part.split()[0]


def column_definition(create_sql: str, column: str) -> str | None:
    """
    The full definition of `column` from a CREATE TABLE statement.

    E.g. 'samp_no TEXT UNIQUE NOT NULL COLLATE NOCASE'.  Taken from the
    statement rather than rebuilt from PRAGMA table_info, which drops
    COLLATE, CHECK and REFERENCES clauses.

    Returns:
        The definition, or None if the statement has no such column.
    """
    for part in split_table_definition(create_sql):
        if part.split()[0].lower() in _CONSTRAINT_WORDS:
            continue
        if _first_identifier(part).lower() == column.lower():
            return part
    return None


@dataclass
class SchemaChange:
    """
    Something the Pi's schema has that the desktop's lacks, and how to add it.

    Attributes:
        order: Sorting rank, so tables are made before their columns and
            those before indexes, triggers and views (0, 1, 2).
        description: One line saying what differs.
        action: What applying it does, e.g. 'add the column'.
        statements: SQL run on the staging copy, in order.
        copy_rows_of: A table whose rows are copied from the Pi after the
            statements run (a table that is new to the desktop), or None.
    """
    order: int
    description: str
    action: str
    statements: list[str]
    copy_rows_of: str | None = None


@dataclass
class SchemaDiff:
    """
    How the two schemas differ, within the tables compared.

    Attributes:
        pi_version: The Pi's PRAGMA user_version.
        local_version: The desktop's PRAGMA user_version.
        changes: What the Pi has and the desktop lacks; each can be added.
        notes: Differences reported only (nothing on the desktop is removed
            or redefined to match the Pi).
    """
    pi_version: int
    local_version: int
    changes: list[SchemaChange] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    @property
    def versions_differ(self) -> bool:
        return self.pi_version != self.local_version

    @property
    def empty(self) -> bool:
        return not (self.changes or self.notes or self.versions_differ)


def compare_schemas(rcon: sqlite3.Connection, lcon: sqlite3.Connection,
                    tables: list[str] | None = None) -> SchemaDiff:
    """
    Compare the Pi's schema with the desktop's.

    Read from the databases themselves on every run, so a table, column,
    index, trigger or view added on the Pi later is found without changing
    this script.

    Args:
        rcon: The Pi copy.
        lcon: The desktop db (or its staging copy).
        tables: Compare only these tables and their indexes and triggers;
            None compares everything, views included.

    Returns:
        The differences.
    """
    diff = SchemaDiff(
        rcon.execute("PRAGMA user_version").fetchone()[0],
        lcon.execute("PRAGMA user_version").fetchone()[0])
    r_tables, l_tables = set(table_names(rcon)), set(table_names(lcon))
    r_objs, l_objs = schema_objects(rcon), schema_objects(lcon)
    scope = sorted(r_tables | l_tables) if tables is None else list(tables)

    for t in scope:
        if t in r_tables and t not in l_tables:
            n = rcon.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]
            own = [sql for kind, tbl, sql in r_objs.values()
                   if tbl == t and kind in ("index", "trigger")]
            diff.changes.append(SchemaChange(
                0, f"table `{t}` ({n} rows) is only on the Pi",
                f"create it{' with its indexes/triggers' if own else ''} "
                f"and copy its rows", [table_sql(rcon, t)] + own,
                copy_rows_of=t))
            continue
        if t in l_tables and t not in r_tables:
            diff.notes.append(f"table `{t}` is only on the desktop; "
                              f"left alone")
            continue
        if t not in l_tables:
            diff.notes.append(f"no table `{t}` in either database")
            continue

        r_cols, l_cols = column_info(rcon, t), column_info(lcon, t)
        r_sql = table_sql(rcon, t)
        for c, info in r_cols.items():
            if c in l_cols:
                if info != l_cols[c]:
                    diff.notes.append(
                        f"column `{t}.{c}` is declared differently: Pi "
                        f"{_describe_column(info)}, desktop "
                        f"{_describe_column(l_cols[c])}")
                continue
            definition = (column_definition(r_sql, c)
                          or f'"{c}" {info[0]}'.strip())
            diff.changes.append(SchemaChange(
                1, f"column `{t}.{c}` is only on the Pi: {definition}",
                "add the column",
                [f'ALTER TABLE "{t}" ADD COLUMN {definition}']))
        for c in l_cols:
            if c not in r_cols:
                diff.notes.append(
                    f"column `{t}.{c}` is only on the desktop; kept, and "
                    f"rows that come from the Pi leave it empty")

    for name in sorted(set(r_objs) | set(l_objs)):
        kind, tbl, sql = r_objs.get(name) or l_objs[name]
        in_scope = (tables is None if kind == "view"
                    else tables is None or tbl in tables)
        if not in_scope:
            continue
        if name in r_objs and name not in l_objs:
            if tbl in r_tables and tbl not in l_tables:
                continue                    # made with its new table
            diff.changes.append(SchemaChange(
                2, f"{kind} `{name}` is only on the Pi", f"create the {kind}",
                [sql]))
        elif name in l_objs and name not in r_objs:
            diff.notes.append(f"{kind} `{name}` is only on the desktop; kept")
        elif normalize_sql(r_objs[name][2]) != normalize_sql(l_objs[name][2]):
            diff.notes.append(f"{kind} `{name}` is defined differently on "
                              f"the Pi; the desktop's is kept")

    diff.changes.sort(key=lambda ch: ch.order)
    return diff


def _describe_column(info: tuple[str, int, str | None, int]) -> str:
    """'TEXT NOT NULL DEFAULT 0 (primary key)'-style text for column_info."""
    decl, notnull, default, pk = info
    return " ".join(filter(None, [
        decl or "(no type)", "NOT NULL" if notnull else "",
        f"DEFAULT {default}" if default is not None else "",
        "(primary key)" if pk else ""]))


def copy_whole_table(rcon: sqlite3.Connection, lcon: sqlite3.Connection,
                     table: str) -> int:
    """
    Copy every row of a table just created on the desktop from the Pi.

    Rowids are kept, since other tables may point at them.  A WITHOUT ROWID
    table has none to keep.

    Returns:
        The number of rows copied.
    """
    cols = [f'"{c}"' for c in column_info(rcon, table)]
    try:
        rcon.execute(f'SELECT rowid FROM "{table}" LIMIT 0')
        has_rowid = '"rowid"' not in [c.lower() for c in cols]
    except sqlite3.OperationalError:
        has_rowid = False
    names = (["rowid"] if has_rowid else []) + cols
    rows = rcon.execute(
        f'SELECT {", ".join(names)} FROM "{table}"').fetchall()
    lcon.executemany(
        f'INSERT INTO "{table}" ({", ".join(names)}) VALUES '
        f'({", ".join("?" for _ in names)})', rows)
    return len(rows)


def print_schema_diff(diff: SchemaDiff) -> None:
    """Show the differences, changes first, without asking anything."""
    print(f">>> Schema: Pi user_version {diff.pi_version}, desktop "
          f"{diff.local_version}")
    if diff.empty:
        print("  the schemas match")
        return
    if diff.versions_differ:
        print("  WARNING: the schema versions differ.  The app on one side "
              "has migrations the other lacks.")
    for ch in diff.changes:
        print(f"  + {ch.description}  -> {ch.action}")
    for note in diff.notes:
        print(f"  note: {note}")


def run_schema_step(diff: SchemaDiff, rcon: sqlite3.Connection,
                    lcon: sqlite3.Connection, ask: Callable[[str], str],
                    dry_run: bool) -> int:
    """
    Show the schema differences and add what the user accepts.

    Everything happens inside one savepoint on the staging copy, so
    skipping the step undoes the changes it already made.  Each change has
    its own inner savepoint, so one that SQLite refuses (e.g. a column
    whose constraints ALTER TABLE can't add) is reported and skipped
    without spoiling the rest.

    Args:
        diff: From compare_schemas.
        rcon: The Pi copy (rows for new tables come from it).
        lcon: The staging copy, opened with isolation_level=None.
        ask: Shows a prompt and returns the answer.
        dry_run: Only show the differences.

    Returns:
        How many changes were applied (and kept).

    Raises:
        MergeAborted: The user quit.
    """
    print_schema_diff(diff)
    if dry_run:
        if diff.changes:
            print("  (dry run: no schema changes made)")
        return 0
    if diff.versions_differ:
        choose(ask, "  Continue even though the schema versions differ?",
               [("c", "continue"), (QUIT, "quit, write nothing")], QUIT)
    if not diff.changes:
        return 0

    how = choose(ask, f"  Schema: {len(diff.changes)} change(s) listed "
                      f"above with '+'.",
                 [("a", "apply all"), ("r", "review one by one"),
                  ("s", "skip this step"), (QUIT, "quit, write nothing")],
                 "a")
    if how == "s":
        print("  schema step skipped")
        return 0

    applied = 0
    lcon.execute("SAVEPOINT schema_step")
    try:
        for ch in diff.changes:
            if how == "r":
                answer = choose(
                    ask, f"  {ch.description}\n  {ch.action}?",
                    [("y", "yes"), ("n", "no"), ("s", "skip this step"),
                     (QUIT, "quit, write nothing")], "y")
                if answer == "s":
                    raise SkipStep
                if answer == "n":
                    print("    left out")
                    continue
            lcon.execute("SAVEPOINT schema_change")
            try:
                for stmt in ch.statements:
                    lcon.execute(stmt)
                copied = (copy_whole_table(rcon, lcon, ch.copy_rows_of)
                          if ch.copy_rows_of else None)
            except sqlite3.Error as e:
                lcon.execute("ROLLBACK TO schema_change")
                lcon.execute("RELEASE schema_change")
                print(f"    couldn't {ch.action} ({e}); left out")
                continue
            lcon.execute("RELEASE schema_change")
            applied += 1
            print(f"    done: {ch.action}"
                  + (f" ({copied} rows)" if copied is not None else ""))
        lcon.execute("RELEASE schema_step")
    except SkipStep:
        lcon.execute("ROLLBACK TO schema_step")
        lcon.execute("RELEASE schema_step")
        print("  schema step skipped; nothing from it kept")
        return 0
    except BaseException:
        if lcon.in_transaction:
            lcon.execute("ROLLBACK")
        raise
    return applied


def shared_columns(rcon, lcon, table) -> tuple:
    """
    The columns both databases have, and what each has that the other lacks.

    Args:
        rcon: Read-only connection to the remote copy.
        lcon: Connection to the local db.
        table: Table name.

    Returns:
        (shared, remote_only, local_only), all lists of column names, with
        `rowid` excluded from all three -- it is handled separately because
        mirroring has to preserve it and keyed merging must not.

    Raises:
        MergeAborted: Either database has no such table.
    """
    rcols = table_columns(rcon, table)
    lcols = table_columns(lcon, table)
    if not rcols:
        raise MergeAborted(f"the Pi's db has no `{table}` table")
    if not lcols:
        raise MergeAborted(f"the local db has no `{table}` table")
    shared = [c for c in rcols if c in lcols and c != "rowid"]
    return (shared,
            [c for c in rcols if c not in lcols and c != "rowid"],
            [c for c in lcols if c not in rcols and c != "rowid"])


def do_mirror(rcon, lcon, table, cols, dry_run) -> None:
    """
    Replace the whole local table with the remote's, rowids preserved.

    Delete-then-insert inside one transaction rather than a row-by-row
    replace: `config` carries a partial unique index (`ux_config_one_active`,
    over `active = 1`) that a row-by-row pass can transiently violate, and
    an emptied table cannot violate anything.

    Args:
        rcon: Read-only connection to the remote copy.
        lcon: Connection to the local db.
        table: Table name.
        cols: Columns to copy.
        dry_run: Report and change nothing.

    Raises:
        sqlite3.Error: The write failed; the transaction is rolled back.
    """
    n_pi = rcon.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
    before = lcon.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
    print(f"  {table}: local has {before} row(s), remote has {n_pi}")
    if dry_run:
        print(f"  would replace all {before} local row(s) with the remote's "
              f"{n_pi} (dry run)")
        return
    try:
        lcon.execute("BEGIN")
        replace_table(rcon, lcon, table, cols)
        lcon.commit()
    except sqlite3.Error:
        lcon.rollback()
        raise
    print(f"  replaced {before} local row(s) with {n_pi} from the Pi")


def replace_table(rcon: sqlite3.Connection, lcon: sqlite3.Connection,
                  table: str, cols: list[str]) -> int:
    """
    Empty the local table and fill it with the Pi's rows, rowids kept.

    Opens no transaction of its own, so it can run inside a step's
    savepoint.  Delete-then-insert rather than row by row: a partial unique
    index (one `active` row per name) can't be violated by an empty table.

    Returns:
        Rows written.
    """
    names = ["rowid"] + [f'"{c}"' for c in cols]
    rows = rcon.execute(
        f'SELECT {", ".join(names)} FROM "{table}"').fetchall()
    lcon.execute(f'DELETE FROM "{table}"')
    lcon.executemany(
        f'INSERT INTO "{table}" ({", ".join(names)}) VALUES '
        f'({", ".join("?" for _ in names)})', rows)
    return len(rows)


# ── What kind of table: found from the schema ──────────────────────────────

@dataclass(frozen=True)
class NaturalKey:
    """
    A table's natural key: the columns of a UNIQUE constraint or index.

    Attributes:
        columns: The key columns, in index order.
        collations: Each column's collation in that index ('BINARY',
            'NOCASE' or 'RTRIM'), which decides when two values are the
            same key: `samp_no` is NOCASE, so 'c1056' matches 'C1056'.
    """
    columns: tuple[str, ...]
    collations: tuple[str, ...]

    def label(self) -> str:
        return " + ".join(self.columns)


def natural_keys(con: sqlite3.Connection, table: str) -> list[NaturalKey]:
    """
    Every natural key `table` has, fewest columns first.

    A key is a UNIQUE constraint, UNIQUE index or non-integer PRIMARY KEY on
    plain columns.  Left out: partial indexes (unique only among some rows),
    expression indexes, and any index that includes `active`, which makes
    rows unique per version rather than naming a record.  An INTEGER
    PRIMARY KEY is the rowid itself, which differs between the databases,
    so it is never a natural key (SQLite makes no index for it).
    """
    keys = []
    for _, name, unique, _, partial in con.execute(
            f'PRAGMA index_list("{table}")'):
        if not unique or partial:
            continue
        info = [r for r in con.execute(f'PRAGMA index_xinfo("{name}")')
                if r[5]]                        # key columns only
        cols = tuple(r[2] for r in info)
        if None in cols or "active" in (c.lower() for c in cols):
            continue
        keys.append(NaturalKey(cols, tuple((r[4] or "BINARY").upper()
                                           for r in info)))
    return sorted(set(keys), key=lambda k: (len(k.columns), k.columns))


def shared_natural_key(rcon: sqlite3.Connection, lcon: sqlite3.Connection,
                       table: str) -> NaturalKey | None:
    """
    The desktop's simplest natural key that the Pi's table also has.

    The desktop's version is returned because its collation is the one that
    decides whether an insert there collides.
    """
    pi_cols = {k.columns for k in natural_keys(rcon, table)}
    for key in natural_keys(lcon, table):
        if key.columns in pi_cols:
            return key
    return None


@dataclass(frozen=True)
class FlagRule:
    """
    A flag that marks one row per group, from a partial UNIQUE index.

    `CREATE UNIQUE INDEX ux_config_one_active ON config (role, name)
    WHERE active = 1` gives FlagRule('active', ('role', 'name')): within
    each (role, name), at most one row has active = 1.
    """
    flag: str
    group: tuple[str, ...]


@dataclass(frozen=True)
class SettingsSpec:
    """
    How a settings table is laid out.

    Attributes:
        identity: The natural key naming one row: the group columns plus
            the value, e.g. (role, name, value) for config.
        rules: Its flags, each with the group it is unique within.
    """
    identity: NaturalKey
    rules: tuple[FlagRule, ...]

    @property
    def flags(self) -> list[str]:
        return [r.flag for r in self.rules]


#: A partial index's WHERE clause that marks a flag column: `WHERE active = 1`.
_FLAG_WHERE = re.compile(r"\bWHERE\s+[\"`\[]?(\w+)[\"`\]]?\s*=\s*1\s*$",
                         re.I | re.S)


def settings_spec(rcon: sqlite3.Connection, lcon: sqlite3.Connection,
                  table: str) -> SettingsSpec | None:
    """
    The table's settings layout, or None if it isn't a settings table.

    A settings table has (1) one or more partial UNIQUE indexes of the form
    `ON t (group columns) WHERE flag = 1`, and (2) a natural key both
    databases share that contains every group column and no flag, which
    names each row.  config is one: rows (role, name, value), flags
    `active` and `isdefault`, one of each per (role, name).
    """
    rules = []
    for _, name, unique, _, partial in lcon.execute(
            f'PRAGMA index_list("{table}")'):
        if not (unique and partial):
            continue
        sql = lcon.execute("SELECT sql FROM sqlite_master WHERE name = ?",
                           (name,)).fetchone()[0] or ""
        m = _FLAG_WHERE.search(sql)
        cols = tuple(r[2] for r in lcon.execute(
            f'PRAGMA index_xinfo("{name}")') if r[5])
        if m and None not in cols:
            rules.append(FlagRule(m.group(1), cols))
    if not rules:
        return None
    flags = {r.flag.lower() for r in rules}
    groups = {c for r in rules for c in r.group}
    pi_keys = {k.columns for k in natural_keys(rcon, table)}
    for key in natural_keys(lcon, table):
        if (key.columns in pi_keys and groups <= set(key.columns)
                and not flags & {c.lower() for c in key.columns}):
            return SettingsSpec(key, tuple(rules))
    return None


def table_kind(rcon: sqlite3.Connection, lcon: sqlite3.Connection,
               table: str) -> tuple[str, NaturalKey | SettingsSpec | None]:
    """
    Decide how a table's rows are merged, from its schema.

    Returns:
        (kind, layout).  Kinds:
          'settings'  — rows named by a natural key, with flags that mark
                        one row per group (config: the active and default
                        value of each setting).  layout: SettingsSpec.
          'keyed'     — rows named by a natural key (samples, treatments).
                        layout: NaturalKey.
          'versioned' — an `active` column and no natural key (roi,
                        exposure, layermodels); rows matched by rowid, which
                        other tables point at.  layout: None.
          'log'       — none of those (exposure_log, data): rows matched
                        by content; the Pi's new ones are appended.
                        layout: None.
    """
    spec = settings_spec(rcon, lcon, table)
    if spec is not None:
        return "settings", spec
    key = shared_natural_key(rcon, lcon, table)
    if key is not None:
        return "keyed", key
    if "active" in (c.lower() for c in table_columns(lcon, table)):
        return "versioned", None
    return "log", None


# ── Keyed tables: compare field by field ───────────────────────────────────

def fold(value: object, collation: str) -> object:
    """
    A value as `collation` compares it, for matching keys in Python.

    NOCASE folds ASCII letters only, as SQLite's does; RTRIM ignores
    trailing spaces.
    """
    if not isinstance(value, str):
        return value
    if collation == "NOCASE":
        return value.translate(_ASCII_LOWER)
    if collation == "RTRIM":
        return value.rstrip(" ")
    return value


#: str.translate table folding A–Z to a–z and nothing else.
_ASCII_LOWER = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ",
                             "abcdefghijklmnopqrstuvwxyz")


def is_blank(value: object) -> bool:
    """NULL, or text that is empty or only spaces: nothing recorded."""
    return value is None or (isinstance(value, str) and not value.strip())


def show(value: object) -> str:
    """A value as shown in a conflict: '(empty)' for NULL or blank text."""
    if is_blank(value):
        return "(empty)" if value is None else "(blank)"
    text = str(value)
    return text if len(text) <= 200 else text[:197] + "..."


@dataclass
class FieldDiff:
    """
    One field that differs between a desktop row and the Pi's row.

    Attributes:
        label: The row's key as shown, e.g. 'C1045'.
        where: The local row's key values, for its UPDATE.
        column: The field.
        local: The desktop's value.
        pi: The Pi's value.
        suggest: 'p' (take the Pi's) or 'l' (keep the desktop's): the
            side that changed it since the last merge, if the merge base
            tells; otherwise the side that has a value when the other is
            blank, otherwise the desktop, so a real conflict changes
            nothing unless chosen.
        choice: What will be done; starts as `suggest`.
        side: Who changed it since the last merge ('pi', 'desktop' or
            'both'), or None if the base can't tell.
    """
    label: str
    where: tuple
    column: str
    local: object
    pi: object
    suggest: str
    choice: str = ""
    side: str | None = None

    def __post_init__(self):
        self.choice = self.choice or self.suggest

    @property
    def blank_side(self) -> bool:
        """True if one side is blank, so there is no real disagreement."""
        return is_blank(self.local) or is_blank(self.pi)

    @property
    def heading(self) -> str:
        """'C1045 test_equip', plus who changed it when that is known."""
        why = f"  ({SIDE_TEXT[self.side]})" if self.side else ""
        return f"{self.label} {self.column}{why}"


def to_ask(diffs: list[FieldDiff]) -> list[FieldDiff]:
    """
    The differences that need a decision: all but those only the desktop
    changed since the last merge.  Those are the desktop's own edits, not
    conflicts; they are kept without asking (--no-base to review them).
    """
    return [d for d in diffs if d.side != "desktop"]


def print_kept(diffs: list[FieldDiff]) -> None:
    """One line naming the differences kept because only the desktop
    changed them."""
    kept = [f"{d.label} {d.column}" for d in diffs if d.side == "desktop"]
    if kept:
        print(f"  {len(kept)} value(s) changed only on the desktop since the "
              f"last merge, kept: " + "; ".join(kept[:20])
              + (" ..." if len(kept) > 20 else ""))


def suggestion(local: object, side: str | None) -> str:
    """
    'p' or 'l' for a differing value: the side that changed it, if known;
    otherwise the Pi's only when the desktop has nothing recorded.
    """
    if side == "pi":
        return "p"
    if side == "desktop":
        return "l"
    return "p" if is_blank(local) else "l"


@dataclass
class KeyedPlan:
    """
    What merging one keyed table would do.

    Attributes:
        table: The table.
        key: Its natural key.
        cols: Columns both databases have (copied and compared).
        local_only_cols: Desktop-only columns: new rows leave them empty.
        inserts: Pi rows whose key the desktop lacks, as {column: value}.
        diffs: Fields that differ on rows both have.
        same: Rows both have with every shared field equal.
        local_only: Labels of desktop rows the Pi lacks (kept).
        missing: Requested keys the Pi doesn't have.
        readds: Pi rows the desktop deleted since the last merge (the base
            has them).  Not added back unless chosen.
        gone_on_pi: Labels of desktop rows the Pi deleted since the last
            merge (kept: nothing is ever deleted on the desktop).
        has_base: The merge base holds this table.
    """
    table: str
    key: NaturalKey
    cols: list[str]
    local_only_cols: list[str]
    inserts: list[dict] = field(default_factory=list)
    diffs: list[FieldDiff] = field(default_factory=list)
    same: int = 0
    local_only: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    readds: list[dict] = field(default_factory=list)
    gone_on_pi: list[str] = field(default_factory=list)
    has_base: bool = False

    def label(self, row: dict) -> str:
        """The row's key as shown: 'C1045', or 'capture / bus_margin / 1.3'."""
        return " / ".join(str(row[c]) for c in self.key.columns)

    def all_applied(self, added: int, updated: int) -> bool:
        """True if apply_keyed wrote every insert and chosen update."""
        chosen = {d.where for d in self.diffs if d.choice == "p"}
        return added == len(self.inserts) and updated == len(chosen)


def plan_keyed(rcon: sqlite3.Connection, lcon: sqlite3.Connection,
               table: str, key: NaturalKey, cols: list[str],
               local_only_cols: list[str], wanted: list[str],
               bcon: sqlite3.Connection | None = None,
               hold_back_readds: bool = True) -> KeyedPlan:
    """
    Compare a keyed table row by row and field by field.  Changes nothing.

    Args:
        rcon: The Pi copy.
        lcon: The desktop db (or staging copy).
        table: The table.
        key: Its natural key (from shared_natural_key).
        cols: Columns both databases have.
        local_only_cols: Columns only the desktop has.
        wanted: Key values to merge (single-column keys only); [] = all.
        bcon: The merge base, or None.  With it, each differing field
            says which side changed it, and Pi rows the desktop deleted
            since the last merge are held back.
        hold_back_readds: False to add such rows anyway (a settings table,
            whose rows are history a flag may point at).

    Returns:
        The plan.
    """
    plan = KeyedPlan(table, key, cols, local_only_cols)
    names = list(dict.fromkeys(list(key.columns) + cols))
    select = (f'SELECT {", ".join(f"{chr(34)}{c}{chr(34)}" for c in names)} '
              f'FROM "{table}" ORDER BY '
              + ", ".join(f'"{c}"' for c in key.columns))

    def keyed(rows, row_dicts=False):
        out = {}
        for r in rows:
            row = r if row_dicts else dict(zip(names, r))
            out[tuple(fold(row[c], coll) for c, coll
                      in zip(key.columns, key.collations))] = row
        return out

    pi_rows = keyed(rcon.execute(select))
    local_rows = keyed(lcon.execute(select))
    base_rows = {}
    if base_has(bcon, table, list(key.columns)):
        plan.has_base = True
        have = set(table_columns(bcon, table))
        bnames = [c for c in names if c in have]
        base_rows = keyed((dict(zip(bnames, r)) for r in bcon.execute(
            f'SELECT {quote_list(bnames)} FROM "{table}"')), row_dicts=True)
    if wanted:
        coll = key.collations[0]
        want = {(fold(w, coll),): w for w in wanted}
        plan.missing = [w for k, w in want.items() if k not in pi_rows]
        pi_rows = {k: v for k, v in pi_rows.items() if k in want}
    else:
        for k, row in local_rows.items():
            if k not in pi_rows:
                (plan.gone_on_pi if k in base_rows
                 else plan.local_only).append(plan.label(row))

    for k, prow in pi_rows.items():
        lrow = local_rows.get(k)
        brow = base_rows.get(k)
        if lrow is None:
            if brow is not None and hold_back_readds:
                plan.readds.append(prow)
            else:
                plan.inserts.append(prow)
            continue
        row_diffs = []
        for c in cols:
            if c in key.columns or same_value(lrow[c], prow[c]):
                continue                    # NULL vs '': nothing either way
            side = changed_side(lrow[c], prow[c],
                                brow.get(c, _ABSENT) if brow else _ABSENT)
            row_diffs.append(FieldDiff(
                plan.label(lrow), tuple(lrow[c2] for c2 in key.columns),
                c, lrow[c], prow[c], suggestion(lrow[c], side), side=side))
        if row_diffs:
            plan.diffs.extend(row_diffs)
        else:
            plan.same += 1
    return plan


#: Most differences listed before the step's question; 'r' shows them all.
LIST_LIMIT = 40


def print_keyed_plan(plan: KeyedPlan) -> None:
    """Show what merging the table would do."""
    rows_differing = len({d.where for d in plan.diffs})
    asked = to_ask(plan.diffs)
    real = [d for d in asked if not d.blank_side]
    print(f">>> {plan.table} (rows matched on {plan.key.label()}): "
          f"{len(plan.inserts)} to add, {plan.same} the same, "
          f"{rows_differing} differing")
    if plan.inserts:
        labels = [plan.label(r) for r in plan.inserts]
        if len(plan.key.columns) == 1:
            print("  add: " + ", ".join(labels))
        else:                               # values may hold commas
            print("  add:")
            for lab in labels:
                print(f"    {lab}")
        if plan.local_only_cols:
            print(f"  note: the added rows have no "
                  f"{', '.join(plan.local_only_cols)} (desktop-only); "
                  f"fill it in afterwards if it matters")
    if asked:
        print(f"  {len(asked)} differing field(s), {len(real)} with a "
              f"value on both sides.  '->' marks the suggestion:")
        print_diffs(asked)
    print_kept(plan.diffs)
    sep = ", " if len(plan.key.columns) == 1 else "; "

    def listed(labels):
        return sep.join(labels[:20]) + (" ..." if len(labels) > 20 else "")

    if plan.local_only:
        print(f"  {len(plan.local_only)} row(s) only on the desktop, kept: "
              + listed(plan.local_only))
    if plan.gone_on_pi:
        print(f"  {len(plan.gone_on_pi)} row(s) the Pi deleted since the "
              f"last merge, kept on the desktop: " + listed(plan.gone_on_pi))
    if plan.readds:
        print(f"  {len(plan.readds)} row(s) the desktop deleted since the "
              f"last merge, not added back unless chosen: "
              + listed([plan.label(r) for r in plan.readds]))
    for w in plan.missing:
        print(f"  {w}: not on the Pi")


def print_diffs(diffs: list[FieldDiff]) -> None:
    """List differences, '->' marking each suggestion, LIST_LIMIT at most."""
    for d in diffs[:LIST_LIMIT]:
        mark_l, mark_p = ("->", "  ") if d.suggest == "l" else ("  ", "->")
        print(f"    {d.heading}\n"
              f"      {mark_l} desktop: {show(d.local)}\n"
              f"      {mark_p} Pi:      {show(d.pi)}")
    if len(diffs) > LIST_LIMIT:
        print(f"    ... and {len(diffs) - LIST_LIMIT} more (choose 'r' to "
              f"see them all)")


def review_diffs(diffs: list[FieldDiff], ask: Callable[[str], str]) -> None:
    """
    Ask about each difference; sets each one's `choice`.

    'P' / 'L' settle every remaining difference of this table at once.

    Raises:
        SkipStep: The user chose to skip the table.
        MergeAborted: The user quit.
    """
    rest = None
    for d in diffs:
        if rest:
            d.choice = rest
            continue
        answer = choose(
            ask,
            f"  {d.heading}\n"
            f"      desktop: {show(d.local)}\n"
            f"      Pi:      {show(d.pi)}",
            [("p", "Pi"), ("l", "desktop"), ("P", "Pi for all the rest"),
             ("L", "desktop for all the rest"), ("s", "skip this table"),
             (QUIT, "quit, write nothing")], d.suggest)
        if answer == "s":
            raise SkipStep
        if answer in ("P", "L"):
            rest = answer.lower()
            d.choice = rest
        else:
            d.choice = answer


def apply_keyed(plan: KeyedPlan, lcon: sqlite3.Connection,
                extra: dict[str, object] | None = None) -> tuple[int, int]:
    """
    Insert the new rows and write the fields chosen from the Pi.

    Each row is applied inside its own savepoint, so a row SQLite refuses
    (say it collides on another UNIQUE key) is reported and left out
    without losing the others.

    Args:
        plan: From plan_keyed.
        lcon: The staging copy.
        extra: {column: value} set on every inserted row, for columns not in
            plan.cols (a settings table's flags start at 0).

    Returns:
        (rows added, rows updated).
    """
    added = updated = 0
    extra = extra or {}
    names = plan.cols + list(extra)
    quoted = ", ".join(f'"{c}"' for c in names)
    for row in plan.inserts:
        try:
            lcon.execute("SAVEPOINT keyed_row")
            lcon.execute(
                f'INSERT INTO "{plan.table}" ({quoted}) VALUES '
                f'({", ".join("?" for _ in names)})',
                tuple(row[c] for c in plan.cols) + tuple(extra.values()))
            lcon.execute("RELEASE keyed_row")
            added += 1
        except sqlite3.Error as e:
            lcon.execute("ROLLBACK TO keyed_row")
            lcon.execute("RELEASE keyed_row")
            print(f"    couldn't add {plan.label(row)} ({e}); left out")

    by_row: dict[tuple, list[FieldDiff]] = {}
    for d in plan.diffs:
        if d.choice == "p":
            by_row.setdefault(d.where, []).append(d)
    where = " AND ".join(f'"{c}" = ?' for c in plan.key.columns)
    for key_values, fields in by_row.items():
        try:
            lcon.execute("SAVEPOINT keyed_row")
            lcon.execute(
                f'UPDATE "{plan.table}" SET '
                + ", ".join(f'"{d.column}" = ?' for d in fields)
                + f" WHERE {where}",
                tuple(d.pi for d in fields) + key_values)
            lcon.execute("RELEASE keyed_row")
            updated += 1
        except sqlite3.Error as e:
            lcon.execute("ROLLBACK TO keyed_row")
            lcon.execute("RELEASE keyed_row")
            print(f"    couldn't update {fields[0].label} ({e}); left out")
    return added, updated


def run_keyed_step(plan: KeyedPlan, lcon: sqlite3.Connection,
                   ask: Callable[[str], str], dry_run: bool) -> StepResult:
    """
    Show the plan for one keyed table, ask, and apply what is chosen.

    Choices: apply the suggestions, review each difference, add back the
    rows the desktop deleted (when there are any), skip the table, or quit.
    The whole table is applied inside one savepoint.

    Raises:
        MergeAborted: The user quit.
    """
    print_keyed_plan(plan)
    asked = to_ask(plan.diffs)
    if not (plan.inserts or asked or plan.readds):
        print("  nothing to do")
        return StepResult(0, True)
    if dry_run:
        print("  (dry run: nothing changed)")
        return StepResult(0, False)
    options = [("a", "apply the suggestions" if asked or plan.readds
                else "add the rows")]
    if asked:
        options.append(("r", "review each difference"))
    if plan.readds:
        options.append(("b", "apply them and add back the deleted rows"))
    options += [("s", "skip this table"), (QUIT, "quit, write nothing")]
    how = choose(ask, f"  {plan.table}:", options, "a")
    try:
        if how == "s":
            raise SkipStep
        if how == "r":
            review_diffs(asked, ask)
    except SkipStep:
        print(f"  {plan.table} skipped")
        return SKIPPED
    if how == "b":
        plan.inserts += plan.readds

    lcon.execute("SAVEPOINT keyed_step")
    try:
        added, updated = apply_keyed(plan, lcon)
        lcon.execute("RELEASE keyed_step")
    except BaseException:
        if lcon.in_transaction:
            lcon.execute("ROLLBACK")
        raise
    taken = sum(d.choice == "p" for d in plan.diffs)
    print(f"  {plan.table}: {added} row(s) added, {updated} updated "
          f"({taken} field(s) taken from the Pi, "
          f"{len(plan.diffs) - taken} kept from the desktop)")
    return StepResult(added + updated, plan.all_applied(added, updated))


# ── Settings tables (config): rows plus one active value per setting ───────

@dataclass
class FlagDiff(FieldDiff):
    """
    A setting whose flagged row differs: e.g. the active value of
    capture.bus_margin is 1.1 on the desktop and 1.3 on the Pi.

    `local` and `pi` hold the flagged row's value as shown ('(none)' if no
    row carries the flag); `where` holds the group's values.

    Attributes:
        pi_identity: The identity-key values of the Pi's flagged row, or
            None if no row carries the flag on the Pi.
        rule: The flag and the group it is unique within.
    """
    pi_identity: tuple | None = None
    rule: FlagRule | None = None


def plan_flags(rcon: sqlite3.Connection, lcon: sqlite3.Connection,
               table: str, spec: SettingsSpec,
               bcon: sqlite3.Connection | None = None) -> list[FlagDiff]:
    """
    Compare, setting by setting, which row each flag marks.

    Groups are matched with the identity key's collations (config's role
    and name ignore case).

    Args:
        bcon: The merge base, or None.  With it, each difference says
            which side moved the flag since the last merge.

    Returns:
        One FlagDiff per (setting, flag) that differs and that the Pi
        flags, sorted by setting.  Suggestion: the side that moved the
        flag, if the base tells; otherwise the Pi's if the desktop flags no
        row, else the desktop's.  A setting flagged only on the desktop is
        not a difference: there is nothing to take from the Pi, and
        offering "Pi" would only clear the desktop's flag.
    """
    key = spec.identity
    coll = dict(zip(key.columns, key.collations))
    value_cols = list(key.columns)
    diffs = []
    for rule in spec.rules:
        shown_cols = [c for c in value_cols if c not in rule.group]
        selected = ", ".join(f'"{c}"' for c in rule.group + key.columns)
        sel = f'SELECT {selected} FROM "{table}" WHERE "{rule.flag}" = 1'

        def flagged(con):
            out = {}
            for r in con.execute(sel):
                g, ident = r[:len(rule.group)], r[len(rule.group):]
                out[tuple(fold(v, coll[c]) for c, v in zip(rule.group, g))] = (
                    g, ident)
            return out

        pi, local = flagged(rcon), flagged(lcon)
        has_base = base_has(bcon, table,
                            list(rule.group) + list(key.columns) + [rule.flag])
        base = flagged(bcon) if has_base else {}

        def value(side):
            return side and tuple(fold(v, coll[c]) for c, v
                                  in zip(value_cols, side[1]))

        for gkey in sorted(set(pi) | set(local), key=str):
            p, l = pi.get(gkey), local.get(gkey)
            p_val, l_val = value(p), value(l)
            if p_val == l_val or p is None:
                continue
            group_vals = (p or l)[0]
            side = None
            if has_base:
                b_val = value(base.get(gkey))
                side = ("pi" if l_val == b_val else
                        "desktop" if p_val == b_val else "both")

            def shown(side):
                if side is None:
                    return "(none)"
                ident = dict(zip(value_cols, side[1]))
                return ", ".join(str(ident[c]) for c in shown_cols)

            diffs.append(FlagDiff(
                ".".join(str(v) for v in group_vals), tuple(group_vals),
                f"[{rule.flag}]", shown(l), shown(p),
                suggestion(l, side), side=side,
                pi_identity=p[1], rule=rule))
    diffs.sort(key=lambda d: (d.label.lower(), d.column))
    return diffs


def print_flag_diffs(diffs: list[FlagDiff]) -> None:
    """List the settings whose flagged row differs."""
    if not diffs:
        return
    asked = to_ask(diffs)
    if asked:
        print(f"  {len(asked)} setting flag(s) differ.  '->' marks the "
              f"suggestion:")
        print_diffs(asked)
    print_kept(diffs)


def apply_flags(table: str, spec: SettingsSpec, diffs: list[FlagDiff],
                lcon: sqlite3.Connection) -> int:
    """
    Move each flag chosen from the Pi onto the Pi's row.

    Clears the flag across the whole group first, then sets it on the one
    row, so the one-per-group index is never broken, even for a moment.
    Rows the Pi flagged were inserted before this runs.

    Returns:
        Settings changed.
    """
    done = 0
    ident_where = " AND ".join(f'"{c}" = ?' for c in spec.identity.columns)
    for d in diffs:
        if d.choice != "p":
            continue
        rule = d.rule
        group_where = " AND ".join(f'"{c}" = ?' for c in rule.group)
        lcon.execute(f'UPDATE "{table}" SET "{rule.flag}" = 0 '
                     f'WHERE {group_where}', d.where)
        if d.pi_identity is not None:
            cur = lcon.execute(f'UPDATE "{table}" SET "{rule.flag}" = 1 '
                               f'WHERE {ident_where}', d.pi_identity)
            if cur.rowcount != 1:
                raise sqlite3.IntegrityError(
                    f"{d.label}: the Pi's row for {rule.flag} isn't on the "
                    f"desktop (was it left out?)")
        done += 1
    return done


def run_settings_step(plan: KeyedPlan, flag_diffs: list[FlagDiff],
                      spec: SettingsSpec, lcon: sqlite3.Connection,
                      ask: Callable[[str], str], dry_run: bool) -> StepResult:
    """
    Merge a settings table: add the Pi's rows, then settle each flag.

    The Pi's rows the desktop lacks (other values, kept as history) are
    added with every flag 0; fields that differ on rows both have are asked
    about as in a keyed table; then, setting by setting, which row each
    flag marks.  All-or-nothing: if anything fails, the table is left as
    it was.  Rows the desktop deleted since the last merge are added back
    as history too (plan_keyed with hold_back_readds=False), since a flag
    may point at one.

    Raises:
        MergeAborted: The user quit.
    """
    print_keyed_plan(plan)
    print_flag_diffs(flag_diffs)
    diffs = to_ask(plan.diffs + flag_diffs)
    if not (plan.inserts or diffs):
        print("  nothing to do")
        return StepResult(0, True)
    if dry_run:
        print("  (dry run: nothing changed)")
        return StepResult(0, False)
    options = [("a", "apply the suggestions" if diffs else "add the rows")]
    if diffs:
        options.append(("r", "review each difference"))
    options += [("s", "skip this table"), (QUIT, "quit, write nothing")]
    how = choose(ask, f"  {plan.table}:", options, "a")
    try:
        if how == "s":
            raise SkipStep
        if how == "r":
            review_diffs(diffs, ask)
    except SkipStep:
        print(f"  {plan.table} skipped")
        return SKIPPED

    lcon.execute("SAVEPOINT settings_step")
    try:
        added, updated = apply_keyed(plan, lcon,
                                     extra={f: 0 for f in spec.flags})
        moved = apply_flags(plan.table, spec, flag_diffs, lcon)
        lcon.execute("RELEASE settings_step")
    except sqlite3.Error as e:
        lcon.execute("ROLLBACK TO settings_step")
        lcon.execute("RELEASE settings_step")
        print(f"  couldn't merge {plan.table} ({e}); it is left as it was")
        return SKIPPED
    except BaseException:
        if lcon.in_transaction:
            lcon.execute("ROLLBACK")
        raise
    taken = sum(d.choice == "p" for d in flag_diffs)
    print(f"  {plan.table}: {added} row(s) added, {updated} updated, "
          f"{moved} setting flag(s) taken from the Pi, "
          f"{len(flag_diffs) - taken} kept from the desktop")
    return StepResult(added + updated + moved,
                      plan.all_applied(added, updated))


# ── Versioned tables (roi, exposure, layermodels): matched by rowid ────────

@dataclass
class VersionedPlan:
    """
    How a versioned table differs, row number by row number.

    These tables only ever gain rows (a new version retires the old one by
    clearing its `active`), and other tables point at their rowids
    (layermodels.roisamp -> roi.rowid), so rows are matched by rowid and
    rowids are never changed.

    Attributes:
        table: The table.
        cols: Columns both databases have.
        flag: The `active` column's name, or None.
        pi_only: Pi rows whose rowid the desktop lacks, rowid first.
        local_only: Rowids only the desktop has.
        collisions: Rowids both have with different contents: both sides
            added a row under the same number, or one side edited it.
        flag_diffs: (rowid, desktop's active, Pi's active) for rows that
            are otherwise the same.
        same: Rows equal in every shared column.
        has_base: The merge base holds this table with these columns.
        sides: {rowid: 'pi' / 'desktop' / 'both'} for flag_diffs and
            collisions the base has a row for: who changed the row since
            the last merge.
        pi_rows: {rowid: the Pi's row} for collisions, to take the Pi's.
        readds: Rowids the desktop deleted since the last merge (the base
            and the Pi have them); not added back.
        gone_on_pi: Rowids the Pi deleted since the last merge (kept).
    """
    table: str
    cols: list[str]
    flag: str | None
    pi_only: list[tuple] = field(default_factory=list)
    local_only: list[int] = field(default_factory=list)
    collisions: list[int] = field(default_factory=list)
    flag_diffs: list[tuple[int, object, object]] = field(default_factory=list)
    same: int = 0
    has_base: bool = False
    sides: dict[int, str] = field(default_factory=dict)
    pi_rows: dict[int, tuple] = field(default_factory=dict)
    readds: list[int] = field(default_factory=list)
    gone_on_pi: list[int] = field(default_factory=list)

    def changed_by(self, side: str) -> list[int]:
        """Rowids in flag_diffs or collisions that `side` changed."""
        return [r for r in [f[0] for f in self.flag_diffs] + self.collisions
                if self.sides.get(r) == side]

    @property
    def open_collisions(self) -> list[int]:
        """Collisions the base can't put down to one side."""
        return [r for r in self.collisions
                if self.sides.get(r) not in ("pi", "desktop")]

    @property
    def situation(self) -> str:
        """
        'same', 'pi_ahead' (only the Pi changed the table), 'desktop_ahead'
        (only the desktop did), 'both_ahead' (each changed different rows,
        which the merge base shows), 'flags_only' (no new rows, some
        `active` flags differ, who changed them unknown) or 'diverged'
        (both added rows under the same rowids).
        """
        if self.open_collisions or (self.pi_only and self.local_only
                                    and not self.has_base):
            return "diverged"
        pi = bool(self.pi_only or self.changed_by("pi"))
        desktop = bool(self.local_only or self.changed_by("desktop"))
        if pi and desktop:
            return "both_ahead"
        if pi:
            return "pi_ahead"
        if desktop:
            return "desktop_ahead"
        if self.flag_diffs:
            return "flags_only"
        return "same"


def plan_versioned(rcon: sqlite3.Connection, lcon: sqlite3.Connection,
                   table: str, cols: list[str],
                   bcon: sqlite3.Connection | None = None) -> VersionedPlan:
    """
    Compare a versioned table rowid by rowid.  Changes nothing.

    Args:
        bcon: The merge base, or None.  With it, rows changed on only one
            side are told apart from rows both sides added.
    """
    flag = next((c for c in cols if c.lower() == "active"), None)
    plan = VersionedPlan(table, cols, flag)
    names = ["rowid"] + [f'"{c}"' for c in cols]
    sel = f'SELECT {", ".join(names)} FROM "{table}" ORDER BY rowid'
    pi = {r[0]: r for r in rcon.execute(sel)}
    local = {r[0]: r for r in lcon.execute(sel)}
    base = {}
    if base_has(bcon, table, cols):
        plan.has_base = True
        base = {r[0]: r for r in bcon.execute(sel)}
    fi = cols.index(flag) + 1 if flag else None
    for rowid, prow in pi.items():
        lrow, brow = local.get(rowid), base.get(rowid)
        if lrow is None:
            if brow is None:
                plan.pi_only.append(prow)
            else:
                plan.readds.append(rowid)
            continue
        if lrow == prow:
            plan.same += 1
            continue
        if fi and lrow[:fi] + lrow[fi + 1:] == prow[:fi] + prow[fi + 1:]:
            plan.flag_diffs.append((rowid, lrow[fi], prow[fi]))
        else:
            plan.collisions.append(rowid)
            plan.pi_rows[rowid] = prow
        if brow is not None:
            plan.sides[rowid] = ("pi" if brow == lrow else
                                 "desktop" if brow == prow else "both")
    for rowid in local:
        if rowid not in pi:
            (plan.gone_on_pi if rowid in base
             else plan.local_only).append(rowid)
    return plan


def rowid_ranges(rowids: list[int]) -> str:
    """'41-80, 85' style text for a list of rowids."""
    out, ids = [], sorted(rowids)
    i = 0
    while i < len(ids):
        j = i
        while j + 1 < len(ids) and ids[j + 1] == ids[j] + 1:
            j += 1
        out.append(str(ids[i]) if i == j else f"{ids[i]}-{ids[j]}")
        i = j + 1
    return ", ".join(out)


def print_versioned_plan(plan: VersionedPlan) -> None:
    """Show how the table differs and what that suggests."""
    print(f">>> {plan.table} (versioned; rows matched by rowid): "
          f"{plan.same} the same")
    if plan.pi_only:
        print(f"  {len(plan.pi_only)} row(s) only on the Pi: rowids "
              f"{rowid_ranges([r[0] for r in plan.pi_only])}")
    if plan.local_only:
        print(f"  {len(plan.local_only)} row(s) only on the desktop: rowids "
              f"{rowid_ranges(plan.local_only)}")
    if plan.collisions:
        print(f"  {len(plan.collisions)} rowid(s) hold different rows on the "
              f"two sides: {rowid_ranges(plan.collisions)}")
    if plan.flag_diffs:
        on_pi = [r for r, l, p in plan.flag_diffs if p]
        off_pi = [r for r, l, p in plan.flag_diffs if not p]
        print(f"  {len(plan.flag_diffs)} row(s) differ only in "
              f"{plan.flag}: in force on the Pi but not the desktop: "
              f"{rowid_ranges(on_pi) or 'none'}; in force on the desktop "
              f"but not the Pi: {rowid_ranges(off_pi) or 'none'}")
    for side in ("pi", "desktop", "both"):
        rows = plan.changed_by(side)
        if rows:
            print(f"    {SIDE_TEXT[side]} since the last merge: rowids "
                  f"{rowid_ranges(rows)}")
    if plan.gone_on_pi:
        print(f"  {len(plan.gone_on_pi)} row(s) the Pi deleted since the last "
              f"merge, kept on the desktop: rowids "
              f"{rowid_ranges(plan.gone_on_pi)}")
    if plan.readds:
        print(f"  {len(plan.readds)} row(s) the desktop deleted since the "
              f"last merge, not added back: rowids "
              f"{rowid_ranges(plan.readds)}")
    note = {
        "same": "  nothing to do",
        "pi_ahead": ("  Only the Pi changed this table since the last "
                     "merge" if plan.has_base else
                     "  The Pi added rows the desktop lacks")
                    + "; suggestion: take its new rows and flags.",
        "desktop_ahead": ("  Only the desktop changed this table since the "
                          "last merge" if plan.has_base else
                          "  The desktop added rows the Pi lacks")
                         + "; suggestion: keep the desktop's.  Push it to "
                           "the Pi (pushdb.sh) when it should be used there.",
        "both_ahead": "  Each side changed different rows; suggestion: take "
                      "the Pi's changes and keep the desktop's.",
        "flags_only": f"  Only {plan.flag} flags differ, and which side "
                      f"changed them can't be told; suggestion: keep the "
                      f"desktop's.",
        "diverged": "  Both sides added rows.  Rowids can't be renumbered "
                    "(other tables point at them), so one side's version "
                    "of the table must win; suggestion: keep the "
                    "desktop's.",
    }[plan.situation]
    print(note)


def take_pi_rows(plan: VersionedPlan, lcon: sqlite3.Connection,
                 rowids: set[int]) -> int:
    """
    Add the Pi's new rows with their rowids, and take the Pi's version of
    the differing rows in `rowids` (flags, or whole rows).

    Flags are cleared before rows are added and set after, so a unique
    index over active rows is never broken partway.

    Returns:
        Rows written.
    """
    done = 0
    flag_set = f'UPDATE "{plan.table}" SET "{plan.flag}" = ? WHERE rowid = ?'
    for rowid, _, pi_flag in plan.flag_diffs:
        if rowid in rowids and not pi_flag:
            lcon.execute(flag_set, (pi_flag, rowid))
            done += 1
    for rowid in plan.collisions:
        if rowid in rowids:
            lcon.execute(
                f'UPDATE "{plan.table}" SET '
                + ", ".join(f'"{c}" = ?' for c in plan.cols)
                + " WHERE rowid = ?", plan.pi_rows[rowid][1:] + (rowid,))
            done += 1
    names = ["rowid"] + [f'"{c}"' for c in plan.cols]
    lcon.executemany(
        f'INSERT INTO "{plan.table}" ({", ".join(names)}) VALUES '
        f'({", ".join("?" for _ in names)})', plan.pi_only)
    done += len(plan.pi_only)
    for rowid, _, pi_flag in plan.flag_diffs:
        if rowid in rowids and pi_flag:
            lcon.execute(flag_set, (pi_flag, rowid))
            done += 1
    return done


def run_versioned_step(plan: VersionedPlan, rcon: sqlite3.Connection,
                       lcon: sqlite3.Connection, ask: Callable[[str], str],
                       dry_run: bool) -> StepResult:
    """
    Show how a versioned table differs and do what the user picks.

    Choices depend on the situation (see VersionedPlan.situation):
      pi_ahead       take the Pi's changes / skip
      desktop_ahead  keep the desktop's / replace with the Pi's table
                     (with a merge base: kept without asking, since the
                     Pi changed nothing)
      both_ahead     take the Pi's changes, keep the desktop's / keep the
                     desktop's as it is / replace with the Pi's table
      flags_only     keep the desktop's flags / take the Pi's
      diverged       keep the desktop's / replace with the Pi's table
    and always quit.  Replacing lists the desktop rows it would drop.
    All-or-nothing per table.

    Raises:
        MergeAborted: The user quit.
    """
    print_versioned_plan(plan)
    situation = plan.situation
    if situation == "same":
        return StepResult(0, True)
    if situation == "desktop_ahead" and plan.has_base:
        # The desktop's own changes, with nothing new from the Pi: no
        # question to ask.  --mode mirror still takes the Pi's table.
        print(f"  {plan.table}: desktop's kept")
        return StepResult(0, True)
    if dry_run:
        print("  (dry run: nothing changed)")
        return StepResult(0, False)
    dropped = plan.local_only + plan.collisions
    replace_label = (f"replace with the Pi's table (drops desktop rowids "
                     f"{rowid_ranges(dropped)})" if dropped
                     else "replace with the Pi's table")
    options, default = {
        "pi_ahead": ([("a", "take the Pi's new rows and flags"),
                      ("s", "skip this table")], "a"),
        "desktop_ahead": ([("k", "keep the desktop's"),
                           ("m", replace_label)], "k"),
        "both_ahead": ([("a", "take the Pi's changes, keep the desktop's"),
                        ("k", "keep the desktop's as it is"),
                        ("m", replace_label)], "a"),
        "flags_only": ([("k", "keep the desktop's flags"),
                        ("p", "take the Pi's flags")], "k"),
        "diverged": ([("k", "keep the desktop's"),
                      ("m", replace_label)], "k"),
    }[situation]
    how = choose(ask, f"  {plan.table}:",
                 options + [(QUIT, "quit, write nothing")], default)
    if how == "s":
        print(f"  {plan.table} skipped")
        return SKIPPED
    if how == "k":
        print(f"  {plan.table}: desktop's kept")
        return StepResult(0, True)

    # Rows whose Pi version is taken: those only the Pi changed, plus, when
    # the Pi alone moved on (or only flags differ and 'p' was chosen),
    # flags the base can't attribute.
    taken = set(plan.changed_by("pi"))
    if situation in ("pi_ahead", "flags_only"):
        taken |= {r for r, _, _ in plan.flag_diffs
                  if plan.sides.get(r) not in ("pi", "desktop")}
    lcon.execute("SAVEPOINT versioned_step")
    try:
        if how == "m":
            done = replace_table(rcon, lcon, plan.table, plan.cols)
        else:
            done = take_pi_rows(plan, lcon, taken)
        lcon.execute("RELEASE versioned_step")
    except sqlite3.Error as e:
        lcon.execute("ROLLBACK TO versioned_step")
        lcon.execute("RELEASE versioned_step")
        print(f"  couldn't change {plan.table} ({e}); it is left as it was")
        return SKIPPED
    except BaseException:
        if lcon.in_transaction:
            lcon.execute("ROLLBACK")
        raise
    print(f"  {plan.table}: "
          + ("replaced with the Pi's table" if how == "m"
             else f"{len(plan.pi_only)} row(s) added, {len(taken)} row(s) "
                  f"taken from the Pi"))
    return StepResult(done, True)


# ── Log tables (exposure_log, data): append what the desktop lacks ─────────

def quote_list(cols: list[str]) -> str:
    """Column names quoted and comma-separated, for SQL."""
    return ", ".join(f'"{c}"' for c in cols)


def rowid_alias(con: sqlite3.Connection, table: str) -> str | None:
    """
    The column that is the rowid under another name, if any.

    A single-column INTEGER PRIMARY KEY is the rowid itself.  Its values
    differ between the databases like rowids do, so it must not be compared
    or copied when rows are matched by content or by a natural key.
    `rowid` itself is excluded from the shared columns already.
    """
    pk = [(r[1], (r[2] or "").upper()) for r in con.execute(
        f'PRAGMA table_info("{table}")') if r[5]]
    if len(pk) == 1 and pk[0][1] == "INTEGER":
        return pk[0][0]
    return None


@dataclass
class LogPlan:
    """
    How a log table differs, row content by row content.

    Rows are matched on every shared column except the rowid, counting
    repeats, so a log that legitimately holds two identical rows keeps both.

    Attributes:
        table: The table.
        cols: The columns compared and copied (rowid alias left out).
        appends: Pi rows the desktop lacks, in the Pi's order.
        same: Rows both have.
        local_only: Desktop rows the Pi lacks (kept when appending).
        n_local: Rows on the desktop now.
        readds: Pi rows the desktop deleted since the last merge (the base
            has them); not appended again.
        has_base: The merge base holds this table with these columns.
    """
    table: str
    cols: list[str]
    appends: list[tuple] = field(default_factory=list)
    same: int = 0
    local_only: int = 0
    n_local: int = 0
    readds: int = 0
    has_base: bool = False


def plan_log(rcon: sqlite3.Connection, lcon: sqlite3.Connection,
             table: str, cols: list[str],
             bcon: sqlite3.Connection | None = None) -> LogPlan:
    """
    Compare a log table by row content.  Changes nothing.

    Args:
        bcon: The merge base, or None.  With it, Pi rows that were already
            there at the last merge but are gone from the desktop count as
            deleted on the desktop, and are not appended again.
    """
    plan = LogPlan(table, cols)
    if not cols:
        return plan
    sel = f'SELECT {quote_list(cols)} FROM "{table}"'
    try:
        pi_rows = rcon.execute(sel + " ORDER BY rowid").fetchall()
    except sqlite3.OperationalError:          # WITHOUT ROWID: no order
        pi_rows = rcon.execute(sel).fetchall()
    local = Counter(lcon.execute(sel))
    plan.n_local = sum(local.values())
    base = Counter()
    if base_has(bcon, table, cols):
        plan.has_base = True
        base = Counter(bcon.execute(sel))
    unmatched = Counter(local)
    for row in pi_rows:
        if unmatched[row] > 0:
            unmatched[row] -= 1
            plan.same += 1
            if base[row] > 0:
                base[row] -= 1
        elif base[row] > 0:
            base[row] -= 1
            plan.readds += 1
        else:
            plan.appends.append(row)
    plan.local_only = sum(unmatched.values())
    return plan


def run_log_step(plan: LogPlan, rcon: sqlite3.Connection,
                 lcon: sqlite3.Connection, all_cols: list[str],
                 ask: Callable[[str], str], dry_run: bool) -> StepResult:
    """
    Show how a log table differs and append (or replace) as chosen.

    Choices: append the Pi's new rows after the desktop's (new rowids),
    replace the table with the Pi's (dropping the desktop-only rows), skip,
    or quit.  All-or-nothing per table.

    Args:
        plan: From plan_log.
        rcon: The Pi copy (for replacing).
        lcon: The staging copy.
        all_cols: Every shared column, rowid alias included (for replacing,
            which keeps the Pi's rowids).
        ask: Shows a prompt and returns the answer.
        dry_run: Show, change nothing.

    Raises:
        MergeAborted: The user quit.
    """
    print(f">>> {plan.table} (log; rows matched by content): {plan.same} "
          f"the same, {len(plan.appends)} only on the Pi, "
          f"{plan.local_only} only on the desktop")
    if plan.readds:
        print(f"  {plan.readds} Pi row(s) the desktop deleted since the last "
              f"merge, not appended again")
    if not plan.appends:
        print("  nothing to do")
        return StepResult(0, True)
    print(f"  suggestion: append the Pi's {len(plan.appends)} row(s) after "
          f"the desktop's {plan.n_local}"
          + (f", keeping the desktop's {plan.local_only} of its own"
             if plan.local_only else ""))
    if dry_run:
        print("  (dry run: nothing changed)")
        return StepResult(0, False)
    replace = ("replace with the Pi's table"
               + (f" (drops the desktop's {plan.local_only} row(s) of its "
                  f"own)" if plan.local_only else ""))
    how = choose(ask, f"  {plan.table}:",
                 [("a", "append the Pi's rows"), ("m", replace),
                  ("s", "skip this table"), (QUIT, "quit, write nothing")],
                 "a")
    if how == "s":
        print(f"  {plan.table} skipped")
        return SKIPPED

    lcon.execute("SAVEPOINT log_step")
    try:
        if how == "m":
            done = replace_table(rcon, lcon, plan.table, all_cols)
        else:
            lcon.executemany(
                f'INSERT INTO "{plan.table}" ({quote_list(plan.cols)}) '
                f'VALUES ({", ".join("?" for _ in plan.cols)})',
                plan.appends)
            done = len(plan.appends)
        lcon.execute("RELEASE log_step")
    except sqlite3.Error as e:
        lcon.execute("ROLLBACK TO log_step")
        lcon.execute("RELEASE log_step")
        print(f"  couldn't change {plan.table} ({e}); it is left as it was")
        return SKIPPED
    except BaseException:
        if lcon.in_transaction:
            lcon.execute("ROLLBACK")
        raise
    print(f"  {plan.table}: "
          + ("replaced with the Pi's table" if how == "m"
             else f"{done} row(s) appended"))
    return StepResult(done, True)


def merge_table(rcon: sqlite3.Connection, lcon: sqlite3.Connection,
                table: str, cols: list[str], local_only: list[str],
                mode: str | None, keys: list[str],
                ask: Callable[[str], str], dry_run: bool,
                bcon: sqlite3.Connection | None = None) -> StepResult:
    """
    Merge one table, the way its schema calls for unless `mode` overrides.

    Args:
        rcon: The Pi copy.
        lcon: The staging copy (or the live db, read-only, for a dry run).
        table: The table.
        cols: Columns both databases have.
        local_only: Columns only the desktop has.
        mode: 'keyed' or 'mirror' to override; None to follow the schema.
            'mirror' replaces the whole table with the Pi's, unasked.
        keys: Key values to limit a keyed table to; [] for all rows.
        ask: Shows a prompt and returns the answer.
        dry_run: Show, change nothing.
        bcon: The merge base, or None: tells which side changed what.

    Returns:
        Rows written, and whether the table was settled.  A merge limited
        to some keys never counts as settled: the rest of the table wasn't
        compared, so the base must not record it as merged.

    Raises:
        MergeAborted: The user quit, or the request doesn't fit the table.
    """
    kind, layout = table_kind(rcon, lcon, table)
    if mode == "keyed":
        kind = "keyed"
        if not isinstance(layout, NaturalKey):
            layout = shared_natural_key(rcon, lcon, table)
        if layout is None:
            raise MergeAborted(
                f"`{table}` has no natural key (a UNIQUE constraint both "
                f"databases share); use --mode mirror")
    elif mode == "mirror":
        kind = "mirror"
    if keys and kind != "keyed":
        print(f"Note: key values are only used for keyed tables; "
              f"`{table}` is merged whole")
        keys = []
    if keys and len(layout.columns) > 1:
        raise MergeAborted(
            f"`{table}` is matched on {layout.label()}; key values on the "
            f"command line work only for a one-column key")

    # The rowid under another name differs between the databases like the
    # rowid does: never compared or copied, except when mirroring.
    alias = rowid_alias(lcon, table)
    content = [c for c in cols if c != alias]

    if kind == "keyed":
        plan = plan_keyed(rcon, lcon, table, layout, content, local_only,
                          keys, bcon)
        result = run_keyed_step(plan, lcon, ask, dry_run)
        return StepResult(result.written, result.settled and not keys)
    if kind == "settings":
        plain = [c for c in content if c not in layout.flags]
        plan = plan_keyed(rcon, lcon, table, layout.identity, plain,
                          local_only, [], bcon, hold_back_readds=False)
        flag_diffs = plan_flags(rcon, lcon, table, layout, bcon)
        return run_settings_step(plan, flag_diffs, layout, lcon, ask,
                                 dry_run)
    if kind == "versioned":
        plan = plan_versioned(rcon, lcon, table, cols, bcon)
        return run_versioned_step(plan, rcon, lcon, ask, dry_run)
    if kind == "log":
        plan = plan_log(rcon, lcon, table, content, bcon)
        return run_log_step(plan, rcon, lcon, cols, ask, dry_run)
    print(f">>> {table}: mirror" + (" (dry run)" if dry_run else ""))
    before = lcon.total_changes
    do_mirror(rcon, lcon, table, cols, dry_run)
    return StepResult(lcon.total_changes - before, not dry_run)


def list_tables(rcon: sqlite3.Connection, lcon: sqlite3.Connection,
                bcon: sqlite3.Connection | None = None) -> None:
    """
    Print both databases' tables and row counts side by side, with when
    each was last merged (saved in the merge base).
    """
    rt, lt = table_names(rcon), table_names(lcon)
    merged = base_tables(bcon)
    print(f"\n{'table':<16}{'Pi':>8}{'local':>8}  last merged")
    for t in sorted(set(rt) | set(lt)):
        n_r = (rcon.execute(f'SELECT COUNT(*) FROM "{t}"'
                            ).fetchone()[0] if t in rt else "-")
        n_l = (lcon.execute(f'SELECT COUNT(*) FROM "{t}"'
                            ).fetchone()[0] if t in lt else "-")
        when = merged[t][1].replace("T", " ")[:16] if t in merged else "-"
        print(f"{t:<16}{n_r:>8}{n_l:>8}  {when:<16}"
              + ("   (local only)" if t not in rt else "")
              + ("   (Pi only)" if t not in lt else ""))


def parse_args(argv):
    p = argparse.ArgumentParser(
        description="Merge rows from the Pi's database into the local one. "
                    "Changes are made in a staging copy and swapped in only "
                    "after checks and a yes.")
    p.add_argument("keys", nargs="*",
                   help="key values to merge in keyed mode, e.g. C1015 "
                        "(matched with the key's collation; samp_no ignores "
                        "case).  Omit to merge every row.  Not used in "
                        "mirror mode.")
    p.add_argument("--table", default=None,
                   help=f"table to copy (default: {DEFAULT_TABLE})")
    p.add_argument("--all", action="store_true",
                   help="merge every table both databases have, each as its "
                        "schema calls for, and write once at the end")
    p.add_argument("--mode", choices=("keyed", "mirror"), default=None,
                   help="override the mode chosen from the schema (keyed "
                        "if the table has a natural key, else mirror)")
    p.add_argument("--list-tables", action="store_true",
                   help="list both databases' tables and row counts, then "
                        "stop")
    p.add_argument("--from-file", default=None, metavar="PATH",
                   help="use a Pi database already pulled to this desktop "
                        "instead of fetching one with scp")
    p.add_argument("--remote", default=REMOTE,
                   help=f"ssh host alias (default: {REMOTE})")
    p.add_argument("--remote-db", default=REMOTE_DB,
                   help=f"remote db path (default: {REMOTE_DB})")
    p.add_argument("--local-db", default=str(LOCAL_DB), type=Path,
                   help=f"local db path (default: {LOCAL_DB})")
    p.add_argument("--no-backup", action="store_true",
                   help="skip the local backup (not recommended)")
    p.add_argument("--no-base", action="store_true",
                   help=f"neither use nor update the merge base (<db stem>"
                        f"{BASE_SUFFIX}), so suggestions can't tell which "
                        f"side changed a value")
    p.add_argument("--yes", action="store_true",
                   help="take every suggestion and write without asking. "
                        "A schema-version mismatch still stops the run.")
    p.add_argument("--dry-run", action="store_true",
                   help="show what would change without writing")
    args = p.parse_args(argv)
    if args.all:
        clash = [name for name, given in (
            ("--table", args.table), ("--mode", args.mode),
            ("key values", args.keys)) if given]
        if clash:
            p.error(f"--all merges every table whole, each its own way; it "
                    f"can't be combined with {', '.join(clash)}")
    if args.table is None:
        args.table = DEFAULT_TABLE
    return args


def tables_to_merge(rcon: sqlite3.Connection,
                    lcon: sqlite3.Connection) -> list[str]:
    """
    For --all: every table both databases have, alphabetically.  Tables only
    the desktop has (sample_roi) are named and left alone; a table only the
    Pi has was offered in the schema step, and is merged if it was added.
    """
    pi, local = set(table_names(rcon)), table_names(lcon)
    desktop_only = [t for t in local if t not in pi]
    if desktop_only:
        print(f"Note: desktop-only table(s) left alone: "
              f"{', '.join(desktop_only)}")
    return [t for t in local if t in pi]


def merge_one(rcon: sqlite3.Connection, lcon: sqlite3.Connection,
              table: str, args, ask: Callable[[str], str],
              bcon: sqlite3.Connection | None) -> StepResult:
    """Merge one table both databases have, noting Pi columns left out."""
    cols, remote_only, local_only = shared_columns(rcon, lcon, table)
    if remote_only:
        print(f"Note: Pi columns of {table} left out, so not copied: "
              f"{', '.join(remote_only)}")
    return merge_table(rcon, lcon, table, cols, local_only, args.mode,
                       args.keys, ask, args.dry_run, bcon)


def print_all_summary(tables: list[str], settled: list[str],
                      dry_run: bool) -> None:
    """After --all: which tables were left unsettled (skipped or refused)."""
    if dry_run:
        return
    open_ = [t for t in tables if t not in settled]
    print(f">>> All tables: {len(settled)} of {len(tables)} merged"
          + (f"; skipped or refused: {', '.join(open_)}" if open_ else ""))


def source_label(args, pi_path: Path) -> str:
    """Where the Pi copy came from, as recorded in the merge base."""
    if args.from_file:
        return str(pi_path)
    return f"{args.remote}:{args.remote_db}"


def run(args, live: Path, ask: Callable[[str], str]) -> int:
    """
    One merge: check, stage, compare schemas, copy rows, then commit or
    discard.

    Dry runs and --list-tables read the live db read-only and make no
    staging copy.

    Raises:
        MergeAborted: Stopped before writing; the live db is unchanged.
    """
    writing = not (args.dry_run or args.list_tables)
    if writing:
        preflight(live)
    elif not live.is_file():
        raise MergeAborted(f"local db not found: {live}")

    with pi_copy(args) as pi_path:
        rcon = open_pi_copy(pi_path)
        base = base_path(live)
        bcon = None if args.no_base else open_base(base)
        staging = None
        try:
            if writing:
                before = fingerprint(live)
                staging = make_staging(live)
                # Autocommit mode: the steps open and close their own
                # transactions and savepoints, and Python must not slip in
                # an implicit BEGIN of its own.
                lcon = sqlite3.connect(staging, isolation_level=None)
            else:
                lcon = sqlite3.connect(ro_uri(live), uri=True)
            try:
                if args.list_tables:
                    list_tables(rcon, lcon, bcon)
                    print()
                    print_schema_diff(compare_schemas(rcon, lcon))
                    return 0

                schema_applied = run_schema_step(
                    compare_schemas(rcon, lcon,
                                    None if args.all else [args.table]),
                    rcon, lcon, ask, args.dry_run)
                if args.all:
                    tables = tables_to_merge(rcon, lcon)
                elif args.table in table_names(lcon):
                    tables = [args.table]
                elif args.dry_run:
                    print(f"  (dry run: `{args.table}` doesn't exist on "
                          f"the desktop yet, so there are no rows to "
                          f"compare)")
                    return 0
                else:
                    raise MergeAborted(f"the desktop has no `{args.table}` "
                                       f"table (its creation was left out)")

                # The base records a table only once the desktop has taken
                # in (or knowingly declined) everything the Pi had in it.
                settled, written = [], 0
                for table in tables:
                    result = merge_one(rcon, lcon, table, args, ask, bcon)
                    written += result.written
                    if result.settled:
                        settled.append(table)
                if args.all:
                    print_all_summary(tables, settled, args.dry_run)
                # Schema changes are counted separately from rows, so a
                # schema-only merge is still written.
                changes = written + schema_applied
            finally:
                lcon.close()

            if not writing:
                return 0
            if args.keys and not args.no_base:
                print(f"Note: only some keys were merged, so the merge base "
                      f"for {args.table} is left as it was.")
            if bcon is not None:
                bcon.close()
                bcon = None
            if changes == 0:
                print(f"Nothing changed; {live.name} is left as it was.")
            else:
                bak = commit_staging(live, staging, before,
                                     backup=not args.no_backup,
                                     assume_yes=args.yes, ask=ask)
                if bak is not None:
                    print(f"    backed up the previous local db as "
                          f"{bak.name}")
                print(f"Wrote {live}")
            if not args.no_base:
                save_base(base, rcon, settled, source_label(args, pi_path))
            return 0
        finally:
            rcon.close()
            if bcon is not None:
                bcon.close()
            if staging is not None:
                remove_staging(staging)


def main(argv: list[str] | None = None,
         ask: Callable[[str], str] = input) -> int:
    """
    Command-line entry point.

    Args:
        argv: Arguments, without the program name; sys.argv[1:] if None.
        ask: Shows a prompt and returns the answer.  Tests pass a stub.

    Returns:
        Exit status: 0 done, 1 stopped or failed, 130 interrupted.  In every
        non-zero case the live db is unchanged.
    """
    if argv is None:
        argv = sys.argv[1:]
        if not argv:
            # ── IDE run guard ───────────────────────────────────────────
            # No terminal?  Put the run you want here and hit Run/Debug.
            # A dry run, so pressing Run never writes by accident.
            argv = "C1022 C1023 C1024 C1025 --table samples --dry-run".split()
            print(f"(no arguments: using the IDE default {argv})")

    args = parse_args(argv)
    live = Path(args.local_db)

    if args.yes:
        def ask(prompt: str) -> str:
            """Answer Enter (the suggestion) to every question."""
            print(f"{prompt}(--yes: suggestion taken)")
            return ""
    try:
        return run(args, live, ask)
    except MergeAborted as e:
        print(f"Stopped: {e}\n{live.name} was not changed.", file=sys.stderr)
        return 1
    except sqlite3.Error as e:
        print(f"Stopped on a database error: {e}\n{live.name} was not "
              f"changed.", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print(f"\nInterrupted.  {live.name} was not changed.",
              file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
