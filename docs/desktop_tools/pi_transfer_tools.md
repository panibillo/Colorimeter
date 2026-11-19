# Desktop tools: moving files and data between the desktop and the Pi

Last reviewed: 2026-11-19 (merge_pi_db.py keeps a merge base and has --all;
fetch_samplerows_from_pi.py renamed merge_pi_db.py 2026-11-18;
sync_from_pi.sh deleted 2026-11-11).

This document lists the scripts that copy files between this desktop and
the Colorimeter Pi (`rpizero3`): program files going to the Pi, and
captures and database rows coming back.

Companion documents:

- [inspection_tools.md](inspection_tools.md): looking inside the files, contact sheets, pad finding.
- [analysis_chain_tools.md](analysis_chain_tools.md): the analysis chain, step by step.

Each status below comes from reading the scripts and the git history on the
date above. Nothing was run to confirm it.

---

## Status key

| Status | Meaning |
|---|---|
| **Current** | In use now. Use it. |
| **Parked** | Working code kept for later, but not in use. |
| **Deprecated** | Don't use. Candidate to delete. |

---

## Where things live on each machine

| What | On the desktop | On the Pi |
|---|---|---|
| Project root | `~/Projects/Colorimeter/` | `~/pi/Colorimeter/` |
| Capture archives | `captures/<samp_no>.h5` | `~/pi/Colorimeter/captures/<samp_no>.h5` |
| Instrument database | `src/colorimeter.sqlite` | `~/pi/Colorimeter/src/colorimeter.sqlite` |
| Commissioning scripts | `provisioning/deploy/` | `~/pi/Colorimeter/provisioning/` (one level up; see below) |

All scripts use `ssh`, `scp` or `rsync` with the host name set up in
`~/.ssh/config` (for example `rpizero3`). Setup: `docs/commissioning/04_ssh.md`.

---

## 1. Bringing captures back to the desktop

**Purpose.** Copy capture archives (`.h5`) from the Pi to `captures/` here
so the desktop analysis can read them.

**Method.** `rsync` copies only files that are new or changed, and never
deletes anything on either side.

| Script | Status | What it does | Output, and where it goes |
|---|---|---|---|
| `pull_captures.sh <host> <pattern>` | **Current** | Copies only the captures with the pattern's letter prefix and a number at or above it. `C1039` pulls C1039, C1040, …, but not D1001. Matches upper and lower case alike. | `.h5` files in `captures/`. |
| `sync_captures_from_pi.sh <host>` | **Current** | Copies every capture on the Pi. | `.h5` files in `captures/`. |

Example:

    ./pull_captures.sh rpizero3 C1039

---

## 2. Bringing database rows or the whole database back

**Purpose.** The analysis needs the Pi's rows for each capture: the
`samples` row (holder `cap_style`, arsenic `manual_read`), and sometimes
`roi`, `exposure`, `layermodels` or `colorcard`. The desktop database also
holds desktop-only tables (`sample_roi`), so it shouldn't simply be
replaced by the Pi's copy.

**Method.** `merge_pi_db.py` (formerly `fetch_samplerows_from_pi.py`) reads
the Pi's database, either a copy already pulled (`--from-file`) or one it
fetches into a scratch file, then copies selected rows into a staging copy
of the local database (`colorimeter.sqlite.merging`). After an integrity
check and a yes, it backs up the local database and swaps the staging copy
in. Answering no, or any error, leaves the local database unchanged. It
refuses to start while the Colorimeter program is running.

First it compares the two schemas. A table, column, index, trigger or view
the Pi has and the desktop lacks can be added (apply all, review one by
one, skip, or quit); desktop-only tables and columns are kept and only
reported. Then it copies rows, in one of two ways per table:

- **keyed**: for any table with a natural key (a UNIQUE constraint both
  databases share: `samp_no` for `samples` and `treatments`, `code` for
  `test_equip`). Rows are matched on the key, never on row number. Pi rows
  the desktop lacks are added; desktop rows the Pi lacks are kept. Fields
  that differ are listed, each with a suggestion: the side with a value if
  the other is blank, otherwise the desktop's. You can apply the
  suggestions, review each difference (Pi or desktop, or Pi or desktop for
  all the rest), skip the table, or quit.
