"""JSON CLI for Skillenai research operations."""

from __future__ import annotations

import argparse
import json
import sys
from typing import NoReturn

from ._operations import OPERATIONS
from .client import Client, SkillenaiError


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        # argparse normally prints offending values. Never echo agent input.
        raise SkillenaiError("Invalid arguments. Run skillenai --help.")


def _parser() -> _Parser:
    parser = _Parser(prog="skillenai", allow_abbrev=False,
                     description="Public research and Data Products. Keyed calls may cost credits.")
    commands = parser.add_subparsers(required=True, metavar="command")
    download = commands.add_parser("download", allow_abbrev=False,
                                   help="[public] Save the latest CSV gzip or Parquet file")
    download.set_defaults(operation="download")
    download.add_argument("slug")
    download.add_argument("--output", required=True, help="New file to create")
    download.add_argument("--format", choices=["csv.gz", "parquet"], default="csv.gz")
    for name, operation in OPERATIONS.items():
        access = "public" if operation.anonymous else "key"
        command = commands.add_parser(
            name.replace("_", "-"), allow_abbrev=False,
            help=f"[{access}] {operation.summary}",
            description=f"{operation.summary} ({access}). {operation.method} {operation.path}",
        )
        command.set_defaults(operation=name)
        if "{" in operation.path:
            command.add_argument("segment", metavar=operation.path.split("{")[1][:-1])
        if operation.body:
            command.add_argument("--stdin", required=True, action="store_true",
                                 help="Read a JSON object from stdin, e.g. " + operation.body)
        for field in operation.query.split():
            option = "--" + field.replace("_", "-")
            if field in {"filter", "sort", "field"}:
                usage = {"filter": "field:op:value", "field": "column", "sort": "column or --sort=-column"}
                command.add_argument(option, action="append", help=usage[field] + " (repeatable)")
            elif field in {"limit", "offset"} or field.endswith(("_month", "_year")):
                command.add_argument(option, type=int)
            elif field == "active":
                command.add_argument(option, choices=("true", "false"))
            else:
                command.add_argument(option)
    return parser


def main(argv: list[str] | None = None) -> int:
    try:
        args = vars(_parser().parse_args(argv))
        name = args.pop("operation")
        if args.pop("stdin", False):
            args["body"] = json.load(sys.stdin)
        result = Client().download(**args) if name == "download" else Client()._call(name, **args)
        print(json.dumps(result, sort_keys=True, allow_nan=False))
        return 0
    except SkillenaiError as exc:
        error = {"error": str(exc), "status": exc.status}
        code = 1 if exc.status is not None else 2
    except (OSError, ValueError, RecursionError):
        error = {"error": "Invalid input or output.", "status": None}
        code = 2
    print(json.dumps(error, sort_keys=True), file=sys.stderr)
    return code
