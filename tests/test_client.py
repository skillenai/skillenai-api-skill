"""Offline SDK, command and transport checks. Never use local credentials."""

import io
import json
from unittest.mock import MagicMock
from urllib.parse import parse_qs, urlsplit

import pytest

from skillenai import Client, SkillenaiError
from skillenai._operations import OPERATIONS
from skillenai.cli import main

KEY = "synthetic_key_for_local_tests"


def response(status=200, data=b'{"z": 2, "a": 1}', retry_after=None):
    reply = MagicMock(status=status, length=0)
    reply.__enter__.return_value = reply
    reply.read.return_value = data
    reply.getheader.return_value = retry_after
    return reply


@pytest.fixture(autouse=True)
def connection(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("SKILLENAI_API_KEY", KEY)
    monkeypatch.setenv("API_URL", "https://example.invalid")
    monkeypatch.setenv("APP_URL", "http://example.invalid")
    factory = MagicMock()
    factory.return_value.getresponse.return_value = response()
    monkeypatch.setattr("skillenai.client.HTTPSConnection", factory)
    monkeypatch.setattr("skillenai.client.time.sleep", MagicMock())
    return factory


@pytest.mark.parametrize("name", OPERATIONS)
def test_commands(name, connection, monkeypatch, capsys):
    operation = OPERATIONS[name]
    command = [name.replace("_", "-")]
    with pytest.raises(SystemExit) as exit:
        main(command + ["--help"])
    assert exit.value.code == 0
    assert operation.path in capsys.readouterr().out
    if operation.body:
        command.append("--stdin")
        monkeypatch.setattr("sys.stdin", io.StringIO(operation.body))
    if "{" in operation.path:
        command.append("sample")
    assert main(command) == 0
    assert capsys.readouterr().out == '{"a": 1, "z": 2}\n'
    host = connection.call_args.args[0]
    method, target, body, headers = connection.return_value.request.call_args.args
    public = name in {"get_health", "get_dataset", "search_catalog"}
    assert host == ("skillenai.com" if name in {"get_dataset", "search_catalog"} else "api.skillenai.com")
    assert (headers.get("X-API-Key"), method) == (None if public else KEY, operation.method)
    assert target == operation.path.format(slug="sample", projection="sample", endpoint_name="sample")
    assert KEY not in target
    assert body is None if not operation.body else json.loads(body) == json.loads(operation.body)
    assert callable(getattr(Client, name))


def test_method_shapes(connection):
    client = Client()
    for result in (
        client.search_catalog("energy"), client.get_dataset("test-edition"), client.get_health(),
        client.get_version(), client.list_datasets(), client.list_projections(),
        client.query_dataset("example"), client.get_projection("postgres"),
        client.get_counts(), client.get_entity_cooccurrence(), client.get_topic_trends(),
        client.get_skills_by_role("Analyst"), client.list_talent_aggregations(),
        client.get_talent_aggregation("role-flows", active=False), client.search_jobs("analyst"),
        client.resolve_entities([{"name": "Python"}]), client.query_sql("SELECT 1"),
        client.query_athena("SELECT 1"), client.query_graph("RETURN 1"),
        client.query_search({"query": {"match_all": {}}}),
    ):
        assert result["a"] == 1
    assert connection.call_count == 20


def test_query_parameters(connection):
    Client().query_dataset("sample", edition="v2", field=["a", "b"], offset=3,
                           filter=["a:eq:x&y", "b:lt:2"], sort=["-a", "b"])
    target = connection.return_value.request.call_args.args[1]
    assert parse_qs(urlsplit(target).query) == {
        "edition": ["v2"], "field": ["a", "b"], "offset": ["3"], "limit": ["100"],
        "table": ["data"], "filter": ["a:eq:x&y", "b:lt:2"], "sort": ["-a", "b"],
    }
    with pytest.raises(SkillenaiError):
        Client().query_dataset("sample", offset=10)
    assert connection.call_count == 1


def test_saved_credentials(monkeypatch, tmp_path, connection):
    monkeypatch.delenv("SKILLENAI_API_KEY")
    monkeypatch.setenv("API_KEY", "unrelated")
    (tmp_path / ".env").write_text("API_KEY=unrelated")
    Client().search_catalog()
    with pytest.raises(SkillenaiError):
        Client().list_datasets()
    folder = tmp_path / ".skillenai"
    folder.mkdir()
    (folder / ".env").write_text(f"API_KEY={KEY}\n")
    Client().list_datasets()
    assert connection.return_value.request.call_args.args[3]["X-API-Key"] == KEY


@pytest.mark.parametrize("segment", ["..", "//example.com", "a?x=2", "%2e", "/v1/health", "a\r\n"])
def test_path_boundaries(segment, connection):
    with pytest.raises(SkillenaiError):
        Client().get_projection(segment)
    connection.assert_not_called()


@pytest.mark.parametrize("command", [
    ["query-sql", "--stdin"], ["get-counts"], ["search-catalog"],
])
@pytest.mark.parametrize("status", [302, 401, 402, 429, 503])
def test_http_errors(command, status, monkeypatch, connection, capsys):
    monkeypatch.setattr("sys.stdin", io.StringIO('{"sql":"SELECT 1"}'))
    connection.return_value.getresponse.return_value = response(status, KEY.encode())
    assert main(command) == 1
    output = capsys.readouterr()
    assert not output.out
    error = json.loads(output.err)
    if command[0] != "search-catalog" and status == 503:
        assert error["outcome_unknown"] and error["status"] == status
        assert "receipts" in error["error"] and KEY not in output.err
    else:
        assert error == {"status": status, "error": "Request failed."}
    retries = command[0] == "search-catalog" and status in {429, 503}
    assert connection.call_count == 1 + int(retries)


def test_retry_after(connection):
    connection.return_value.getresponse.side_effect = [response(429, retry_after="1"), response()]
    assert Client().get_health()["a"] == 1
    connection.return_value.getresponse.side_effect = [response(503, retry_after="60")]
    with pytest.raises(SkillenaiError):
        Client().get_health()
    assert connection.call_count == 3


def test_no_input_echo(connection, capsys, monkeypatch):
    monkeypatch.setattr("sys.stdin", io.StringIO(KEY))
    for args in [["query-sql", "--stdin"], [KEY], ["get-health", "--key", KEY]]:
        assert main(args) == 2
        output = capsys.readouterr()
        assert not output.out and KEY not in output.err
    connection.assert_not_called()


def test_bad_responses(connection, capsys):
    connection.return_value.getresponse.side_effect = [
        response(data=json.dumps({"detail": KEY}).encode()),
        response(data=KEY.encode()), TimeoutError(KEY),
    ]
    for _ in range(3):
        assert main(["list-datasets"]) == 2
        output = capsys.readouterr()
        assert not output.out and KEY not in output.err
    assert connection.call_count == 3


@pytest.mark.parametrize("fmt,field,magic", [("csv.gz", "csvGzip", b"\x1f\x8b"), ("parquet", "parquet", b"PAR1")])
def test_download(fmt, field, magic, connection, tmp_path, capsys):
    source = f"/data/datasets/example/v2/downloads/data.{fmt}"
    cdn = "d1pnyp5892uljr.cloudfront.net"
    path = f"/releases/example/v2/data.{fmt}"
    metadata = {field: "https://skillenai.com" + source}
    redirect = response(307)
    redirect.getheader.return_value = f"https://{cdn}{path}"
    file = response()
    file.read.side_effect = [magic, b"fixture", b""]
    connection.return_value.getresponse.side_effect = [
        response(data=json.dumps(metadata).encode()), redirect, file,
    ]
    dest = tmp_path / "export"
    assert main(["download", "example", "--output", str(dest), "--format", fmt]) == 0
    assert json.loads(capsys.readouterr().out) == metadata
    assert dest.read_bytes() == magic + b"fixture"
    assert [call.args[0] for call in connection.call_args_list] == ["skillenai.com", "skillenai.com", cdn]
    requests = connection.return_value.request.call_args_list
    assert requests[0].args[3]["User-Agent"] == "skillenai-python"
    assert requests[1].args == ("GET", source)
    assert requests[2].args == ("GET", path)
    for transfer in requests[1:]:
        assert transfer.kwargs["headers"] == {"User-Agent": "skillenai-python"}
    assert KEY not in str(requests)


def test_error_keeps_destination_safe(connection, tmp_path):
    metadata = response(data=b'{"csvGzip":"https://skillenai.com/data/datasets/a/v1/downloads/data.csv.gz"}')
    target = tmp_path / "example"
    redirect = response(307)
    redirect.getheader.return_value = "https://example.com"
    partial = response()
    partial.read.side_effect = [b"\x1f\x8b", TimeoutError()]
    connection.return_value.getresponse.side_effect = [
        response(data=b'{"csvGzip":"https://example.com"}'), metadata, redirect,
        metadata, partial, metadata,
    ]
    for _ in range(3):
        with pytest.raises(SkillenaiError):
            Client().download("a", target)
        assert not target.exists()
    target.write_text("existing")
    with pytest.raises(SkillenaiError):
        Client().download("a", target)
    assert target.read_text() == "existing"
