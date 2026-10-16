"""Temporary command-line entry point for repository verification."""

from __future__ import annotations

import argparse

from algorithm_workbench import __version__


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="algorithm-workbench",
        description="COME573 search and sorting algorithm analysis workbench",
    )
    parser.add_argument("--version", action="version", version=__version__)
    return parser


def main() -> int:
    build_parser().parse_args()
    print("COME573 Algorithm Workbench repository is ready.")
    print("The GUI and algorithm registry will be added through reviewed feature branches.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