- **settings**: for `config` and any table like it (a natural key plus
  flags that mark one row per setting). The Pi's rows the desktop lacks are
  added as history, then each setting whose active or default value
  differs is listed and asked about, as for keyed tables.
- **versioned**: for tables with an `active` column and no natural key
  (`roi`, `exposure`, `layermodels`). Rows are matched by row number and
  row numbers are never changed, because other tables point at them. If
  only the Pi added rows, the suggestion is to take them; if only the
  desktop did (a flat-field fit, say), to keep the desktop's. If each side
  changed different rows (which the merge base below shows), the suggestion
  is to take the Pi's changes and keep the desktop's. If both added rows
  under the same row numbers, you keep the desktop's table or replace it
  with the Pi's, which names the rows it would drop.
- **log**: for every other table (`exposure_log`, `data`). Rows are
  matched by content, and the Pi's rows the desktop lacks are appended
  after the desktop's. Desktop-only rows are kept; running it again finds
  nothing more to append.
- **mirror**: only with `--mode mirror`. Replaces the whole local table
  with the Pi's, keeping row numbers, without asking. It discards
  desktop-only rows.

It refuses `sample_roi`, which exists only on the desktop.

**Merge base.** After each merge, the Pi's version of every table that was
fully merged is saved in `src/colorimeter.pi-base.sqlite`. The next merge
compares both sides with it, so it can tell who changed a value since then:
a value only the Pi changed is suggested from the Pi, one only the desktop
changed is kept without asking (`--no-base` shows it again), and one both
changed is marked "changed on both sides".
Rows the desktop deleted are not brought back unless you choose to. Skipped
tables, dry runs, runs answered "no" and runs limited to some sample numbers
leave the base as it was. Delete it after `pushdb.sh` or after restoring the
desktop database from a backup, since it then no longer matches what the
desktop last took in.

