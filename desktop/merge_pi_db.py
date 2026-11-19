#!/usr/bin/env python3
"""
merge_pi_db.py — merge rows FROM the Pi's database INTO the local one.
------------------------------------------------------------------------------
Usage:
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
src/colorimeter.sqlite here.  Two modes, because the tables are two shapes:

  **upsert** — match rows by a natural key and leave every other local row
    alone.  `samples` is keyed by `samp_no` (UNIQUE COLLATE NOCASE, the rule
    sample_repo.py uses).  This is the mode for a table whose rows are
    independent records.

  **mirror** — replace the whole local table with the remote's, rowids and
    all, in one transaction.  This is the mode for the append-only,
    `active`-versioned tables: `roi`, `exposure`, `layermodels`,
    `colorcard`.  A row-by-row upsert on those leaves stale `active = 1`
    rows behind, so the local table would end up with two rows in force and
    `roi.load_active()` would raise on the duplicate.  Mirroring is also
    what keeps `layermodels.roisamp/roi1/roi2/roibound` pointing at the same
    `roi.rowid` values they meant on the instrument.

Each table has a default mode (see `TABLES`); `--mode` overrides it.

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

Two cautions:

  * `--table config --mode mirror` would overwrite desktop-local settings
    with the instrument's.  It is allowed, and the backup is the safety net,
    but it is not something to do casually.
  * A table that exists only locally — `sample_roi`, written by
    desktop/padanalysis/analysis_1.py — has no remote counterpart and this
    tool will refuse it rather than empty it.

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

#: {table: (default mode, natural key or None)}.  A table not listed here
#: still works; it defaults to mirroring, which is the safe assumption for
#: anything whose rows are versioned rather than independent.
TABLES = {
    "samples": ("upsert", "samp_no"),
    "roi": ("mirror", None),
    "exposure": ("mirror", None),
    "layermodels": ("mirror", None),
    "colorcard": ("mirror", None),
    "config": ("mirror", None),
    "data": ("mirror", None),
}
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


# ── Asking the user ────────────────────────────────────────────────────────

#: Answer offered in every step's choices that stops the whole run.
QUIT = "q"


class SkipStep(Exception):
    """The user chose to skip the current step; undo what it did so far."""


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
    while True:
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
        mirroring has to preserve it and upserting must not.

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
    rows = rcon.execute(
        f"SELECT rowid, {', '.join(cols)} FROM {table}").fetchall()
    before = lcon.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    print(f"  {table}: local has {before} row(s), remote has {len(rows)}")
    if dry_run:
        print(f"  would replace all {before} local row(s) with the remote's "
              f"{len(rows)} (dry run)")
        return
    try:
        lcon.execute("BEGIN")
        lcon.execute(f"DELETE FROM {table}")
        lcon.executemany(
            f"INSERT INTO {table} (rowid, {', '.join(cols)}) VALUES "
            f"({', '.join('?' for _ in range(len(cols) + 1))})", rows)
        lcon.commit()
    except sqlite3.Error:
        lcon.rollback()
        raise
    print(f"  replaced {before} local row(s) with {len(rows)} from the Pi")


def do_upsert(rcon, lcon, table, cols, key, keys, dry_run) -> None:
    """
    Copy rows matched on a natural key, leaving other local rows alone.

    Args:
        rcon: Read-only connection to the remote copy.
        lcon: Connection to the local db.
        table: Table name.
        cols: Columns to copy.
        key: The natural-key column, matched COLLATE NOCASE.
        keys: Key values to copy, or empty for every remote row.
        dry_run: Report and change nothing.

    Raises:
        sqlite3.Error: The write failed; the transaction is rolled back.
    """
    if keys:
        wanted = list(keys)
    else:
        wanted = [r[0] for r in rcon.execute(
            f"SELECT {key} FROM {table} ORDER BY rowid")]
        print(f"  no keys given: copying all {len(wanted)} remote row(s)")

    inserted = updated = missing = 0
    try:
        lcon.execute("BEGIN")
        for k in wanted:
            row = rcon.execute(
                f"SELECT {', '.join(cols)} FROM {table} "
                f"WHERE {key} = ? COLLATE NOCASE", (k,)).fetchone()
            if row is None:
                print(f"  {k}: not found on the Pi")
                missing += 1
                continue
            values = dict(zip(cols, row))
            local = lcon.execute(
                f"SELECT rowid FROM {table} WHERE {key} = ? COLLATE NOCASE",
                (k,)).fetchone()
            action = "update" if local else "insert"
            print(f"  {values[key]}: {action}"
                  + (" (dry run)" if dry_run else ""))
            if dry_run:
                continue
            if local is None:
                lcon.execute(
                    f"INSERT INTO {table} ({', '.join(cols)}) VALUES "
                    f"({', '.join('?' for _ in cols)})",
                    tuple(values[c] for c in cols))
                inserted += 1
            else:
                upd = [c for c in cols if c != key]
                lcon.execute(
                    f"UPDATE {table} SET "
                    f"{', '.join(f'{c} = ?' for c in upd)} WHERE rowid = ?",
                    tuple(values[c] for c in upd) + (local[0],))
                updated += 1
        lcon.commit() if not dry_run else lcon.rollback()
    except sqlite3.Error:
        lcon.rollback()
        raise
    print(f"Done: {inserted} inserted, {updated} updated, "
          f"{missing} not found on the Pi.")

def list_tables(rcon: sqlite3.Connection, lcon: sqlite3.Connection) -> None:
    """Print both databases' tables and row counts side by side."""
    rt, lt = table_names(rcon), table_names(lcon)
    print(f"\n{'table':<16}{'Pi':>8}{'local':>8}")
    for t in sorted(set(rt) | set(lt)):
        n_r = (rcon.execute(f"SELECT COUNT(*) FROM {t}"
                            ).fetchone()[0] if t in rt else "-")
        n_l = (lcon.execute(f"SELECT COUNT(*) FROM {t}"
                            ).fetchone()[0] if t in lt else "-")
        print(f"{t:<16}{n_r:>8}{n_l:>8}"
              + ("   (local only)" if t not in rt else "")
              + ("   (Pi only)" if t not in lt else ""))


