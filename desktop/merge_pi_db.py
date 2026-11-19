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

Only columns present in both databases' copy of the table are copied, so a
local db on an older schema doesn't break — it just doesn't receive the
newer columns, and says so.

How the local db is kept safe
-----------------------------
The live file is never written while rows are being copied.  The steps:

  1. Refuse to start if the Colorimeter program is running from this
     project, or if a `-journal` / `-wal` file sits beside the live db (a
     write is in progress, or a crashed one was never cleaned up).
  2. Check the Pi copy's integrity, and note the live file's size, time
     stamp and checksum.
  3. Copy the live db to `<db>.merging` (the staging copy) and make every
     change there.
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
        SystemExit: Either database has no such table.
    """
    rcols = table_columns(rcon, table)
    lcols = table_columns(lcon, table)
    if not rcols:
        raise SystemExit(f"Error: remote db has no `{table}` table")
    if not lcols:
        raise SystemExit(f"Error: local db has no `{table}` table")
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
    One merge: check, stage, copy rows, then commit or discard.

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
                lcon = sqlite3.connect(staging)
            else:
                lcon = sqlite3.connect(ro_uri(live), uri=True)
            try:
                if args.list_tables:
                    list_tables(rcon, lcon)
                    return 0

                cols, remote_only, local_only = shared_columns(
                    rcon, lcon, args.table)
                if remote_only:
                    print(f"Note: remote-only columns not copied: "
                          f"{', '.join(remote_only)}")
                if local_only:
                    print(f"Note: local-only columns left untouched: "
                          f"{', '.join(local_only)}")

                print(f">>> {args.table}: {mode}"
                      + (f" on {key}" if mode == "upsert" else "")
                      + (" (dry run)" if args.dry_run else ""))
                if mode == "mirror":
                    do_mirror(rcon, lcon, args.table, cols, args.dry_run)
                else:
                    do_upsert(rcon, lcon, args.table, cols, key, args.keys,
                              args.dry_run)
                changes = lcon.total_changes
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
