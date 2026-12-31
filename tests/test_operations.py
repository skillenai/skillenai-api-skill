"""Offline projection, consent and transport checks for every public operation."""
import io
import json
import re
from http.client import IncompleteRead
from unittest.mock import MagicMock
from urllib.parse import urlsplit

import pytest

from skillenai import Client, SkillenaiError, describe
from skillenai._operations import OPERATIONS
from skillenai.cli import main


KEY = "example_local_fixture"
TOKEN = "local.fixture.token"
RETRY = "11223344-1122-4455-9911-112233445566"
IDS = describe()


@pytest.fixture(autouse=True)
def transport(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("SKILLENAI_API_KEY", KEY)
    monkeypatch.setenv("APP_URL", "https://example.invalid")
    monkeypatch.setenv("API_URL", "https://example.invalid")
    monkeypatch.delenv("SKILLENAI_APP_TOKEN", raising=False)
    mock = MagicMock()
    response = mock.return_value.getresponse.return_value
    response.__enter__.return_value = response
    response.status = 200
    response.length = 0
    response.getheader.return_value = None
    response.read.return_value = b'{"ok":true}'
    monkeypatch.setattr("skillenai.client.HTTPSConnection", mock)
    monkeypatch.setattr("skillenai.client.time.sleep", MagicMock())
    return mock


def request(op):
    """Synthetic values exercise transport shape, not server business validation."""
    result = {"params": {k: "example" for k in re.findall(r"{(\w+)}", op["path"])}}
    for k in op.get("requiredQuery", []):
        result["params"][k] = "example"
    if "confirmed" in op.get("query", []):
        result["params"]["confirmed"] = True
    if "requiredBody" in op:
        result["body"] = dict.fromkeys(op["requiredBody"], True)
        if op["path"].endswith("/alerts"):
            result["body"]["is_active"] = False
    if op.get("idempotencyKey"):
        result["idempotency_key"] = RETRY
    return result


@pytest.mark.parametrize("name", IDS)
def test_operation(name, transport, monkeypatch, capsys, tmp_path):
    op = IDS[name]
    payload = request(op)
    cmd = ["call", name, "--stdin"]
    if op["method"] != "GET" or (op["path"].startswith("/v1/") and name != "getHealth"):
        with pytest.raises(SkillenaiError):
            Client().call(name, **payload)
        cmd.append("--approve")
    if name == "presignUpload":
        cmd += ["--private-output", str(tmp_path / "signed")]
    if op.get("idempotencyKey"):
        with pytest.raises(SkillenaiError):
            Client().call(name, approved=True, **{**payload, "idempotency_key": "invalid"})
    transport.assert_not_called()
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(payload)))
    assert main(cmd) == 0
    output = capsys.readouterr()
    if name == "presignUpload":
        assert not output.out
        assert (tmp_path / "signed").stat().st_mode & 0o777 == 0o600
    else:
        assert json.loads(output.out) == {"ok": True}
    assert transport.call_count == 1
    method, path, body, headers = transport.return_value.request.call_args.args
    assert transport.call_args.args[0] == ("api.skillenai.com" if op["path"].startswith("/v1/") else "skillenai.com")
    assert method == op["method"] and urlsplit(path).path == op["path"].format(**payload["params"])
    assert (json.loads(body) if body else None) == payload.get("body")
    assert headers.get("Idempotency-Key") == payload.get("idempotency_key")
    assert headers.get("X-API-Key") == (KEY if op["security"] and {} not in op["security"] else None)
    assert "Authorization" not in headers and KEY not in path
    if any("AppOAuth" in scheme for scheme in op["security"]):
        Client(app_token=TOKEN).call(name, approved=True, authenticated=True, **payload)
        headers = transport.return_value.request.call_args.args[3]
        assert headers["Authorization"] == "Bearer " + TOKEN and "X-API-Key" not in headers
    elif op["security"]:
        with pytest.raises(SkillenaiError):
            Client(app_token=TOKEN).call(name, approved=True, **payload)
        assert transport.call_count == 1


