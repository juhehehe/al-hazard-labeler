# Active Learning Labeler

Desktop tool for labeling news articles as **relevant** or **not relevant** to specific natural hazards (heat, cold, storm, etc.) in an active learning workflow.

## Setup

Requires Python 3.9+.

```bash
pip install -r requirements.txt
```

## Usage

```bash
# GUI mode (default) — with real datasets
python run.py

# GUI mode — with mock data (for testing)
python run.py --mock

# Terminal/CLI mode
python run.py --cli
python run.py --cli --mock
```

### Keyboard shortcuts (GUI)

| Key | Action |
|-----|--------|
| `Left` / `Right` | Browse through all articles (regardless of label status) |
| `1` | Label as relevant |
| `0` | Label as not relevant |
| `S` | Skip to next unlabeled article |
| `C` | Clear the current article's label (puts it back into the unlabeled pool) |
| `Q` | Quit & Save |

## Adding a new hazard type

Two steps:

1. **Add keywords** to `config/keywords.yaml`:

```yaml
flood:
  - Hochwasser
  - Überschwemmung
  - "schwere Regenfälle"
```

2. **Add a dataset** CSV to `data/datasets/` following the naming convention `{hazard}_{iteration}.csv`:

```
data/datasets/flood_1.csv
```

The CSV must have these columns:

| Column | Description |
|--------|-------------|
| `uid` | Unique article ID |
| `text` | Article body text |
| `title` | Article headline |
| `predicted` | Model prediction (1 = relevant, 0 = not relevant) |
| `predicted_proba_relevant` | Predicted probability of relevance (0.0 – 1.0) |
| `label` | Leave empty for unlabeled articles |

## Adding keywords

Edit `config/keywords.yaml`. Each hazard is a top-level key with a list of keywords. Multi-word phrases are supported:

```yaml
heat:
  - Hitze
  - Rekordhitze
  - "extreme Temperaturen"   # matched as a phrase
```

Keywords are highlighted in the article text during labeling.

## Project structure

```
├── run.py                  # Entry point
├── config/
│   └── keywords.yaml       # Keyword configuration
├── data/
│   ├── mock/               # Mock datasets (for testing)
│   └── datasets/           # Real datasets (gitignored)
└── labeler/
    ├── gui.py              # Tkinter GUI
    ├── cli.py              # Terminal interface
    ├── config.py           # Paths and keyword loading
    └── io.py               # CSV I/O and progress tracking
```

## Progress

Your labeling progress is saved automatically to `.labeling_progress.json` (gitignored, per-user). You can close and resume at any time.
