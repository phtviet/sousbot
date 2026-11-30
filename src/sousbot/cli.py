"""Command-line entry point for sousbot."""

import argparse
from importlib.metadata import version


def main() -> None:
    parser = argparse.ArgumentParser(prog="sousbot")
    parser.add_argument(
        "--version", action="version", version=f"sousbot {version('sousbot')}"
    )
    parser.parse_args()
