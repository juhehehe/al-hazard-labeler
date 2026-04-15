#!/usr/bin/env python3
"""
Entry point for the Active Learning Labeler.

This script is the only file you need to run.  It parses command-line flags
and launches either the Tkinter GUI (default) or the terminal-based CLI.

Usage:
    python run.py              # GUI with real datasets
    python run.py --mock       # GUI with mock data (for testing)
    python run.py --cli        # Terminal mode with real datasets
    python run.py --cli --mock # Terminal mode with mock data
"""

import argparse


def main():
    parser = argparse.ArgumentParser(
        description="Label news articles by natural hazard relevance.")
    parser.add_argument(
        "--mock", action="store_true",
        help="Use mock datasets from data/mock/ instead of data/datasets/")
    parser.add_argument(
        "--cli", action="store_true",
        help="Run in terminal mode instead of the GUI")
    args = parser.parse_args()

    # Imports are inside the branches so that tkinter is not required
    # when running in --cli mode (useful on headless servers).
    if args.cli:
        from labeler.cli import main as cli_main
        cli_main(use_mock=args.mock)
    else:
        from labeler.gui import main as gui_main
        gui_main(use_mock=args.mock)


if __name__ == "__main__":
    main()
