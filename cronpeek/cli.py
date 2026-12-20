"""Command-line interface for cronpeek."""

from __future__ import annotations

import argparse
import sys
from datetime import datetime
from typing import Optional

from . import __version__
from .cron import Cron, explain, parse, validate as validate_expression


def _parse_datetime(value: Optional[str]) -> Optional[datetime]:
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError(f"invalid datetime: {value!r}")
    value = value.strip()
    if not value:
        return None
    if value.lower() == "now":
        return datetime.now()

    candidate = value
    if candidate[-1:] in ("Z", "z"):
        candidate = candidate[:-1] + "+00:00"
    candidate = candidate.replace(" ", "T")
    try:
        return datetime.fromisoformat(candidate)
    except ValueError:
        pass

    formats = (
        "%Y-%m-%d %H:%M:%S.%f",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%Y-%m-%dT%H:%M:%S.%f",
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%dT%H:%M",
        "%Y-%m-%d",
    )
    for fmt in formats:
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            continue
    raise ValueError(f"invalid datetime: {value!r}")


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="cronpeek",
        description="Parse, validate, and inspect cron expressions.",
    )
    parser.add_argument("expression", nargs="?", help="cron expression to inspect")
    parser.add_argument(
        "-n",
        "--count",
        type=int,
        default=5,
        help="number of times to display (default: 5)",
    )
    parser.add_argument(
        "--from",
        dest="from_time",
        help="starting time in ISO 8601 format (default: now)",
    )
    parser.add_argument(
        "--to",
        dest="to_time",
        help="ending time in ISO 8601 format for range enumeration",
    )
    parser.add_argument(
        "--exclusive",
        action="store_true",
        help="exclude the ending time when enumerating a range",
    )
    parser.add_argument(
        "--format",
        dest="output_format",
        help="strftime format for displayed times",
    )
    parser.add_argument(
        "--validate",
        action="store_true",
        help="validate the expression and exit",
    )
    parser.add_argument(
        "--explain",
        action="store_true",
        help="explain each cron field and exit",
    )
    parser.add_argument(
        "--previous",
        action="store_true",
        help="show previous runs instead of upcoming runs",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
        help="show the cronpeek version and exit",
    )

    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        code = exc.code
        if code is None:
            return 0
        try:
            return int(code)
        except (TypeError, ValueError):
            return 1

    if args.expression is None:
        try:
            parser.error("the following arguments are required: expression")
        except SystemExit as exc:
            code = exc.code
            if code is None:
                return 0
            try:
                return int(code)
            except (TypeError, ValueError):
                return 1

    try:
        cron: Cron = parse(args.expression)
    except ValueError as exc:
        print(f"cronpeek: {exc}", file=sys.stderr)
        return 2

    if args.validate:
        try:
            validate_expression(args.expression)
        except ValueError as exc:
            print(f"cronpeek: {exc}", file=sys.stderr)
            return 2
        print("valid")
        return 0

    if args.explain:
        print(explain(cron))
        return 0

    if args.count < 0 and args.to_time is None:
        print("cronpeek: count must not be negative", file=sys.stderr)
        return 2

    output_format = args.output_format or "%Y-%m-%dT%H:%M:%S"
    try:
        datetime.now().strftime(output_format)
    except (ValueError, TypeError) as exc:
        print(f"cronpeek: invalid output format: {exc}", file=sys.stderr)
        return 2

    try:
        after = _parse_datetime(args.from_time)
        end = _parse_datetime(args.to_time)
    except ValueError as exc:
        print(f"cronpeek: {exc}", file=sys.stderr)
        return 2

    try:
        if args.to_time is not None:
            if after is None:
                if end is not None and end.tzinfo is not None:
                    start = datetime.now(end.tzinfo)
                else:
                    start = datetime.now()
            elif (
                end is not None
                and end.tzinfo is not None
                and args.from_time is not None
                and args.from_time.strip().lower() == "now"
            ):
                start = datetime.now(end.tzinfo)
            else:
                start = after
            if end is None:
                print("cronpeek: invalid ending time", file=sys.stderr)
                return 2
            values = cron.between(start, end, inclusive=not args.exclusive)
        elif args.previous:
            values = cron.previous(after, args.count)
        else:
            values = cron.next(after, args.count)
    except (ValueError, TypeError, OverflowError) as exc:
        print(f"cronpeek: {exc}", file=sys.stderr)
        return 2

    try:
        for value in values:
            print(value.strftime(output_format))
    except (ValueError, TypeError) as exc:
        print(f"cronpeek: invalid output format: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
