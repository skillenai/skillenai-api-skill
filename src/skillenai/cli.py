"""JSON CLI for Skillenai research operations."""

from __future__ import annotations

import argparse
import json
import os
import sys
from typing import NoReturn

from ._operations import OPERATIONS
from ._contract import SkillenaiError, describe
from .client import Client


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        # argparse normally prints offending values. Never echo agent input.
        raise SkillenaiError("Invalid arguments. Run skillenai --help.")


def _parser() -> _Parser:
    parser = _Parser(prog="skillenai", allow_abbrev=False,
                     description="Public research, Data Products and delegated app actions. Check costs first.")
    commands = parser.add_subparsers(required=True, metavar="command")
    inspect = commands.add_parser("describe", allow_abbrev=False, help="Show operations and permissions offline")
    inspect.set_defaults(operation="describe")
    inspect.add_argument("id", nargs="?", help="Public operation ID")
    call = commands.add_parser("call", allow_abbrev=False, help="Run one public operation ID")
    call.set_defaults(operation="call")
    call.add_argument("id", help="Operation ID from describe")
    call.add_argument("--stdin", action="store_true", help="Read one object with params, body and/or idempotency_key")
    call.add_argument("--approve", action="store_true", help="Owner approved this exact action, cost and effects")
    call.add_argument("--authenticated", action="store_true", help="Use credentials for an optional public post read")
    call.add_argument("--oauth", action="store_true", help="Use SKILLENAI_APP_TOKEN for a supported app operation")
    call.add_argument("--private-output", help="Save response to a new owner-only file instead of stdout")
    download = commands.add_parser("download", allow_abbrev=False,
                                   help="[public] Save a CSV gzip or Parquet file")
    download.set_defaults(operation="download")
    download.add_argument("slug")
    download.add_argument("--output", required=True, help="New file to create")
    download.add_argument("--edition", help="Pin an exact edition")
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


def _call(args: dict):
    request = json.load(sys.stdin) if args["stdin"] else {}
    if not isinstance(request, dict) or request.keys() - {"params", "body", "idempotency_key"}:
        raise SkillenaiError("Use params, body and idempotency_key only.")
    token = None
    if args["oauth"]:
        op = describe(args["id"])
        if not any("AppOAuth" in s for s in op["security"]):
            raise SkillenaiError("This operation cannot use an app token.")
        token = os.environ.get("SKILLENAI_APP_TOKEN")
        if not token:
            raise SkillenaiError("Missing SKILLENAI_APP_TOKEN.")
    return Client(app_token=token).call(
        args["id"], approved=args["approve"], authenticated=args["authenticated"] or args["oauth"], **request
    )


def main(argv: list[str] | None = None) -> int:
    name = None
    completed = False
    try:
        args = vars(_parser().parse_args(argv))
        name = args.pop("operation")
        if name == "describe":
            result = describe(args["id"])
        elif name == "call":
            if args["private_output"]:
                # Check that the destination is new before dispatching any action.
                fd = os.open(args["private_output"], os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                with os.fdopen(fd, "w", encoding="utf-8") as stream:
                    result = _call(args)
                    completed = True
                    json.dump(result, stream, sort_keys=True, allow_nan=False)
                    stream.flush()
                return 0
            if args["id"] == "presignUpload":
                raise SkillenaiError("Use --private-output for the private upload URL.")
            result = _call(args)
        else:
            if args.pop("stdin", False):
                args["body"] = json.load(sys.stdin)
            result = Client().download(**args) if name == "download" else Client()._call(name, **args)
        completed = name != "describe"
        try:
            print(json.dumps(result, sort_keys=True, allow_nan=False), flush=True)
        except OSError:
            # Prevent a second failed flush at interpreter shutdown from
            # corrupting JSON stderr and changing the exit status to 120.
            if sys.stdout is sys.__stdout__:
                try:
                    with open(os.devnull, "wb") as sink:
                        os.dup2(sink.fileno(), sys.stdout.fileno())
                except (OSError, ValueError):
                    pass
            raise
        return 0
    except SkillenaiError as exc:
        error = {"error": str(exc), "status": exc.status}
        if exc.outcome_unknown:
            error["outcome_unknown"] = True
        if name == "call":
            hints = {
                401: "Check the credential and audience.",
                402: "Review the owner's credit limit, receipt and plan. Do not retry automatically.",
                403: "Check the approved grants, prerequisites and resource ownership.",
                409: "Check current state and receipts before requesting fresh confirmation.",
                413: "Reduce the request size. Interview POSTs accept up to 65536 bytes.",
                429: "Wait for capacity. Check receipts before any further action.",
            }
            if exc.status in hints:
                error["hint"] = hints[exc.status]
        code = 1 if exc.status is not None else 2
    except (OSError, ValueError, RecursionError):
        if completed:
            error = {
                "error": "Request succeeded but output failed. Do not retry. Check saved state and receipts.",
                "status": None,
                "output_failed": True,
            }
        else:
            error = {"error": "Invalid input or output.", "status": None}
        code = 2
    print(json.dumps(error, sort_keys=True), file=sys.stderr)
    return code
