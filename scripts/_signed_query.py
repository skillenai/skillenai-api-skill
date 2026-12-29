"""One authenticated attempt per query. Legacy retry arguments are ignored."""

import json
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class QueryError(RuntimeError):
    def __init__(self, reason="Incomplete query response"):
        super().__init__(f"{reason}. Do not retry automatically. Check usage before another request.")


def signed_json(url, key, *, body=None, params=None, timeout=90):
    """Do not expose the signed URL, request data or server error body."""
    try:
        if urlsplit(url).scheme not in ("https", "http"):
            raise QueryError("Expected an HTTP API endpoint")
        if params:
            url += "?" + urlencode({k: v for k, v in params.items() if v is not None}, doseq=True)
        req = Request(url, data=json.dumps(body).encode() if body is not None else None,
                      headers={"X-API-Key": key, "Content-Type": "application/json",
                               "User-Agent": "skillenai-python"})
        with build_opener(_NoRedirect()).open(req, timeout=timeout) as response:
            if response.status != 200:
                raise QueryError(f"HTTP {response.status}")
            result = json.load(response)
    except HTTPError as exc:
        exc.close()
        raise QueryError(f"HTTP {exc.code}") from None
    except (OSError, HTTPException, ValueError, TypeError):
        raise QueryError("Query outcome unknown") from None
    if not isinstance(result, dict) or not result or result.get("timed_out") or "error" in result:
        raise QueryError()
    return result


def records(result, field):
    rows = result.get(field)
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise QueryError()
    return rows


def search_once(url, key, body, *, timeout=90):
    result = signed_json(f"{url}/v1/query/search", key, body=body, timeout=timeout)
    if type(result.get("total")) is not int or result["total"] < 0:
        raise QueryError()
    # A missing aggregation must not be reported as a measured zero.
    aggs = result.get("aggregations")
    for name, spec in body["query"].get("aggs", {}).items():
        if not isinstance(aggs, dict) or not isinstance(aggs.get(name), dict):
            raise QueryError()
        agg = aggs[name]
        if "filters" in spec:
            buckets = agg.get("buckets")
            if not isinstance(buckets, dict):
                raise QueryError()
            for label in spec["filters"]["filters"]:
                bucket = buckets.get(label)
                if (not isinstance(bucket, dict) or type(bucket.get("doc_count")) is not int
                        or bucket["doc_count"] < 0):
                    raise QueryError()
        elif "filter" in spec:
            for nested in spec["aggs"]:
                if not isinstance(agg.get(nested), dict):
                    raise QueryError()
                records(agg[nested], "buckets")
        else:
            records(agg, "buckets")
    return result