def test_discovery_and_legacy_alignment(transport):
    assert len(IDS) == 73
    assert not any("/planning/learning" in op["path"] for op in IDS.values())
    for name, op in OPERATIONS.items():
        first, *rest = name.split("_")
        record = describe(first + "".join(x.title() for x in rest))
        assert (record["method"], record["path"]) == (op.method, op.path)
        assert record.get("query", []) == op.query.split()
        assert op.anonymous == (not record["security"])
    assert "getAgentUsage" not in IDS
    assert all("x-app-grants" not in op and "x-app-grant-alternatives" not in op for op in IDS.values())
    assert sum("x-user-confirmation" in o for o in IDS.values()) == 6
    assert describe("publishPost")["x-user-confirmation"]["required"] is True
    describe("listAlerts")["security"].clear()
    assert describe("listAlerts")["security"]
    transport.assert_not_called()


def test_anonymous_and_optional_posts(transport, monkeypatch):
    monkeypatch.delenv("SKILLENAI_API_KEY")
    Client().get_dataset("example", edition="v1")
    assert transport.return_value.request.call_args.args[1] == "/api/public/datasets/example?edition=v1"
    Client(app_token=TOKEN).call("getPost", params={"reference": "public"})
    assert "Authorization" not in transport.return_value.request.call_args.args[3]
    with pytest.raises(SkillenaiError):
        Client().call("listPosts", params={"mine": True})
    Client(api_key=KEY).call("listPosts", params={"mine": True}, authenticated=True)
    assert transport.return_value.request.call_args.args[3]["X-API-Key"] == KEY
    with pytest.raises(SkillenaiError):
        Client(app_token=TOKEN).list_datasets()


def test_no_key_or_credential_echo(transport, capsys, monkeypatch):
    monkeypatch.setenv("SKILLENAI_APP_TOKEN", TOKEN)
    transport.return_value.getresponse.return_value.read.return_value = json.dumps({"value": TOKEN}).encode()
    assert main(["call", "listInterviews", "--oauth"]) == 2
    assert TOKEN not in str(capsys.readouterr())
    assert main(["call", "listDatasets", "--oauth"]) == 2
    assert main(["call", "presignUpload", "--approve"]) == 2
    assert transport.call_count == 1


@pytest.mark.parametrize("name,params", [
    ("getResearchReport", {}), ("getDataset", {"slug": "../private"}),
    ("getDataset", {"slug": "abc", "key": KEY}), ("deleteTextInterview", {"session_id": "abc"}),
    ("getTalentAggregation", {"endpoint_name": "endpoints"}),
    ("queryDataset", {"slug": "test", "offset": 5}),
    ("getPost", {"reference": "foo%2Fbar"}), ("https://example.invalid", {}),
])
def test_reject_unknown_input(transport, name, params):
    with pytest.raises(SkillenaiError):
        Client().call(name, params=params, approved=True)
    transport.assert_not_called()


def test_confirmation_and_retry(transport):
    client = Client()
    for op in ("sendInterviewTurn", "analyzeJobFit", "scoreResume", "createAlert"):
        args = request(IDS[op])
        if op == "createAlert":
            del args["body"]["is_active"]
        else:
            args["body"]["confirmed"] = "true"
        with pytest.raises(SkillenaiError):
            client.call(op, approved=True, **args)
    transport.assert_not_called()
    with pytest.raises(SkillenaiError):
        client.call("getAgentUsage", params={"retry_id": RETRY})
    transport.assert_not_called()


@pytest.mark.parametrize("status", [204, 301, 307, 401, 402, 403, 408, 409, 413, 429, 503])
def test_no_paid_replay(status, transport, monkeypatch, capsys):
    response = transport.return_value.getresponse.return_value
    response.status = status
    response.read.return_value = KEY.encode()
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(request(IDS["sendInterviewTurn"]))))
    assert main(["call", "sendInterviewTurn", "--stdin", "--approve"]) == 1
    out = capsys.readouterr()
    assert not out.out and KEY not in out.err and json.loads(out.err)["status"] == status
    assert json.loads(out.err).get("outcome_unknown", False) is (status in {204, 408, 503})
    if status in {402, 413}:
        assert "hint" in json.loads(out.err)
    assert transport.call_count == 1


