"""
Configuration: path resolution, keyword loading, and dataset discovery.

This module centralises all path constants and provides helpers for loading
the keyword config (YAML) and discovering dataset CSV files.  Both the GUI
and the CLI import from here so that directory layout changes only need to
be updated in one place.
"""

import os
import glob

import yaml

# ── Project paths ────────────────────────────────────────────────────────────
# All paths are derived from PROJECT_ROOT so the app works regardless of where
# it is cloned to.  The directory layout is:
#
#   PROJECT_ROOT/
#   ├── config/keywords.yaml       <- keyword definitions (edited by users)
#   ├── data/datasets/             <- real datasets (gitignored)
#   ├── data/mock/                 <- mock datasets (committed, for testing)
#   └── .labeling_progress.json    <- per-user resume state (gitignored)

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_DIR = os.path.join(PROJECT_ROOT, "config")
DATA_DIR = os.path.join(PROJECT_ROOT, "data", "datasets")
MOCK_DIR = os.path.join(PROJECT_ROOT, "data", "mock")
KEYWORDS_FILE = os.path.join(CONFIG_DIR, "keywords.yaml")
PROGRESS_FILE = os.path.join(PROJECT_ROOT, ".labeling_progress.json")


def load_keywords():
    """Load hazard keywords from ``config/keywords.yaml``.

    The YAML file maps each hazard name to a list of keyword strings.
    Multi-word phrases (e.g. ``"extreme Kälte"``) are supported and will
    be matched as-is in the article text.

    Returns:
        dict[str, list[str]]: Hazard name -> list of keywords.
            Returns an empty dict if the file is missing.

    Example YAML structure::

        cold:
          - Kältewelle
          - "extreme Kälte"
        heat:
          - Hitze
          - Rekordhitze
    """
    if not os.path.exists(KEYWORDS_FILE):
        return {}
    with open(KEYWORDS_FILE, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    if not isinstance(data, dict):
        return {}
    return {k: [str(w) for w in v] for k, v in data.items() if isinstance(v, list)}


def find_datasets(use_mock=False):
    """Discover dataset CSV files in the appropriate data directory.

    Scans ``data/mock/`` (when *use_mock* is True) or ``data/datasets/``
    for CSV files.  Files should follow the naming convention
    ``{hazard}_{iteration}.csv`` (e.g. ``cold_1.csv``, ``storm_2.csv``).

    Returns:
        list[str]: Sorted list of absolute file paths.
    """
    directory = MOCK_DIR if use_mock else DATA_DIR
    pattern = os.path.join(directory, "*.csv")
    return sorted(glob.glob(pattern))


def extract_hazard_name(filepath):
    """Extract the hazard name from a dataset filename.

    Splits off the trailing ``_{iteration}`` part so that the hazard name
    can be used to look up the correct keywords.

    Examples:
        >>> extract_hazard_name("/path/to/cold_1.csv")
        'cold'
        >>> extract_hazard_name("/path/to/storm_2.csv")
        'storm'
    """
    basename = os.path.basename(filepath)
    name = os.path.splitext(basename)[0]  # strip .csv
    parts = name.rsplit("_", 1)
    return parts[0] if len(parts) == 2 and parts[1].isdigit() else name
