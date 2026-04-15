"""
Active Learning Labeling GUI

Tkinter desktop app for labeling news articles as relevant (1) or not relevant (0)
to a specific natural hazard.

Features:
    - Dataset switching via dropdown (each CSV file = one dataset)
    - Keyword highlighting in the article text (loaded from config/keywords.yaml)
    - Automatic saving after every label — no work is lost if the app crashes
    - Resume support — reopening the app continues where you left off
    - Sequential browsing with arrow keys (works even when all articles are labeled)
    - Clear label to undo a labeling decision you're unsure about

Keyboard shortcuts:
    Left   ->  previous article (browse all, regardless of label)
    Right  ->  next article (browse all, regardless of label)
    1      ->  label as relevant
    0      ->  label as not relevant
    S      ->  skip (move to next unlabeled without labeling)
    C      ->  clear the current article's label
    Q      ->  save and quit
"""

import os
import tkinter as tk
from tkinter import ttk, messagebox

import sv_ttk

from labeler.config import load_keywords, find_datasets, extract_hazard_name
from labeler.io import (
    read_csv_file, write_csv_file, load_progress, save_progress,
    is_labeled, count_labeled, find_next_unlabeled,
)

# ── Theme colors ─────────────────────────────────────────────────────────────
# Grouped by purpose so they're easy to tweak if you want a different look.

GREEN = "#4CAF50"           # "relevant" button / badge
GREEN_HOVER = "#43A047"
RED = "#EF5350"             # "not relevant" button / badge
RED_HOVER = "#E53935"
GRAY = "#78909C"            # neutral buttons (skip, prev, next)
GRAY_HOVER = "#607D8B"
ORANGE = "#FF9800"          # "clear label" button
ORANGE_HOVER = "#F57C00"
BG = "#FAFAFA"              # main window background
CARD_BG = "#FFFFFF"         # article card background
HEADER_BG = "#263238"       # top bar background
HEADER_FG = "#ECEFF1"       # top bar text
TEXT_FG = "#212121"          # article body text
MUTED = "#757575"           # secondary / helper text