def test_response_shapes(transport):
    response = transport.return_value.getresponse.return_value
    response.read.return_value = b'[{"id":1}]'
    assert Client().call("listInterviews") == [{"id": 1}]
    response.status = 204
    assert Client().call("deleteAlert", params={"alert_id": "example"}, approved=True) is None
    response.status = 201
    response.read.return_value = b'{"id":"example"}'
    assert Client().call("createPost", approved=True, body={"title": "Sample", "category": "example"}) == {"id": "example"}


def test_content_credentials(transport):
    content = {name: op for name, op in IDS.items() if op["path"].startswith("/api/backend/content/")}
    assert {name for name, op in content.items() if "x-user-confirmation" in op} == {
        "createPost", "updatePost", "deletePost", "publishPost", "unpublishPost", "presignUpload",
    }
    for name, op in content.items():
        if name in {"getPost", "listPosts"}:
            assert op["security"] == [{}, {"AppKey": []}, {"AppOAuth": ["account"]}]
        elif op["method"] == "GET":
            assert op["security"] == []
        else:
            assert op["security"] == [{"AppKey": []}]
            with pytest.raises(SkillenaiError, match="cannot use an app token"):
                Client(app_token=TOKEN).call(name, approved=True, **request(op))
    transport.assert_not_called()


def test_publication_and_recurring_cost_consent():
    assert "Approval publishes" in describe("createPost")["description"]
    assert "notifying administrators" in describe("createPost")["description"]
    for operation in ("updatePost", "deletePost"):
        guidance = describe(operation)["description"]
        assert "Published or dated" in guidance and "publishing rights" in guidance
    update = describe("updatePost")["description"]
    assert "Explicit null unpublishes" in update and "publish immediately" in update
    assert "assets can be public" in describe("presignUpload")["description"]
    assert "Active schedules consume credits" in describe("createAlert")["description"]


@pytest.mark.parametrize("name,seconds", [
    ("scoreResume", 40), ("scoreResume", 115),
    ("analyzeJobFit", 55), ("sendInterviewTurn", 55),
])
def test_slow_success(name, seconds, transport):
    connection = transport.return_value

    def delayed():
        timeout = transport.call_args.kwargs["timeout"]
        if connection.sock.settimeout.called:
            timeout = connection.sock.settimeout.call_args.args[0]
        if seconds >= timeout:
            raise TimeoutError()
        return connection.getresponse.return_value

    connection.getresponse.side_effect = delayed
    assert Client().call(name, approved=True, **request(IDS[name])) == {"ok": True}
    assert transport.call_args.kwargs["timeout"] == 30
    connection.request.assert_called_once()
    connection.getresponse.assert_called_once()


@pytest.mark.parametrize("name", ["scoreResume", "createAlert", "deleteAlert"])
@pytest.mark.parametrize("stage", ["send", "headers", "read", "truncated", "json"])
def test_uncertain_outcome(name, stage, transport):
    connection = transport.return_value
    response = connection.getresponse.return_value
    if stage == "send":
        connection.request.side_effect = BrokenPipeError(KEY)
    elif stage == "headers":
        connection.getresponse.side_effect = TimeoutError(KEY)
    elif stage == "read":
        response.read.side_effect = IncompleteRead(KEY.encode())
    elif stage == "truncated":
        response.length = 1
    else:
        response.read.return_value = KEY.encode()
    with pytest.raises(SkillenaiError) as failure:
        Client().call(name, approved=True, **request(IDS[name]))
    error = failure.value
    assert error.outcome_unknown and KEY not in str(error)
    assert all(word in str(error) for word in ("Do not retry", "saved state", "usage"))
    connection.request.assert_called_once()
    connection.close.assert_called_once()


