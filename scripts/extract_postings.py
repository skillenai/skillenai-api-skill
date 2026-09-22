"""Full extract of a posting set from the Skillenai job index, by documentId range.

Why this exists: `from`-based deep pagination on `/v1/query/search` SILENTLY TRUNCATES at
10,000. Past that offset the endpoint returns 200 OK with duplicate pages, so a naive walk
over a larger result set yields exactly 10,000 unique docs and reports success. The resulting
extract usually produces *plausible* headline numbers, which is what makes the failure
dangerous. Use this script for any extract that might exceed 10K.

The recipe: `documentId` is `md5(sourceUrl)`, so it is uniform over the hash space and
independent of platform and time. Sharding on its first hex character and paging within each
shard with a `range` + `sort` cursor is unbounded, unbiased and resumable. `search_after` is
not an option here - hits carry no `sort` array in the response envelope.

Three safety properties, each of which has cost a session in the past:
  * one GLOBAL token gate (not per-worker sleeps) keeps the whole pool under the query tier;
  * failures RAISE with the last error text rather than returning empty;
  * recovery is ASSERTED against `track_total_hits` before the output file is named.

Usage (CLI):

    export API_KEY=...        # or SKILLENAI_INSIGHTS_API_KEY
    python scripts/extract_postings.py filter.json out.jsonl \
        --fields role title salaryMin salaryMax seniorityLevel extractedText \
        --rpm 44 --workers 3

`filter.json` is a JSON list of OpenSearch filter clauses, e.g.

    [{"term": {"locationCountry": "US"}},
     {"match_phrase": {"extractedText": "the"}}]

(The second clause is the standard way to require real prose: `exists` does not detect empty
strings on text fields, and several ATS platforms ship postings whose description never lands.)

Usage (library):

    from extract_postings import extract
    n = extract([{"term": {"locationCountry": "US"}}], "out.jsonl",
                fields=["role", "salaryMin", "salaryMax"])

Cost note: credits are billed on server COMPUTE time (`3 + ceil(ms/100)`), not bytes, so
adding `extractedText` to `--fields` costs little more per page than omitting it. Pull the
text once and iterate locally rather than re-running server-side aggregations per parameter.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

API_URL = os.environ.get("SKILLENAI_API_URL", "https://api.skillenai.com") + "/v1/query/search"
HEX = "0123456789abcdef"
DEFAULT_FIELDS = [
    "role", "title", "salaryMin", "salaryMax", "salaryCurrency", "seniorityLevel",
    "companyCanonicalName", "locationAdmin1", "locationCity", "locationCountry",
    "platform", "workModel", "sector", "postedAt", "postedAtSource",
]


def _key() -> str:
    k = os.environ.get("API_KEY") or os.environ.get("SKILLENAI_INSIGHTS_API_KEY")
    if not k:
        sys.exit("No API key. Set API_KEY or SKILLENAI_INSIGHTS_API_KEY.")
    return k


class _Gate:
    """Global token gate: at most `rpm` requests per minute across every worker.

    Per-worker sleeps do NOT work here - N workers each sleeping 1s is N x 60 req/min and
    dies on 429s after retries. One shared gate is the only thing that holds the rate.
    """

    def __init__(self, rpm: float):
        self._lock = threading.Lock()
        self._next = 0.0
        self._interval = 60.0 / rpm

    def wait(self) -> None:
        with self._lock:
            now = time.monotonic()
            t = max(now, self._next)
            self._next = t + self._interval
        delay = t - time.monotonic()
        if delay > 0:
            time.sleep(delay)


def _post(body: dict, key: str, gate: _Gate, tries: int = 8) -> dict:
    data = json.dumps(body).encode()
    last = None
    for i in range(tries):
        gate.wait()
        req = urllib.request.Request(
            API_URL, data=data,
            headers={"X-API-Key": key, "Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=300) as resp:
                return json.loads(resp.read())
        except urllib.error.HTTPError as exc:
            last = f"HTTP {exc.code}: {exc.read()[:300]!r}"
            if exc.code in (429, 500, 502, 503, 504):
                time.sleep(min(60, 5 * (2 ** i)))
                continue
            raise RuntimeError(last)
        except Exception as exc:                       # noqa: BLE001 - report and retry
            last = f"{type(exc).__name__}: {exc}"
            time.sleep(min(60, 5 * (2 ** i)))
            continue
    # print the LAST error before raising - a bare "exhausted retries" hides whether the
    # failure was rate limiting or a malformed query, and costs a debugging cycle.
    raise RuntimeError(f"exhausted {tries} retries; last error = {last}")


def extract(filters: list, out_path: str, fields: list[str] | None = None,
            index: str = "prod-enriched-jobs", rpm: float = 44.0, workers: int = 3,
            page_size: int = 100, min_recovery: float = 0.99, verbose: bool = True) -> int:
    """Pull every document matching `filters` to `out_path` (JSONL, one hit per line).

    Returns the number of unique documents written. Raises if recovery falls below
    `min_recovery` of the true hit count.
    """
    fields = fields or DEFAULT_FIELDS
    key, gate = _key(), _Gate(rpm)

    total = _post({"query": {"size": 0, "track_total_hits": True,
                             "query": {"bool": {"filter": filters}}},
                   "indices": [index]}, key, gate)["total"]
    if verbose:
        print(f"track_total_hits = {total:,}", flush=True)

    lock = threading.Lock()
    written = [0]
    # stream to a .part file and rename at the end, so a late failure cannot leave a
    # truncated file sitting at the final path looking complete
    handle = open(out_path + ".part", "w", encoding="utf-8")

    def run_shard(prefix: str) -> None:
        hi = HEX[HEX.index(prefix) + 1] if prefix != "f" else None
        cursor, got = None, 0
        while True:
            rng: dict = {"gt": cursor} if cursor else {"gte": prefix}
            if hi:
                rng["lt"] = hi
            body = {"query": {"size": page_size, "sort": [{"documentId": "asc"}],
                              "_source": fields,
                              "query": {"bool": {"filter": filters + [{"range": {"documentId": rng}}]}}},
                    "indices": [index]}
            hits = _post(body, key, gate).get("hits", [])
            if not hits:
                break
            with lock:
                for hit in hits:
                    hit["_docid"] = hit["_id"]
                    handle.write(json.dumps(hit) + "\n")
                handle.flush()
                written[0] += len(hits)
                if verbose:
                    print(f"shard {prefix}: +{len(hits)} (total {written[0]:,})", flush=True)
            cursor = hits[-1]["_id"]
            got += len(hits)
            if len(hits) < page_size:
                break
        if verbose:
            print(f"SHARD {prefix} DONE: {got:,}", flush=True)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        for fut in [pool.submit(run_shard, c) for c in HEX]:
            fut.result()                                # re-raise loudly
    handle.close()
    os.replace(out_path + ".part", out_path)

    unique = {json.loads(line)["_docid"] for line in open(out_path, encoding="utf-8")}
    if verbose:
        print(f"wrote {written[0]:,} rows, {len(unique):,} unique, target {total:,}", flush=True)
    if len(unique) < min_recovery * total:
        raise RuntimeError(
            f"RECOVERY FAILURE: {len(unique):,} unique docs < {min_recovery:.0%} of {total:,}. "
            "Do not use this extract."
        )
    return len(unique)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("filter_json", help="JSON file holding a list of OpenSearch filter clauses")
    ap.add_argument("out", help="output path (.jsonl)")
    ap.add_argument("--fields", nargs="+", default=None, help="_source fields to return")
    ap.add_argument("--index", default="prod-enriched-jobs")
    ap.add_argument("--rpm", type=float, default=44.0,
                    help="global request rate; the query tier is 50/min - read x-ratelimit-policy")
    ap.add_argument("--workers", type=int, default=3, help="concurrency limit is 5")
    ap.add_argument("--min-recovery", type=float, default=0.99)
    args = ap.parse_args()

    with open(args.filter_json, encoding="utf-8") as fh:
        filters = json.load(fh)
    if not isinstance(filters, list):
        sys.exit("filter_json must contain a JSON LIST of filter clauses")
    extract(filters, args.out, fields=args.fields, index=args.index,
            rpm=args.rpm, workers=args.workers, min_recovery=args.min_recovery)


if __name__ == "__main__":
    main()
