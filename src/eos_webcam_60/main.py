"""CLI & GUI entry point for EOS WEBCAM 60."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from . import __app_name__, __version__
from .diagnostics import format_report, run_diagnostics


def _find_project_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    here = Path(__file__).resolve()
    return here.parents[2]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="EOS-Webcam-60",
        description=f"{__app_name__} v{__version__} — Canon EOS USB Live View to 60 FPS Virtual Webcam",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Run USB (Canon / WinUSB) and Virtual Camera diagnostics from the terminal.",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Enable verbose debug logging to console.",
    )
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    if args.check:
        print(format_report(run_diagnostics()))
        return 0

    from .ui import launch_gui

    return launch_gui(_find_project_root())


if __name__ == "__main__":
    raise SystemExit(main())