def test_connect_failure_before_dispatch(transport):
    connection = transport.return_value
    connection.connect.side_effect = TimeoutError(KEY)
    with pytest.raises(SkillenaiError) as failure:
        Client().call("scoreResume", approved=True, **request(IDS["scoreResume"]))
    assert not failure.value.outcome_unknown and KEY not in str(failure.value)
    connection.request.assert_not_called()


@pytest.mark.parametrize("private", [False, True])
@pytest.mark.parametrize("failure", ["write", "flush"])
def test_lost_output_after_success(private, failure, transport, monkeypatch, capsys):
    stream = MagicMock()
    getattr(stream, failure).side_effect = BrokenPipeError(KEY)
    cmd = ["call", "scoreResume", "--approve", "--stdin"]
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(request(IDS["scoreResume"]))))
    with monkeypatch.context() as patch:
        if private:
            cmd += ["--private-output", "example"]
            fake_os = MagicMock()
            fake_os.fdopen.return_value.__enter__.return_value = stream
            patch.setattr("skillenai.cli.os", fake_os)
        else:
            patch.setattr("sys.stdout", stream)
        assert main(cmd) == 2
    error = json.loads(capsys.readouterr().err)
    assert error["output_failed"] and "outcome_unknown" not in error
    assert KEY not in str(error) and "Do not retry" in error["error"]
    assert "saved state" in error["error"] and "usage" in error["error"]
    transport.return_value.request.assert_called_once()


def test_closed_pipe_preserves_cli_error():
    import os
    import subprocess
    import sys

    script = """
import sys
from unittest.mock import patch
from skillenai.cli import main
with patch('skillenai.cli._call', return_value={'ok': True}):
    sys.exit(main(['call', 'scoreResume', '--approve']))
"""
    read_fd, write_fd = os.pipe()
    os.close(read_fd)
    with os.fdopen(write_fd, "wb") as sink:
        proc = subprocess.run([sys.executable, "-c", script], stdout=sink,
                              stderr=subprocess.PIPE, env={**os.environ, "PYTHONPATH": "src"})
    assert proc.returncode == 2
    assert json.loads(proc.stderr)["output_failed"] is True


def test_alert_guide_jobs_preview_and_paused_schedule(transport):
    from math import ceil
    from pathlib import Path

    guide = (Path(__file__).resolve().parents[1] / "docs/endpoints/alerts.md").read_text()
    source, delivery, preview, result, create, _ = [
        json.loads(block) for block in re.findall(r"```json\n(.*?)\n```", guide, re.S)
    ]
    assert source["endpoint"] == IDS["searchJobs"]["path"]
    assert create["source_query"] == preview["source_query"]
    assert create["delivery_config"] == preview["delivery_config"] == delivery
    assert create["is_active"] is False
    for query in (source, preview["source_query"]):
        assert query["endpoint"] == source["endpoint"]
        payload = query["payload"]
        assert set(payload) <= {"query", "seniority", "size", "min_salary"}
        assert 1 <= payload["size"] <= 200
    assert result["item_count"] == len(result["items"]) == 1
    assert result["rendered"]["subject"] == f"Skillenai alert: 1 new result for {preview['name']}"
    limit = 15
    assert "min(2 + ceil(took_ms / 100), 15)" in guide and "2,700 ms" in guide
    assert result["credits"] == {
        "used": min(2 + ceil(2700 / 100), limit), "remaining": None, "formula": None,
    }
    assert create["schedule_cadence_seconds"] == 86400
    assert f"{30 * limit} credits" in guide
    client = Client(api_key=KEY)
    for name, body in [("previewAlert", preview), ("createAlert", create)]:
        op = IDS[name]
        assert set(op["requiredBody"]) <= body.keys()
        kwargs = {"idempotency_key": RETRY} if name == "previewAlert" else {}
        client.call(name, body=body, approved=True, **kwargs)
        method, path, encoded, headers = transport.return_value.request.call_args.args
        assert (method, path, json.loads(encoded)) == ("POST", op["path"], body)
        assert headers.get("Idempotency-Key") == kwargs.get("idempotency_key")
