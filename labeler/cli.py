"""
Active Learning Labeling CLI

Terminal-based interface for labeling news articles as relevant (1) or not
relevant (0) to a specific natural hazard.

This is a lightweight alternative to the GUI (``labeler.gui``) for use in
environments without a display (e.g. SSH sessions) or for users who prefer
the terminal.

Features:
    - Interactive dataset selection menu
    - Resume support — reopening continues where you left off
    - Auto-save after every label
    - Word-wrapped article display

Commands during labeling:
    1  ->  label as relevant
    0  ->  label as not relevant
    s  ->  skip article
    b  ->  go back one article
    d  ->  switch to a different dataset
    q  ->  save and quit
"""

import os
import sys

from labeler.config import find_datasets, extract_hazard_name
from labeler.io import (
    read_csv_file, write_csv_file, load_progress, save_progress,
    is_labeled, count_labeled, find_next_unlabeled,
)

SEPARATOR = "=" * 80


def select_dataset(datasets):
    """Display a numbered menu of available datasets and let the user pick one.

    Returns the filepath of the chosen dataset, or ``None`` if the user quits.
    """
    print(f"\n{SEPARATOR}")
    print("  ACTIVE LEARNING LABELER  —  Dataset Selection")
    print(SEPARATOR)
    for i, path in enumerate(datasets, 1):
        hazard = extract_hazard_name(path)
        rows = read_csv_file(path)
        n_labeled = count_labeled(rows)
        n_total = len(rows)
        status = "DONE" if n_labeled == n_total else f"{n_labeled}/{n_total} labeled"
        print(f"  [{i}] {os.path.basename(path):40s}  ({hazard:>8s})  {status}")
    print(f"  [q] Quit")
    print(SEPARATOR)

    while True:
        choice = input("\nSelect dataset: ").strip().lower()
        if choice == "q":
            return None
        try:
            idx = int(choice) - 1
            if 0 <= idx < len(datasets):
                return datasets[idx]
        except ValueError:
            pass
        print(f"Invalid choice. Enter 1-{len(datasets)} or 'q'.")


def display_article(rows, idx):
    """Print a single article to the terminal with word-wrapped body text."""
    row = rows[idx]
    total = len(rows)
    n_labeled = count_labeled(rows)
    n_remaining = total - n_labeled

    has_label = is_labeled(row)

    print(f"\n{SEPARATOR}")
    print(f"  Article {idx + 1}/{total}  |  {n_labeled} labeled, {n_remaining} remaining")
    if has_label:
        print(f"  ** This article already has label: {row['label'].strip()} **")
    print(SEPARATOR)
    print(f"  UID:        {row['uid']}")
    print(f"  Title:      {row['title']}")
    print(f"  Predicted:  {row['predicted']}  (prob: {row['predicted_proba_relevant']})")
    print(SEPARATOR)

    # Word-wrap the article body at 80 characters
    print()
    text = row["text"]
    width = 80
    words = text.split()
    line = ""
    for word in words:
        if len(line) + len(word) + 1 > width:
            print(f"  {line}")
            line = word
        else:
            line = f"{line} {word}" if line else word
    if line:
        print(f"  {line}")
    print()
    print(SEPARATOR)


def label_dataset(filepath):
    """Run the interactive labeling loop for a single dataset.

    Returns:
        "quit"   — user wants to exit the program
        "switch" — user wants to go back to the dataset selection menu
    """
    hazard = extract_hazard_name(filepath)
    filename = os.path.basename(filepath)
    rows = read_csv_file(filepath)
    total = len(rows)

    # Resume from saved position
    progress = load_progress()
    start_idx = progress.get(filename, {}).get("last_index", 0)

    # Find the first unlabeled article from saved position, wrapping if needed
    idx = find_next_unlabeled(rows, start_idx)
    if idx is None:
        idx = find_next_unlabeled(rows, 0)
    if idx is None:
        print(f"\nAll {total} articles in '{filename}' are already labeled!")
        input("Press Enter to continue...")
        return "switch"

    print(f"\nLoaded '{filename}' — hazard: {hazard.upper()}")
    print(f"Resuming from article {idx + 1}/{total}")
    print("Commands: [1] relevant  [0] not relevant  [s] skip  [b] back  [d] switch dataset  [q] quit")

    while True:
        # Handle end-of-dataset: either all done or offer to wrap around
        if idx is None or idx >= total:
            remaining = find_next_unlabeled(rows, 0)
            if remaining is None:
                print(f"\nAll {total} articles in '{filename}' are labeled! Well done.")
                input("Press Enter to continue...")
                return "switch"
            else:
                n_labeled = count_labeled(rows)
                print(f"\nReached end of dataset. {n_labeled}/{total} labeled.")
                print("There are still unlabeled articles (some were skipped).")
                choice = input("Jump to next unlabeled? [y/n]: ").strip().lower()
                if choice == "y":
                    idx = remaining
                    continue
                else:
                    return "switch"

        display_article(rows, idx)

        action = input(f"  Label for '{hazard}' [1/0/s/b/d/q]: ").strip().lower()

        if action == "q":
            # Save and exit
            progress[filename] = {"last_index": idx}
            save_progress(progress)
            write_csv_file(filepath, rows)
            print(f"\nSaved. Progress stored. You can resume later.")
            return "quit"

        elif action == "d":
            # Save and return to dataset menu
            progress[filename] = {"last_index": idx}
            save_progress(progress)
            write_csv_file(filepath, rows)
            print(f"\nSaved. Switching dataset...")
            return "switch"

        elif action in ("1", "0"):
            # Apply label, auto-save, and advance to next unlabeled
            rows[idx]["label"] = action
            write_csv_file(filepath, rows)
            progress[filename] = {"last_index": idx}
            save_progress(progress)
            next_idx = find_next_unlabeled(rows, idx + 1)
            if next_idx is None:
                next_idx = find_next_unlabeled(rows, 0)
            idx = next_idx

        elif action == "s":
            # Skip: move to next unlabeled without labeling this one
            next_idx = find_next_unlabeled(rows, idx + 1)
            if next_idx is None:
                next_idx = find_next_unlabeled(rows, 0)
                if next_idx == idx:
                    next_idx = None  # only this article is unlabeled
            idx = next_idx

        elif action == "b":
            # Go back one article (simple index decrement in CLI mode)
            if idx > 0:
                idx -= 1
            else:
                print("  Already at the first article.")

        else:
            print(f"  Unknown command '{action}'. Use 1, 0, s, b, d, or q.")


def main(use_mock=False):
    """Entry point for CLI mode.  Loops between dataset selection and labeling."""
    datasets = find_datasets(use_mock=use_mock)
    if not datasets:
        data_type = "mock" if use_mock else "dataset"
        print(f"No {data_type} CSV files found.")
        sys.exit(1)

    while True:
        filepath = select_dataset(datasets)
        if filepath is None:
            print("\nGoodbye!")
            break
        result = label_dataset(filepath)
        if result == "quit":
            print("\nGoodbye!")
            break