class LabelerApp(tk.Tk):
    """Main application window.

    The UI is divided into four vertical sections (top to bottom):

        1. **Header bar** — dataset selector, hazard badge, progress bar
        2. **Info card**   — article UID, title, model prediction, current label
        3. **Text area**   — scrollable article body with keyword highlighting
        4. **Button bar**  — navigation + labeling actions + shortcut reference

    State:
        rows (list[dict]):      All rows of the currently loaded CSV.
        current_idx (int):      Index of the article being displayed.
        current_filepath (str): Absolute path to the active CSV file.
    """

    def __init__(self, use_mock=False):
        super().__init__()

        self.use_mock = use_mock
        self.title("Active Learning Labeler")
        self.geometry("900x720")
        self.minsize(700, 550)
        self.configure(bg=BG)

        # Apply the Sun Valley theme for modern-looking ttk widgets
        # (scrollbar, progress bar, combobox, etc.)
        sv_ttk.set_theme("light")

        # Load keyword dictionary (hazard -> list of keywords) once at startup
        self.keywords = load_keywords()

        # Discover available CSV datasets
        self.datasets = find_datasets(use_mock=use_mock)
        if not self.datasets:
            data_type = "mock" if use_mock else "dataset"
            messagebox.showerror("Error", f"No {data_type} CSV files found.")
            self.destroy()
            return

        self.dataset_names = [os.path.basename(d) for d in self.datasets]
        self.rows = []
        self.current_idx = 0
        self.current_filepath = ""

        self._build_ui()
        self._bind_keys()
        self._load_dataset(0)  # open the first dataset by default

        # Ensure we save on window close (X button)
        self.protocol("WM_DELETE_WINDOW", self._on_quit)

    # ── UI Construction ───────────────────────────────────────────────────
    # The entire UI is built once in _build_ui().  Widget references that
    # need updating later (labels, text area, progress bar) are stored as
    # instance attributes (self.xyz_label, self.text_area, etc.).

    def _build_ui(self):
        """Create all widgets.  Called once during __init__."""

        # ---- Header bar (dataset selector + hazard badge + progress) ----
        header = tk.Frame(self, bg=HEADER_BG, padx=16, pady=10)
        header.pack(fill=tk.X)

        tk.Label(header, text="Dataset:", bg=HEADER_BG, fg=HEADER_FG,
                 font=("sans-serif", 11)).pack(side=tk.LEFT)

        self.dataset_var = tk.StringVar()
        self.dataset_dropdown = ttk.Combobox(
            header, textvariable=self.dataset_var, values=self.dataset_names,
            state="readonly", width=35, font=("sans-serif", 10))
        self.dataset_dropdown.pack(side=tk.LEFT, padx=(8, 16))
        self.dataset_dropdown.bind("<<ComboboxSelected>>", self._on_dataset_change)

        # Colored badge showing the current hazard type (e.g. "COLD", "HEAT")
        self.hazard_label = tk.Label(header, text="", bg="#00ACC1", fg="white",
                                     font=("sans-serif", 11, "bold"), padx=10, pady=2)
        self.hazard_label.pack(side=tk.LEFT, padx=(0, 20))

        # Orange "MOCK" badge — only visible when running with --mock
        if self.use_mock:
            tk.Label(header, text="MOCK", bg="#FF9800", fg="white",
                     font=("sans-serif", 9, "bold"), padx=6, pady=2).pack(side=tk.LEFT)

        # Progress counter and bar (right-aligned in header)
        progress_frame = tk.Frame(header, bg=HEADER_BG)
        progress_frame.pack(side=tk.RIGHT)

        self.progress_text = tk.Label(progress_frame, text="0/0",
                                      bg=HEADER_BG, fg=HEADER_FG,
                                      font=("sans-serif", 10))
        self.progress_text.pack(side=tk.TOP, anchor=tk.E)

        self.progress_bar = ttk.Progressbar(progress_frame, length=180, mode="determinate")
        self.progress_bar.pack(side=tk.TOP, anchor=tk.E, pady=(3, 0))

        # ---- Article info card (UID, title, prediction, current label) ----
        info_frame = tk.Frame(self, bg=CARD_BG, padx=20, pady=12,
                              highlightbackground="#E0E0E0", highlightthickness=1)
        info_frame.pack(fill=tk.X, padx=16, pady=(12, 0))

        row1 = tk.Frame(info_frame, bg=CARD_BG)
        row1.pack(fill=tk.X)

        self.uid_label = tk.Label(row1, text="UID: —", bg=CARD_BG, fg=MUTED,
                                  font=("monospace", 10))
        self.uid_label.pack(side=tk.LEFT)

        self.position_label = tk.Label(row1, text="", bg=CARD_BG, fg=MUTED,
                                       font=("sans-serif", 10))
        self.position_label.pack(side=tk.RIGHT)

        self.title_label = tk.Label(info_frame, text="", bg=CARD_BG, fg=TEXT_FG,
                                    font=("sans-serif", 13, "bold"),
                                    wraplength=820, justify=tk.LEFT, anchor=tk.W)
        self.title_label.pack(fill=tk.X, pady=(6, 6))

        # Model prediction badge + probability + user's current label
        pred_frame = tk.Frame(info_frame, bg=CARD_BG)
        pred_frame.pack(fill=tk.X)

        tk.Label(pred_frame, text="Model prediction:", bg=CARD_BG, fg=MUTED,
                 font=("sans-serif", 10)).pack(side=tk.LEFT)

        self.pred_badge = tk.Label(pred_frame, text="", fg="white",
                                   font=("sans-serif", 10, "bold"), padx=8, pady=1)
        self.pred_badge.pack(side=tk.LEFT, padx=(6, 8))

        self.prob_label = tk.Label(pred_frame, text="", bg=CARD_BG, fg=MUTED,
                                   font=("sans-serif", 10))
        self.prob_label.pack(side=tk.LEFT)

        self.current_label_badge = tk.Label(pred_frame, text="", fg="white",
                                            font=("sans-serif", 10, "bold"), padx=8, pady=1)
        self.current_label_badge.pack(side=tk.RIGHT)

        # ---- Scrollable text area for the article body ----
        text_frame = tk.Frame(self, bg=BG)
        text_frame.pack(fill=tk.BOTH, expand=True, padx=16, pady=12)

        self.text_area = tk.Text(text_frame, wrap=tk.WORD, font=("sans-serif", 12),
                                 bg=CARD_BG, fg=TEXT_FG, padx=16, pady=12,
                                 relief=tk.FLAT, highlightbackground="#E0E0E0",
                                 highlightthickness=1, cursor="arrow",
                                 spacing1=2, spacing3=2)
        # Tag used by _highlight_keywords() to mark matching words
        self.text_area.tag_configure("keyword", background="#FFF176",
                                      font=("sans-serif", 12, "bold"))
        scrollbar = ttk.Scrollbar(text_frame, command=self.text_area.yview)
        self.text_area.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.text_area.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        # ---- Action buttons ----
        btn_frame = tk.Frame(self, bg=BG, pady=6)
        btn_frame.pack(fill=tk.X, padx=16)

        btn_style = {"font": ("sans-serif", 12, "bold"), "relief": tk.FLAT,
                     "cursor": "hand2", "padx": 18, "pady": 8, "bd": 0}

        # Sequential navigation (browse all articles, regardless of label status)
        prev_btn = tk.Button(btn_frame, text="\u25C0 Prev", bg="#546E7A", fg="white",
                             activebackground="#455A64", activeforeground="white",
                             command=self._go_prev, **btn_style)
        prev_btn.pack(side=tk.LEFT, padx=(0, 4))

        next_btn = tk.Button(btn_frame, text="Next \u25B6", bg="#546E7A", fg="white",
                             activebackground="#455A64", activeforeground="white",
                             command=self._go_next, **btn_style)
        next_btn.pack(side=tk.LEFT, padx=(0, 12))

        self.not_rel_btn = tk.Button(btn_frame, text="0 - Not Relevant", bg=RED, fg="white",
                                     activebackground=RED_HOVER, activeforeground="white",
                                     command=lambda: self._apply_label("0"), **btn_style)
        self.not_rel_btn.pack(side=tk.LEFT, padx=8)

        self.rel_btn = tk.Button(btn_frame, text="1 - Relevant", bg=GREEN, fg="white",
                                 activebackground=GREEN_HOVER, activeforeground="white",
                                 command=lambda: self._apply_label("1"), **btn_style)
        self.rel_btn.pack(side=tk.LEFT, padx=8)

        self.skip_btn = tk.Button(btn_frame, text="Skip (S)", bg=GRAY, fg="white",
                                  activebackground=GRAY_HOVER, activeforeground="white",
                                  command=self._skip, **btn_style)
        self.skip_btn.pack(side=tk.LEFT, padx=8)

        # Clear label — removes the current label so the article becomes unlabeled again
        self.clear_btn = tk.Button(btn_frame, text="Clear (C)", bg=ORANGE, fg="white",
                                   activebackground=ORANGE_HOVER, activeforeground="white",
                                   command=self._clear_label, **btn_style)
        self.clear_btn.pack(side=tk.LEFT, padx=8)

        quit_btn = tk.Button(btn_frame, text="Quit && Save (Q)", bg="#455A64", fg="white",
                             activebackground="#37474F", activeforeground="white",
                             command=self._on_quit, **btn_style)
        quit_btn.pack(side=tk.RIGHT)

        # ---- Keyboard shortcut reference bar ----
        shortcuts_frame = tk.Frame(self, bg="#E8EAF6", padx=16, pady=5)
        shortcuts_frame.pack(fill=tk.X, padx=16, pady=(6, 0))

        shortcuts = [
            ("\u2190", "Prev"),
            ("\u2192", "Next"),
            ("1", "Relevant"),
            ("0", "Not Relevant"),
            ("S", "Skip"),
            ("C", "Clear"),
            ("Q", "Quit & Save"),
        ]
        tk.Label(shortcuts_frame, text="Keyboard:", bg="#E8EAF6", fg=MUTED,
                 font=("sans-serif", 9, "bold")).pack(side=tk.LEFT, padx=(0, 8))
        for key, desc in shortcuts:
            tk.Label(shortcuts_frame, text=f" {key} ", bg="#3F51B5", fg="white",
                     font=("monospace", 9, "bold"), padx=4, pady=1).pack(side=tk.LEFT)
            tk.Label(shortcuts_frame, text=desc, bg="#E8EAF6", fg=TEXT_FG,
                     font=("sans-serif", 9)).pack(side=tk.LEFT, padx=(2, 12))

        # ---- Status bar (bottom) ----
        status_frame = tk.Frame(self, bg="#ECEFF1", padx=16, pady=6)
        status_frame.pack(fill=tk.X, side=tk.BOTTOM)

        self.status_label = tk.Label(status_frame, text="Ready. Use 1/0/S/C/Q or click buttons.",
                                     bg="#ECEFF1", fg=MUTED, font=("sans-serif", 10),
                                     anchor=tk.W)
        self.status_label.pack(fill=tk.X)

    # ── Key Bindings ──────────────────────────────────────────────────────

    def _bind_keys(self):
        """Register keyboard shortcuts for labeling actions."""
        self.bind("<Left>", lambda e: self._go_prev())
        self.bind("<Right>", lambda e: self._go_next())
        self.bind("1", lambda e: self._apply_label("1"))
        self.bind("0", lambda e: self._apply_label("0"))
        self.bind("s", lambda e: self._skip())
        self.bind("S", lambda e: self._skip())
        self.bind("c", lambda e: self._clear_label())
        self.bind("C", lambda e: self._clear_label())
        self.bind("q", lambda e: self._on_quit())
        self.bind("Q", lambda e: self._on_quit())

    # ── Dataset Loading ───────────────────────────────────────────────────

    def _load_dataset(self, dataset_index):
        """Load a dataset by index and resume from the last saved position.

        Saves the current dataset first (if any), then reads the new CSV
        and jumps to the first unlabeled article at or after the saved position.
        """
        self._save_current()

        self.current_filepath = self.datasets[dataset_index]
        self.dataset_var.set(self.dataset_names[dataset_index])
        self.rows = read_csv_file(self.current_filepath)

        hazard = extract_hazard_name(self.current_filepath)
        self.hazard_label.config(text=f"  {hazard.upper()}  ")

        # Resume from saved progress
        progress = load_progress()
        filename = self.dataset_names[dataset_index]
        start_idx = progress.get(filename, {}).get("last_index", 0)

        # Find the first unlabeled article from the saved position onward.
        # If nothing is found after start_idx, wrap around to the beginning.
        idx = find_next_unlabeled(self.rows, start_idx)
        if idx is None:
            idx = find_next_unlabeled(self.rows, 0)
        if idx is None:
            # Every article is labeled — show the first one as a fallback
            self.current_idx = 0
            self._display_article()
            self._set_status("All articles in this dataset are labeled!")
            return

        self.current_idx = idx
        self._display_article()
        self._set_status(f"Loaded {filename} — resuming from article {idx + 1}")

    def _on_dataset_change(self, event=None):
        """Handle dataset selection from the dropdown."""
        name = self.dataset_var.get()
        idx = self.dataset_names.index(name)
        self._load_dataset(idx)

    # ── Display ───────────────────────────────────────────────────────────

    def _display_article(self):
        """Refresh all UI elements to reflect the current article."""
        if not self.rows:
            return

        row = self.rows[self.current_idx]
        total = len(self.rows)
        n_labeled = count_labeled(self.rows)

        # Position counter
        self.position_label.config(text=f"Article {self.current_idx + 1} / {total}")

        # Article metadata
        self.uid_label.config(text=f"UID: {row['uid']}")
        self.title_label.config(text=row["title"])

        # Model prediction badge (green = relevant, gray = not relevant)
        predicted = str(row["predicted"]).strip()
        if predicted == "1":
            self.pred_badge.config(text="RELEVANT", bg=GREEN)
        else:
            self.pred_badge.config(text="NOT RELEVANT", bg=GRAY)

        prob = row["predicted_proba_relevant"]
        self.prob_label.config(text=f"prob: {float(prob):.3f}")

        # User's own label badge (shown on the right side of the info card)
        if is_labeled(row):
            lbl = row["label"].strip()
            if lbl == "1":
                self.current_label_badge.config(text="YOUR LABEL: RELEVANT", bg=GREEN)
            else:
                self.current_label_badge.config(text="YOUR LABEL: NOT RELEVANT", bg=RED)
        else:
            self.current_label_badge.config(text="UNLABELED", bg="#B0BEC5")

        # Article body text (read-only, with keyword highlighting)
        self.text_area.config(state=tk.NORMAL)
        self.text_area.delete("1.0", tk.END)
        self.text_area.insert("1.0", row["text"])
        self._highlight_keywords()
        self.text_area.config(state=tk.DISABLED)

        # Progress bar and counter
        self.progress_bar["maximum"] = total
        self.progress_bar["value"] = n_labeled
        self.progress_text.config(text=f"{n_labeled} / {total} labeled")

        # Window title
        hazard = extract_hazard_name(self.current_filepath)
        self.title(f"Labeler — {hazard.upper()} — {n_labeled}/{total}")

    # ── Keyword Highlighting ─────────────────────────────────────────────

    def _highlight_keywords(self):
        """Highlight all keyword occurrences in the article text.

        Keywords are looked up from ``config/keywords.yaml`` based on the
        current hazard type.  Each match is tagged with a yellow background
        to help the labeler spot relevant terms quickly.
        """
        self.text_area.tag_remove("keyword", "1.0", tk.END)
        hazard = extract_hazard_name(self.current_filepath)
        words = self.keywords.get(hazard, [])
        for word in words:
            start = "1.0"
            while True:
                pos = self.text_area.search(word, start, stopindex=tk.END, nocase=True)
                if not pos:
                    break
                end = f"{pos}+{len(word)}c"
                self.text_area.tag_add("keyword", pos, end)
                start = end

    # ── Labeling Actions ─────────────────────────────────────────────────

    def _apply_label(self, label_value):
        """Set the label for the current article and advance to the next.

        The label is written to disk immediately (auto-save), then the
        view jumps to the next unlabeled article.  If all articles are
        labeled, the current article stays displayed.
        """
        self.rows[self.current_idx]["label"] = label_value
        self._auto_save()

        label_text = "RELEVANT" if label_value == "1" else "NOT RELEVANT"
        self._set_status(f"Article {self.current_idx + 1} labeled as {label_text}")

        self._advance_to_next_unlabeled()

    def _skip(self):
        """Skip the current article without labeling and move to the next unlabeled."""
        self._set_status(f"Skipped article {self.current_idx + 1}")

        # Search forward first, then wrap around to the beginning
        next_idx = find_next_unlabeled(self.rows, self.current_idx + 1)
        if next_idx is None:
            next_idx = find_next_unlabeled(self.rows, 0)
            if next_idx == self.current_idx:
                next_idx = None  # only the current article is unlabeled

        if next_idx is None:
            self._set_status("No more unlabeled articles (all skipped or labeled).")
        else:
            self.current_idx = next_idx
            self._display_article()

    def _clear_label(self):
        """Remove the label from the current article, making it unlabeled again.

        Useful when you're unsure about a labeling decision — clearing the label
        puts the article back into the unlabeled pool so it will show up again
        during normal labeling (via Skip or after labeling another article).
        """
        row = self.rows[self.current_idx]
        if not is_labeled(row):
            self._set_status(f"Article {self.current_idx + 1} is already unlabeled.")
            return

        row["label"] = ""
        self._auto_save()
        self._display_article()
        self._set_status(f"Cleared label for article {self.current_idx + 1}")

    def _go_prev(self):
        """Move to the previous article sequentially (wraps around).

        Browses through all articles by index, regardless of label status.
        Useful for reviewing and relabeling articles after the initial pass.
        """
        if not self.rows:
            return
        self.current_idx = (self.current_idx - 1) % len(self.rows)
        self._display_article()
        self._set_status(f"Article {self.current_idx + 1}")

    def _go_next(self):
        """Move to the next article sequentially (wraps around).

        Unlike Skip (which jumps to the next *unlabeled* article), this
        steps through all articles regardless of label status.
        """
        if not self.rows:
            return
        self.current_idx = (self.current_idx + 1) % len(self.rows)
        self._display_article()
        self._set_status(f"Article {self.current_idx + 1}")

    def _advance_to_next_unlabeled(self):
        """Move to the next unlabeled article, wrapping around if needed."""
        next_idx = find_next_unlabeled(self.rows, self.current_idx + 1)
        if next_idx is None:
            next_idx = find_next_unlabeled(self.rows, 0)

        if next_idx is None:
            total = len(self.rows)
            self._display_article()
            self._set_status(f"All {total} articles are labeled! Switch dataset or quit.")
        else:
            self.current_idx = next_idx
            self._display_article()

    # ── Persistence ───────────────────────────────────────────────────────
    # Labels are saved to the CSV after every single action (_auto_save),
    # so no work is lost even if the app crashes.  The progress file
    # additionally stores the current position for resume on next launch.

    def _auto_save(self):
        """Save the CSV and progress after each labeling action."""
        write_csv_file(self.current_filepath, self.rows)
        filename = os.path.basename(self.current_filepath)
        progress = load_progress()
        progress[filename] = {"last_index": self.current_idx}
        save_progress(progress)

    def _save_current(self):
        """Save the current dataset and progress (used on quit and dataset switch)."""
        if self.rows and self.current_filepath:
            write_csv_file(self.current_filepath, self.rows)
            filename = os.path.basename(self.current_filepath)
            progress = load_progress()
            progress[filename] = {"last_index": self.current_idx}
            save_progress(progress)

    def _on_quit(self):
        """Save everything and close the window."""
        self._save_current()
        self.destroy()

    # ── Helpers ───────────────────────────────────────────────────────────

    def _set_status(self, text):
        """Update the status bar message at the bottom of the window."""
        self.status_label.config(text=text)


def main(use_mock=False):
    """Create and run the labeler GUI."""
    app = LabelerApp(use_mock=use_mock)
    app.mainloop()
