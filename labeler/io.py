"""
Data I/O: CSV read/write and labeling progress tracking.

Every dataset is a CSV file with a fixed set of columns (see ``FIELDNAMES``).
The ``label`` column is initially empty and gets filled in by the user during
the labeling session.

Progress (which article the user was on, navigation history) is stored in a
small JSON file (``.labeling_progress.json``) so that sessions can be resumed
after quitting.
"""

import os
import csv
import json

from labeler.config import PROGRESS_FILE

# Every dataset CSV must have exactly these columns, in this order.
# The "label" column is empty for unlabeled articles and gets set to
# "1" (relevant) or "0" (not relevant) by the user.
FIELDNAMES = ["uid", "text", "title", "predicted", "predicted_proba_relevant", "label"]


# ── CSV I/O ──────────────────────────────────────────────────────────────────

def read_csv_file(filepath):
    """Read a dataset CSV and return its rows as a list of dicts."""
    rows = []
    with open(filepath, "r", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            rows.append(row)
    return rows


def write_csv_file(filepath, rows):
    """Write rows back to a dataset CSV, preserving the column order."""
    with open(filepath, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
        writer.writeheader()
        writer.writerows(rows)


# ── Progress persistence ─────────────────────────────────────────────────────
# The progress file is a JSON dict keyed by dataset filename.  Each entry
# stores ``last_index`` (the article the user was viewing) so that the
# session can be resumed exactly where the user left off.

def load_progress():
    """Load the progress dict from disk, or return ``{}`` if none exists."""
    if os.path.exists(PROGRESS_FILE):
        with open(PROGRESS_FILE, "r") as f:
            return json.load(f)
    return {}


def save_progress(progress):
    """Persist the progress dict to disk."""
    with open(PROGRESS_FILE, "w") as f:
        json.dump(progress, f, indent=2)


# ── Row helpers ──────────────────────────────────────────────────────────────

def is_labeled(row):
    """Check whether a row has already been labeled by the user."""
    return row["label"].strip() != ""


def count_labeled(rows):
    """Return the number of labeled rows in a dataset."""
    return sum(1 for r in rows if is_labeled(r))


def find_next_unlabeled(rows, start_idx=0):
    """Find the index of the next unlabeled row starting from *start_idx*.

    Returns ``None`` if every row from *start_idx* onward is already labeled.
    """
    for i in range(start_idx, len(rows)):
        if not is_labeled(rows[i]):
            return i
    return None
