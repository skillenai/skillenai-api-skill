"""Small standard-library client. Only anonymous reads are replayed."""

from __future__ import annotations

import json
import os
import re
import time
from http.client import HTTPException, HTTPSConnection
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlencode

from ._contract import Object, SkillenaiError, check_body, describe, target
from ._operations import OPERATIONS
_USER_AGENT = "skillenai-python"
_MAX_JSON = 32 * 1024 * 1024
_TRANSIENT = {429, 502, 503, 504}


def _uncertain(status: int | None = None) -> SkillenaiError:
    return SkillenaiError(
        "Outcome unknown. Do not retry. Check saved state and usage receipts "
        "with the original credential and request ID where available.",
        status, outcome_unknown=True,
    )


def _credential(explicit: str | None) -> str:
    key = explicit if explicit is not None else os.environ.get("SKILLENAI_API_KEY")
    if key is None:
        try:
            lines = (Path.home() / ".skillenai" / ".env").read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeError, RuntimeError):
            lines = []
        key = next((line[8:] for line in lines if line.startswith("API_KEY=")), "")
    if not re.fullmatch(r"[A-Za-z0-9_-]+", key):
        raise SkillenaiError("Set SKILLENAI_API_KEY or run the plugin setup.")
    return key


def _request(host: str, target: str, body: bytes | None, key: str | None, *,
             method: str, bearer: bool = False, retry_id: str | None = None) -> Object | list | None:
    headers = {"Accept": "application/json", "User-Agent": _USER_AGENT}
    if key:
        if bearer:
            headers["Authorization"] = "Bearer " + key
        else:
            headers["X-API-Key"] = key
    if retry_id:
        headers["Idempotency-Key"] = retry_id
    if body is not None:
        headers["Content-Type"] = "application/json"
    # Direct HTTPS with default certificate verification. No redirects, ambient
    # proxy settings, netrc credentials, response bodies in errors or POST retries.
    # Keyed Data Products reads can also spend credits.
    consequential = method != "GET" or (key is not None and host == "api.skillenai.com")
    for attempt in range(2):
        connection = HTTPSConnection(host, timeout=30)
        wait = 1
        dispatched = False
        try:
            if consequential:
                connection.connect()
                dispatched = True  # Even a failed send can leave a partial request.
            connection.request(method, target, body, headers)
            if consequential:
                # Allow processing and transport time without extending the
                # connection or upload deadline.
                connection.sock.settimeout(150)
            with connection.getresponse() as response:
                status = response.status
                if status == 204 and method == "DELETE":
                    return None
                if status in {200, 201}:
                    data = response.read(_MAX_JSON + 1)
                    if len(data) > _MAX_JSON or response.length:
                        raise ValueError("Incomplete or oversized JSON response.")
                    result = json.loads(data.decode("utf-8"))
                    encoded = json.dumps(result, allow_nan=False)
                    if not isinstance(result, (dict, list)) or (key and key in encoded):
                        raise ValueError("Unexpected response.")
                    return result
                if consequential and (status == 408 or status >= 500 or 200 <= status < 300):
                    raise _uncertain(status)
                retry_after = response.getheader("Retry-After")
                if retry_after is not None:
                    if not re.fullmatch("[0-5]", retry_after):
                        raise SkillenaiError("Request failed.", status)
                    wait = int(retry_after)
        except (OSError, HTTPException):
            if dispatched:
                raise _uncertain() from None
            raise SkillenaiError("Connection failed.") from None
        except (ValueError, RecursionError):
            if dispatched:
                raise _uncertain() from None
            raise SkillenaiError("Invalid response.") from None
        finally:
            connection.close()
        if key or method != "GET" or attempt or status not in _TRANSIENT:
            raise SkillenaiError("Request failed.", status)
        time.sleep(wait)
    raise AssertionError("unreachable")


