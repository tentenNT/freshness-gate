"""Command-line interface for freshness-gate."""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path
from typing import Any

from .core import FreshnessError, classify_claims


_WINDOW_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _parse_window_date(value: str) -> date:
    if not _WINDOW_DATE_RE.fullmatch(value):
        raise argparse.ArgumentTypeError(
            f"expected YYYY-MM-DD, got {value!r}"
        )
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            f"expected YYYY-MM-DD, got {value!r}"
        ) from exc


class _ArgumentParser(argparse.ArgumentParser):
    def exit(self, status: int = 0, message: str | None = None) -> None:
        # argparse uses exit code 2 for argument errors, but this tool
        # reserves 2 for strict-mode freshness failures.
        super().exit(1 if status == 2 else status, message)


def build_parser() -> argparse.ArgumentParser:
    parser = _ArgumentParser(
        prog="freshness-gate",
        description=(
            "Classify dated claims from a structured search summary against "
            "an inclusive date window."
        ),
    )
    parser.add_argument(
        "input",
        nargs="?",
        default="-",
        help="input JSON file, or - for stdin (default)",
    )
    parser.add_argument(
        "--from",
        dest="start",
        required=True,
        type=_parse_window_date,
        metavar="YYYY-MM-DD",
        help="first accepted date, inclusive",
    )
    parser.add_argument(
        "--to",
        dest="end",
        required=True,
        type=_parse_window_date,
        metavar="YYYY-MM-DD",
        help="last accepted date, inclusive",
    )
    parser.add_argument(
        "--future-days",
        type=int,
        default=60,
        help="days after --to that count as future_scheduled (default: 60)",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="exit 2 when stale or invalid_date changes are present",
    )
    parser.add_argument(
        "--indent",
        type=int,
        default=2,
        help="JSON indentation; use 0 for compact output (default: 2)",
    )
    return parser


def _read_input(path: str) -> Any:
    if path == "-":
        text = sys.stdin.buffer.read().decode("utf-8")
    else:
        text = Path(path).read_text(encoding="utf-8")
    return json.loads(text)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        payload = _read_input(args.input)
        result = classify_claims(
            payload,
            start=args.start,
            end=args.end,
            future_days=args.future_days,
        )
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, FreshnessError) as exc:
        print(f"freshness-gate: error: {exc}", file=sys.stderr)
        return 1

    if args.indent == 0:
        print(json.dumps(result, ensure_ascii=False, separators=(",", ":")))
    else:
        print(json.dumps(result, ensure_ascii=False, indent=args.indent))

    if args.strict and (
        result["summary"]["stale"] or result["summary"]["invalid_date"]
    ):
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