def parse_args(argv):
    p = argparse.ArgumentParser(
        description="Merge rows from the Pi's database into the local one. "
                    "Changes are made in a staging copy and swapped in only "
                    "after checks and a yes.")
    p.add_argument("keys", nargs="*",
                   help="natural keys to copy in upsert mode, e.g. C1015 "
                        "(case-insensitive).  Ignored in mirror mode; omit "
                        "in upsert mode to copy every remote row.")
    p.add_argument("--table", default=DEFAULT_TABLE,
                   help=f"table to copy (default: {DEFAULT_TABLE})")
    p.add_argument("--mode", choices=("upsert", "mirror"), default=None,
                   help="override the table's default mode; see TABLES")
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
    p.add_argument("--yes", action="store_true",
                   help="write without asking at the end")
    p.add_argument("--dry-run", action="store_true",
                   help="show what would change without writing")
    return p.parse_args(argv)


def run(args, live: Path, mode: str, key: str | None,
        ask: Callable[[str], str]) -> int:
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
                    list_tables(rcon, lcon)
                    print()
                    print_schema_diff(compare_schemas(rcon, lcon))
                    return 0

                schema_applied = run_schema_step(
                    compare_schemas(rcon, lcon, [args.table]), rcon, lcon,
                    ask, args.dry_run)
                if args.table not in table_names(lcon):
                    if args.dry_run:
                        print(f"  (dry run: `{args.table}` doesn't exist on "
                              f"the desktop yet, so there are no rows to "
                              f"compare)")
                        return 0
                    raise MergeAborted(f"the desktop has no `{args.table}` "
                                       f"table (its creation was left out)")

                cols, remote_only, _ = shared_columns(
                    rcon, lcon, args.table)
                if remote_only:
                    print(f"Note: Pi columns left out, so not copied: "
                          f"{', '.join(remote_only)}")

                print(f">>> {args.table}: {mode}"
                      + (f" on {key}" if mode == "upsert" else "")
                      + (" (dry run)" if args.dry_run else ""))
                if mode == "mirror":
                    do_mirror(rcon, lcon, args.table, cols, args.dry_run)
                else:
                    do_upsert(rcon, lcon, args.table, cols, key, args.keys,
                              args.dry_run)
                # total_changes counts rows only; schema changes are counted
                # separately so a schema-only merge is still written.
                changes = lcon.total_changes + schema_applied
            finally:
                lcon.close()

            if not writing:
                return 0
            if changes == 0:
                print(f"Nothing changed; {live.name} is left as it was.")
                return 0
            bak = commit_staging(live, staging, before,
                                 backup=not args.no_backup,
                                 assume_yes=args.yes, ask=ask)
            if bak is not None:
                print(f"    backed up the previous local db as {bak.name}")
            print(f"Wrote {live}")
            return 0
        finally:
            rcon.close()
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

    mode = args.mode or TABLES.get(args.table, ("mirror", None))[0]
    key = TABLES.get(args.table, ("mirror", None))[1]
    if mode == "upsert" and key is None:
        print(f"Error: no natural key known for `{args.table}`; add one to "
              f"TABLES or use --mode mirror", file=sys.stderr)
        return 1

    try:
        return run(args, live, mode, key, ask)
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