class Client:
    """Keys are resolved lazily. Anonymous calls never load credentials."""

    def __init__(self, api_key: str | None = None, *, app_token: str | None = None):
        self._key = api_key
        self._token = app_token

    def call(self, operation: str, *, params: Object | None = None, body: Object | None = None,
             approved: bool = False, authenticated: bool = False,
             idempotency_key: str | None = None) -> Object | list | None:
        """Call one reviewed operation. Only set approved after explicit user consent."""
        op = describe(operation)
        if op["approvalRequired"] and approved is not True:
            raise SkillenaiError("Review the operation, cost and consequences with the owner first.")
        if params is not None and not isinstance(params, dict):
            raise SkillenaiError("Expected a parameter object.")
        security = op["security"]
        anonymous = not security or ({} in security and authenticated is False)
        if type(authenticated) is not bool or (authenticated and not security):
            raise SkillenaiError("Unsupported authentication choice.")
        if anonymous and operation == "listPosts" and params and params.get("mine"):
            raise SkillenaiError("Choose authenticated access to read your own posts.")
        try:
            route = target(operation, op, dict(params or {}))
            check_body(operation, op, body, idempotency_key)
            payload = json.dumps(body, ensure_ascii=False, allow_nan=False).encode() if body is not None else None
        except (TypeError, ValueError, RecursionError):
            raise SkillenaiError("Invalid request.") from None
        credential = None
        bearer = False
        if not anonymous:
            product = op["path"].startswith("/v1/")
            if self._token is not None and not product:
                if not any("AppOAuth" in s for s in security):
                    raise SkillenaiError("This operation cannot use an app token.")
                if not isinstance(self._token, str) or not re.fullmatch(r"[A-Za-z0-9._~+/-]+=*", self._token):
                    raise SkillenaiError("Invalid app access token.")
                credential, bearer = self._token, True
            else:
                if not any(("SkillenaiKey" if product else "AppKey") in s for s in security):
                    raise SkillenaiError("Unsupported key authentication.")
                credential = self._data_key() if product else _credential(self._key)
        return _request(op["server"].removeprefix("https://"), route, payload, credential,
                        method=op["method"], bearer=bearer, retry_id=idempotency_key)

    def _data_key(self) -> str:
        if self._token is not None and self._key is None:
            raise SkillenaiError("Supply a separate Data Products key.")
        return _credential(self._key)

    def _call(self, name: str, segment: str = "", *, body: Object | None = None,
              **params: Any) -> Object:
        op = OPERATIONS[name]
        path = op.path
        if "{" in path:
            if not isinstance(segment, str) or not re.fullmatch("[A-Za-z0-9_-]+", segment):
                raise SkillenaiError("Invalid path parameter.")
            if name == "get_talent_aggregation" and segment == "endpoints":
                raise SkillenaiError("Use list-talent-aggregations for the catalog.")
            path = path.split("{")[0] + segment
        if params.keys() - set(op.query.split()):
            raise SkillenaiError("Unsupported parameter.")
        if name == "query_dataset":
            if params.get("offset") and not params.get("edition"):
                raise SkillenaiError("Pin an edition for later pages.")
            for field in ("filter", "field", "sort"):
                if params.get(field) is not None and not isinstance(params[field], list):
                    raise SkillenaiError("Expected a list of strings.")
        if params:
            query = urlencode({k: v for k, v in params.items() if v is not None}, doseq=True)
            if query:
                path += "?" + query
        if (op.body and not isinstance(body, dict)) or (not op.body and body is not None):
            raise SkillenaiError("Expected a JSON object for POST only.")
        try:
            payload = json.dumps(body, allow_nan=False).encode() if body is not None else None
        except (TypeError, ValueError, RecursionError):
            raise SkillenaiError("Invalid JSON request.") from None
        host = "skillenai.com" if path.startswith("/api/public/") else "api.skillenai.com"
        result = _request(host, path, payload, None if op.anonymous else self._data_key(), method=op.method)
        if not isinstance(result, dict):
            if not op.anonymous:
                raise _uncertain()
            raise SkillenaiError("Unexpected response.")
        return result

    def search_catalog(self, query: str | None = None) -> Object:
        return self._call("search_catalog", query=query)

    def get_dataset(self, slug: str, *, edition: str | None = None) -> Object:
        return self._call("get_dataset", slug, edition=edition)

    def get_health(self) -> Object:
        return self._call("get_health")

    def get_version(self) -> Object:
        return self._call("get_version")

    def list_datasets(self) -> Object:
        return self._call("list_datasets")

    def query_dataset(self, slug: str, *, edition: str | None = None, table: str = "data",
                      filter: list[str] | None = None, field: list[str] | None = None,
                      sort: list[str] | None = None, offset: int = 0, limit: int = 100) -> Object:
        """Request one page. Pin the edition before using a nonzero offset."""
        return self._call("query_dataset", slug, edition=edition, table=table, filter=filter,
                          field=field, sort=sort, offset=offset, limit=limit)

    def list_projections(self) -> Object:
        return self._call("list_projections")

    def get_projection(self, projection: str) -> Object:
        return self._call("get_projection", projection)

    def get_counts(self, *, start_date: str | None = None, end_date: str | None = None) -> Object:
        return self._call("get_counts", start_date=start_date, end_date=end_date)

    def get_entity_cooccurrence(self, *, start_date: str | None = None,
                                end_date: str | None = None, limit: int = 20) -> Object:
        return self._call("get_entity_cooccurrence", start_date=start_date, end_date=end_date, limit=limit)

    def get_topic_trends(self, *, start_date: str | None = None, end_date: str | None = None,
                         limit: int = 20) -> Object:
        return self._call("get_topic_trends", start_date=start_date, end_date=end_date, limit=limit)

    def get_skills_by_role(self, role: str | None = None) -> Object:
        return self._call("get_skills_by_role", role=role)

    def list_talent_aggregations(self) -> Object:
        return self._call("list_talent_aggregations")

    def get_talent_aggregation(self, endpoint_name: str, *, offset: int = 0, limit: int = 100,
                               **filters: str | bool | int) -> Object:
        return self._call("get_talent_aggregation", endpoint_name, limit=limit, offset=offset, **filters)

    def search_jobs(self, query: str = "", **options: Any) -> Object:
        return self._call("search_jobs", body={"query": query, **options})

    def resolve_entities(self, names: list[dict[str, str]], *, limit: int = 5,
                         mode: Literal["exact", "fts", "auto"] = "auto") -> Object:
        return self._call("resolve_entities", body={"names": names, "limit": limit, "mode": mode})

    def query_sql(self, sql: str, *, params: list[Any] | None = None, limit: int = 1000,
                  timeout: int = 10) -> Object:
        return self._call("query_sql", body={"sql": sql, "params": params, "limit": limit, "timeout": timeout})

    def query_athena(self, sql: str, *, max_rows: int = 1000) -> Object:
        return self._call("query_athena", body={"sql": sql, "max_rows": max_rows})

    def query_graph(self, cypher: str, *, params: Object | None = None, limit: int = 100,
                    timeout: int = 10) -> Object:
        return self._call("query_graph", body={"cypher": cypher, "params": params, "limit": limit, "timeout": timeout})

    def query_search(self, query: Object, *, indices: list[str] | None = None) -> Object:
        return self._call("query_search", body={"query": query, "indices": indices})

    def download(self, slug: str, output: str | Path, *,
                 format: Literal["csv.gz", "parquet"] = "csv.gz", edition: str | None = None) -> Object:
        """Save the selected edition to a new file and return its public metadata."""
        if format not in ("csv.gz", "parquet"):
            raise SkillenaiError("Unsupported download format.")
        metadata = self.get_dataset(slug, edition=edition)
        url = metadata.get("csvGzip" if format == "csv.gz" else "parquet")
        prefix = f"https://skillenai.com/data/datasets/{slug}/"
        suffix = f"/downloads/data.{format}"
        if not isinstance(url, str) or not url.startswith(prefix) or not url.endswith(suffix):
            raise SkillenaiError("Unexpected download URL.")
        selected = url[len(prefix):-len(suffix)]
        if edition is not None and edition != selected:
            raise SkillenaiError("Unexpected download edition.")
        edition = selected
        if not re.fullmatch("[a-z0-9]+(-[a-z0-9]+)*", edition):
            raise SkillenaiError("Invalid edition.")
        path = f"/releases/{slug}/{edition}/data.{format}"
        try:
            _save(url.removeprefix("https://skillenai.com"), path, Path(output))
        except FileExistsError:
            raise SkillenaiError("Choose a new output file.") from None
        except (OSError, HTTPException, ValueError):
            raise SkillenaiError("Download failed.") from None
        return metadata


