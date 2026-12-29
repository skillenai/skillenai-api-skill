"""Count actual helper attempts without issuing network requests."""
import io
import json
from urllib.error import HTTPError
from urllib.request import OpenerDirector

import pytest

import _signed_query as wire
import author_aggregation as authors
import download_jobs_paginated as jobs
import eda_report as eda
import entity_bridge_analysis as bridge
import job_search
import skill_analysis
import trend_analysis
import mention_trends as mentions
import phrase_prevalence as phrases
import scholarly_blog_phrase_ratio as ratios
import skill_prevalence as skills
import talent_graph as graph


URL = "https://service.invalid"
KEY = "private-key"
LABEL = "private-input"
FILTER = {"filters": {"filters": {LABEL: {}}}}
QUERY = {"query": {"aggs": {"probes": FILTER}}}


@pytest.fixture
def transport(monkeypatch):
    attempted = []
    replies = []

    def send(self, req, *args, **kwargs):
        attempted.append(req)
        assert req.get_header("X-api-key") == KEY
        assert any(isinstance(handler, wire._NoRedirect) for handler in self.handlers)
        value = replies.pop(0)
        if isinstance(value, Exception):
            raise value
        if isinstance(value, int):
            raise HTTPError(req.full_url, value, LABEL, {}, io.BytesIO(KEY.encode()))
        result = io.BytesIO(value if isinstance(value, bytes) else json.dumps(value).encode())
        result.status = 200
        return result

    monkeypatch.setattr(OpenerDirector, "open", send)
    monkeypatch.setenv("API_URL", URL)
    monkeypatch.setenv("API_KEY", KEY)
    monkeypatch.setattr(bridge, "API_URL", URL)
    monkeypatch.setattr(bridge, "API_KEY", KEY)
    monkeypatch.setattr(graph, "get_config", lambda: (URL, KEY))
    return attempted, replies


@pytest.mark.parametrize("call", [
    lambda: job_search.resolve_skills(URL, KEY, [LABEL]),
    lambda: job_search.search_jobs(URL, KEY, {"query": LABEL}),
    lambda: skill_analysis.fetch_skills(URL, KEY, LABEL),
    lambda: trend_analysis.fetch_trends(URL, KEY),
    lambda: bridge.cypher(LABEL),
    lambda: jobs.api_search({"size": 5}, max_retries=9),
    lambda: ratios.phrase_count("news", LABEL, max_retries=7),
    lambda: mentions.post(URL, KEY, "news", QUERY["query"], tries=3),
    lambda: skills.search(URL, KEY, QUERY, retries=3),
    lambda: phrases.search(URL, KEY, QUERY, retries=3),
    lambda: authors.fetch_authors(URL, KEY, "news", [LABEL], [], "title", 50),
    lambda: graph.TalentGraph()._rows("sample", name=LABEL),
    lambda: graph.TalentGraph()._sql(LABEL),
    lambda: graph.TalentGraph().resolve([LABEL], "role"),
    lambda: graph.TalentGraph().resolve_family(LABEL, "role"),
])
@pytest.mark.parametrize("failure", [
    302, 307, 402, 429, 503, TimeoutError(LABEL), b"bad json", {}, {"timed_out": True},
])
def test_single_failure_stops_without_echoing_input(transport, call, failure, capsys):
    attempts, replies = transport
    replies.append(failure)
    with pytest.raises(wire.QueryError, match="Check usage") as exc:
        call()
    assert len(attempts) == 1
    assert KEY not in str(exc.value) and LABEL not in str(exc.value)
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("result", [
    {"total": 4}, {"total": 4, "aggregations": {}},
    {"total": 4, "aggregations": {"probes": {"buckets": {}}}},
    {"total": 4, "aggregations": {"probes": {"buckets": {LABEL: {}}}}},
])
def test_missing_aggregations_fail_immediately(transport, result):
    attempts, replies = transport
    replies.append(result)
    with pytest.raises(wire.QueryError):
        skills.search(URL, KEY, QUERY)
    assert len(attempts) == 1


def test_distinct_pages_and_count_zero_are_valid(transport):
    attempts, replies = transport
    replies.extend([
        {"total": 101, "hits": [{"source": {"documentId": str(i)}} for i in range(100)]},
        {"total": 101, "hits": [{"source": {"documentId": "100"}}]},
        {"total": 0, "hits": []},
    ])
    rows = jobs.fetch_segment("segment", {}, [], [], [], page_sleep=0)
    assert [r["documentId"] for r in rows] == list(map(str, range(101)))
    assert [json.loads(r.data)["query"]["from"] for r in attempts] == [0, 100]
    assert jobs.fetch_segment("empty", {}, [], [], [], page_sleep=0) == []


def test_no_partial_ratio_or_second_batch_after_failure(transport, tmp_path):
    attempts, replies = transport
    replies.extend([{"total": 1}, 429])
    report = tmp_path / "results.csv"
    with pytest.raises(wire.QueryError, match="429"):
        ratios.compute_ratios([LABEL, "another"], sleep=0, out_path=report)
    assert not report.exists()
    assert len(attempts) == 2
    assert json.loads(attempts[0].data)["indices"] != json.loads(attempts[1].data)["indices"]


def test_batches_continue_only_on_complete_results(transport):
    attempts, replies = transport
    concepts = {"first": "x", "second": "y"}
    for i, label in enumerate(concepts):
        buckets = {label: {"doc_count": i}}
        replies.append({"total": 7, "aggregations": {"concepts": {"buckets": buckets}}})
    assert phrases.run_index(URL, KEY, "news", concepts, "title", 1, {}, 0) == (
        7, {"first": 0, "second": 1})
    assert len(attempts) == 2 and attempts[0].data != attempts[1].data


def test_get_and_resolution(transport):
    attempts, replies = transport
    replies.extend([{"rows": []}, {"results": [{"name": LABEL, "candidates": [{"entity_id": "one"}]}]}])
    client = graph.TalentGraph()
    assert client._rows("sample", name=LABEL) == []
    assert client.resolve([LABEL], "role") == {LABEL: "one"}
    assert attempts[0].get_method() == "GET" and attempts[0].full_url.endswith("?name=" + LABEL)
    assert json.loads(attempts[1].data)["names"] == [{"name": LABEL, "entity_type": "role"}]


def test_report_stops_after_first_error(transport, capsys):
    attempts, replies = transport
    replies.extend([{"healthy": True}, 429])
    with pytest.raises(RuntimeError, match="429"):
        eda.collect_data(URL, KEY)
    assert len(attempts) == 2
    assert KEY not in capsys.readouterr().out


def test_dashboard_helpers_and_resolution(transport):
    attempts, replies = transport
    replies.extend([
        {"roles": []}, {"trends": []}, {"hits": [], "total": 0},
        {"results": [{"name": LABEL, "candidates": [{"entity_id": "id"}]}]},
        {"results": [{"matches": [{"entity_id": "id"}]}]},
        {"rows": [{"n": 1}]},
    ])
    assert skill_analysis.fetch_skills(URL, KEY, LABEL) is None
    assert trend_analysis.fetch_trends(URL, KEY) == []
    assert job_search.search_jobs(URL, KEY, {})["total"] == 0
    for _ in range(2):
        assert job_search.resolve_skills(URL, KEY, [LABEL]) == [{"entity_id": "id", "weight": 10.0}]
    assert bridge.bridge_docs("a", "b", "role", "skill") == 1
    assert len(attempts) == 6


def test_redirect_handler_never_builds_a_followup():
    assert wire._NoRedirect().redirect_request(None, None, 307, "", {}, URL) is None