| Script | Status | What it does | Output, and where it goes |
|---|---|---|---|
| `desktop/merge_pi_db.py` | **Current** | `--all` merges every table both databases have, asking per table and writing once. `C1039 C1040` copies those `samples` rows. `--table roi` copies a table. `--from-file PATH` uses a pulled copy. With no sample numbers, merges every `samples` row. `--list-tables` (also shows when each table was last merged), `--dry-run`, `--mode keyed\|mirror`, `--yes` (take every suggestion, don't ask), `--no-backup`, `--no-base` (ignore the merge base), `--remote` (default `rpizero3`). | Database rows in `src/colorimeter.sqlite`; backup at `src/colorimeter.sqlite.bak-<YYYY-MM-DD-HHMM>`, never overwritten; merge base `src/colorimeter.pi-base.sqlite`. |
| `pulldb.sh [dest]` | **Current** | Copies the Pi's whole database to a dated file. It never overwrites a file; it adds the minute to the name if needed. Host fixed to `rpizero3`. (The header comment calls it `pullpidb.sh`.) | `~/R/pi/colorimeter_<date>.sqlite` by default, or the path given. |

Examples:

    .venv/bin/python3 desktop/merge_pi_db.py --all --dry-run
    .venv/bin/python3 desktop/merge_pi_db.py --all
    .venv/bin/python3 desktop/merge_pi_db.py --dry-run C1039 C1040
    .venv/bin/python3 desktop/merge_pi_db.py C1039 C1040
    .venv/bin/python3 desktop/merge_pi_db.py --from-file rpizero3_2026-11-18 C1056
    .venv/bin/python3 desktop/merge_pi_db.py --table layermodels

Caution: mirroring `config` overwrites desktop-local settings
(`HOWTO.md` §8.9).

---

## 3. Sending the database to the Pi

**Purpose.** Put a database prepared on the desktop (for example new
`layermodels` rows from a flat-field fit) onto the Pi.

**Method.** Back up the Pi's database on the Pi first, then overwrite it
with the local file.

| Script | Status | What it does | Output, and where it goes |
|---|---|---|---|
| `pushdb.sh [src]` | **Current**, use with care | Backs up the Pi's database as `colorimeter.sqlite.bak-<date>` on the Pi (falls back to `pulldb.sh` if that fails), then copies the local file over it. Host fixed to `rpizero3`. | On the Pi: `~/pi/Colorimeter/src/colorimeter.sqlite` replaced, and the backup beside it. |

**This replaces the whole database on the Pi.** Any `samples` rows the Pi
recorded since the last pull are lost from the live file (they survive in
the backup). Pull them first with `merge_pi_db.py`, and stop
the Colorimeter program on the Pi before pushing. The desktop-only
`sample_roi` table travels along; the Pi ignores it.

---

## 4. Sending program files to the Pi

**Purpose.** Install or update the Colorimeter program on the Pi.

**Method.** `rsync` sends new or changed files. None of these scripts
delete files on the Pi.

| Script | Status | What it does | Output, and where it goes |
|---|---|---|---|
| `sync_to_pi.sh <host>` | **Current** | Sends exactly the files listed in `sync_pi_files.txt` (the program's import list). A new module must be added to that list, or it never reaches the Pi. The project root is fixed as `~/Projects/Colorimeter`. | Files under `~/pi/Colorimeter/` on the Pi. |
| `bulk_sync_to_pi.sh [-n] <host>` | **Current** | Sends every `.py`, `.yaml` and `.csv` file under `src/`, `dev/` and `config/`, except mock drivers. `-n` shows what would be sent. | Files under `~/pi/Colorimeter/src/`, `dev/`, `config/`. |
| `push_pi_scripts.sh [-n] <host>` | **Current** | Sends the commissioning scripts. They sit in `provisioning/deploy/` here but must land one level higher on the Pi, because `make_venv.sh` finds the project root from its own folder. | Files in `~/pi/Colorimeter/provisioning/` on the Pi. |
| `sync_pi_files.txt` | **Current** (data) | The list `sync_to_pi.sh` reads. | — |

What to run on the Pi after `push_pi_scripts.sh` is in
`provisioning/README.md` and `docs/RPi_commissioning.md`.

---

## 5. Not in use, or not for the Pi

| File | Status | What it is |
|---|---|---|
| `desktop/colorimeter_receiver.py` | **Parked** | A small Flask web server (version 0.1) that would receive `.h5` uploads from the Pi over the local network. The Pi side isn't written: `arbiter.post_results()` logs "upload not implemented". It would store files and a database under `~/ColorimeterData/`. Design notes: `desktop/colorimeter_upload_analysis.md`, `colorimeter_upload_security_addendum.md`. |
| `sync_lenore.md` | **Current** (not Pi) | Hand-typed `rsync` commands to copy the project between this desktop and the laptop `lenore`. Listed here only so it isn't mistaken for a Pi script. |

---

## Typical round trip after a session of captures

1. `./pull_captures.sh rpizero3 C10nn` — the new archives.
2. `.venv/bin/python3 desktop/merge_pi_db.py --all` — every table, each
   merged its own way; with the merge base, only what the Pi changed is
   asked about. (`merge_pi_db.py C10nn …` merges just those `samples`
   rows.)
3. Analyze on the desktop.
4. Only if the desktop made rows the Pi needs: stop the program on the Pi,
   then `./pushdb.sh`, then delete `src/colorimeter.pi-base.sqlite`.

---

## Removed

- `sync_from_pi.sh` (deleted 2026-11-11). Its paths were still placeholders,
  so it never ran. `pull_captures.sh` and `merge_pi_db.py`
  cover what is pulled back from the Pi.

---

## How to keep this document current

When a transfer script is added, changed or retired, or a path on either
machine moves:

1. Edit its row, with status and where the files land.
2. Update "Where things live" if a path changed.
3. Change the "Last reviewed" date at the top.
