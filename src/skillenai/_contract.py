"""Offline routing and approval policy for public operation IDs."""

from __future__ import annotations

import json
import re
from copy import deepcopy
from importlib.resources import files
from typing import Any
from urllib.parse import urlencode
from uuid import UUID

Object = dict[str, Any]
_INDEX: dict[str, Object] = json.loads(
    files("skillenai").joinpath("operations.json").read_text(encoding="utf-8")
)


class SkillenaiError(Exception):
    """A public error with no response body, request parameters or credential."""

    def __init__(self, message: str, status: int | None = None, *, outcome_unknown: bool = False):
        self.outcome_unknown = outcome_unknown
        self.status = status
        super().__init__(message)


def describe(operation: str | None = None) -> Object:
    """Return copies of reviewed routes and permission metadata without networking."""
    if operation is None:
        return {name: describe(name) for name in _INDEX}
    if not isinstance(operation, str) or operation not in _INDEX:
        raise SkillenaiError("Unknown operation. Use describe to list operation IDs.")
    op = deepcopy(_INDEX[operation])
    product = op["path"].startswith("/v1/")
    op["server"] = "https://api.skillenai.com" if product else "https://skillenai.com"
    op["approvalRequired"] = (
        op["method"] != "GET" or (product and bool(op["security"]))
        or op.get("x-user-confirmation", {}).get("required", False)
    )
    return op


def target(operation: str, op: Object, params: Object) -> str:
    path = op["path"]
    for name in re.findall(r"{(\w+)}", path):
        value = params.pop(name, None)
        if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_.-]+", value) or value in {".", ".."}:
            raise SkillenaiError("Missing or invalid path parameter.")
        if operation == "getTalentAggregation" and value == "endpoints":
            raise SkillenaiError("Use listTalentAggregations.")
        path = path.replace("{" + name + "}", value)
    if params.keys() - set(op.get("query", [])) or set(op.get("requiredQuery", [])) - params.keys():
        raise SkillenaiError("Check query parameters with describe.")
    if operation == "queryDataset" and params.get("offset") and not params.get("edition"):
        raise SkillenaiError("Pin an edition for later pages.")
    if operation == "deleteTextInterview" and params.get("confirmed") is not True:
        raise SkillenaiError("Confirm permanent deletion.")
    for name, value in params.items():
        if operation == "queryDataset" and name in {"filter", "sort", "field"}:
            if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
                raise SkillenaiError("Expected a list of strings.")
        elif type(value) not in (str, int, bool):
            raise SkillenaiError("Expected a string, integer or boolean parameter.")
    return path + ("?" + urlencode(params, doseq=True) if params else "")


def check_body(operation: str, op: Object, body: Object | None, retry: str | None) -> None:
    if "requiredBody" in op:
        if not isinstance(body, dict) or set(op["requiredBody"]) - body.keys():
            raise SkillenaiError("Check required JSON body fields with describe.")
        if "confirmed" in op["requiredBody"] and body["confirmed"] is not True:
            raise SkillenaiError("This action requires explicit confirmation.")
        if "use_active_profile_and_preferences" in op["requiredBody"] and body["use_active_profile_and_preferences"] is not True:
            raise SkillenaiError("Confirm use of the active profile and preferences.")
        if operation == "createAlert" and type(body.get("is_active")) is not bool:
            raise SkillenaiError("Specify is_active explicitly. Choose false to start paused.")
    elif body is not None:
        raise SkillenaiError("This operation does not accept a request body.")
    if op.get("idempotencyKey"):
        try:
            if not isinstance(retry, str) or str(UUID(retry)) != retry.lower():
                raise ValueError
        except ValueError:
            raise SkillenaiError("Supply an Idempotency-Key UUID as idempotency_key.") from None
    elif retry is not None:
        raise SkillenaiError("This operation does not accept an Idempotency-Key.")