def _save(source: str, path: str, output: Path) -> None:
    import tempfile

    if os.path.lexists(output):
        raise FileExistsError
    cdn = "d1pnyp5892uljr.cloudfront.net"
    for host, target in [("skillenai.com", source), (cdn, path)]:
        connection = HTTPSConnection(host, timeout=60)
        try:
            connection.request("GET", target, headers={"User-Agent": _USER_AGENT})
            with connection.getresponse() as response:
                if response.status == 307 and host == "skillenai.com":
                    if response.getheader("Location") != f"https://{cdn}{path}":
                        raise SkillenaiError("Unexpected download redirect.")
                    continue
                if response.status != 200:
                    raise SkillenaiError("Download failed.", response.status)
                # Exclusive publication on the same filesystem avoids replacing a file
                # or exposing a partial result if a transfer fails.
                with tempfile.NamedTemporaryFile(dir=output.parent) as stream:
                    magic = b"PAR1" if path.endswith(".parquet") else b"\x1f\x8b"
                    total = 0
                    while chunk := response.read(1024 * 1024):
                        if not total and not chunk.startswith(magic):
                            raise SkillenaiError("Unexpected file format.")
                        total += len(chunk)
                        if total > 2 * 1024**3:
                            raise SkillenaiError("Download exceeds 2 GiB.")
                        stream.write(chunk)
                    if not total or response.length:
                        raise SkillenaiError("Incomplete download.")
                    stream.flush()
                    os.link(stream.name, output)
                return
        finally:
            connection.close()
