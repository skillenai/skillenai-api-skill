"""Offline installation, manifest drift and public example checks."""

import ast
import hashlib
import io
import json
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys

import pytest

from skillenai import Client, cli, describe

ROOT = Path(__file__).resolve().parents[1]
LIBRARY = ROOT / "portable"
SKILLS = json.loads((LIBRARY / "manifest.json").read_bytes())["skills"]


def run(root, *args, ok=True):
    result = subprocess.run([sys.executable, "-I", root / "scripts/portable_skills.py", *args],
                            cwd=root.parent, capture_output=True, text=True)
    assert (result.returncode == 0) == ok, result.stderr
    return result


def test_install_and_discover(tmp_path):
    run(ROOT, "check")
    destination = tmp_path / "test client" / "skills"
    run(ROOT, "install", destination)
    assert {p.name for p in destination.iterdir()} == {skill["name"] for skill in SKILLS}
    assert {"skillenai-" + suffix for suffix in ("api", "job-search", "research", "open-data")} <= {
        skill["name"] for skill in SKILLS}
    for skill in SKILLS:
        folder = destination / skill["name"]
        assert list(folder.iterdir()) == [folder / "SKILL.md"]
        content = (folder / "SKILL.md").read_bytes()
        assert content == (LIBRARY / skill["path"]).read_bytes()
        assert hashlib.sha256(content).hexdigest() == skill["sha256"]


def test_plugin_and_portable_discovery():
    # Finding valid plugin skills stops the CLI's fallback directory search.
    discovery = json.loads((ROOT / "skills.sh.json").read_bytes())
    assert discovery["paths"] == ["./portable"]
    marketplace = json.loads((ROOT / ".claude-plugin/marketplace.json").read_bytes())
    assert marketplace["description"].strip()
    plugin = json.loads((ROOT / ".claude-plugin/plugin.json").read_bytes())
    assert plugin["name"] == "skillenai"
    for command in ("api", "job-finder", "blog"):
        text = (ROOT / "skills" / command / "SKILL.md").read_text()
        header = text.split("---\n", 2)[1].splitlines()
        assert f"name: {command}" in header
        # A JSON string is a YAML scalar even when the hint starts with '['.
        hint, = (line.removeprefix("argument-hint: ") for line in header if line.startswith("argument-hint: "))
        assert re.fullmatch(r"\[.+\] <details>", json.loads(hint))


def test_install_selection_and_conflicts(tmp_path):
    dest = tmp_path / "selected"
    run(ROOT, "install", dest, "../escape", ok=False)
    assert not dest.exists() and not (tmp_path / "escape").exists()
    run(ROOT, "install", dest, "skillenai-api")
    skill = dest / "skillenai-api" / "SKILL.md"
    skill.write_text("custom")
    run(ROOT, "install", dest, "skillenai-open-data", "skillenai-api", ok=False)
    assert skill.read_text() == "custom"
    assert not (dest / "skillenai-open-data").exists()


@pytest.fixture
def checkout(tmp_path):
    (tmp_path / "scripts").mkdir()
    shutil.copy(ROOT / "scripts/portable_skills.py", tmp_path / "scripts")
    shutil.copytree(LIBRARY, tmp_path / "portable")
    return tmp_path


def test_rebuild_and_mismatch(checkout):
    manifest = checkout / "portable" / "manifest.json"
    original = manifest.read_bytes()
    run(checkout, "build")
    assert manifest.read_bytes() == original
    skill = checkout / "portable" / SKILLS[0]["path"]
    skill.write_bytes(skill.read_bytes() + b"edited")
    run(checkout, "install", checkout / "out", ok=False)
    assert not (checkout / "out").exists()


@pytest.mark.parametrize("field,invalid", [("name", "wrong"), ("description", " "),
                                           ("version", "1"), ("example", ""), ("access", "admin")])
def test_lint_invalid_metadata(checkout, field, invalid):
    item = SKILLS[0]
    path = checkout / "portable" / item["path"]
    path.write_text(path.read_text().replace(item[field], invalid, 1))
    run(checkout, "build", ok=False)


@pytest.mark.parametrize("skill", SKILLS, ids=lambda item: item["name"])
def test_examples(skill, tmp_path, monkeypatch):
    # Exercise the actual parser and client. Never pass Markdown to a shell.
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("SKILLENAI_API_KEY", "synthetic")
    monkeypatch.setattr("skillenai.client.HTTPSConnection", None)
    requests = []
    saves = []

    def request(host, path, payload, key, *, method, bearer=False, retry_id=None):
        assert method == ("POST" if payload else "GET")
        requests.append((host, path, key))
        assert bearer == (key == "synthetic-token")
        if path.endswith("/offers/compare"):
            terms = json.loads(payload)
            assert terms["confirmed"] is True and terms["currency"] == "USD"
            assert terms["second"]["base_minor"] - terms["first"]["base_minor"] * 12 == 400000
        elif payload:
            body = json.loads(payload)
            assert body["query"].strip() and 1 <= body["size"] <= 100
        return {"parquet": "https://skillenai.com/data/datasets/occupation-demand/v1/downloads/data.parquet"}

    monkeypatch.setattr("skillenai.client._request", request)
    monkeypatch.setattr("skillenai.client._save", lambda *args: saves.append(args))
    content = (LIBRARY / skill["path"]).read_text()
    blocks = re.findall(r"^```(\w+)\n(.*?)^```$", content, re.M | re.S)
    assert blocks and content.count("```") == len(blocks) * 2
    for language, block in blocks:
        if language == "python":
            # Validate the SDK example's call shape without executing arbitrary code.
            imports, assignment = ast.parse(block).body
            assert isinstance(imports, ast.ImportFrom) and imports.module == "skillenai"
            assert imports.names[0].name == "Client"
            assert isinstance(assignment, ast.Assign)
            call = assignment.value
            assert ast.unparse(call.func) == "Client().query_dataset"
            Client().query_dataset(*(ast.literal_eval(arg) for arg in call.args),
                                   **{kw.arg: ast.literal_eval(kw.value) for kw in call.keywords})
            continue
        assert language == "sh"
        for command in block.splitlines():
            words = shlex.split(command)
            if words[:2] == ["printf", "%s"]:
                assert words[3] == "|"
                monkeypatch.setattr("sys.stdin", io.StringIO(words[2]))
                words = words[4:]
            assert words[0] == "skillenai"
            assert cli.main(words[1:]) == 0
            if skill["access"] == "app":
                output = words.index("--private-output") + 1
                private = tmp_path / words[output]
                assert private.is_file() and not private.stat().st_mode & 0o077
                words[output] = "oauth.json"
                monkeypatch.setenv("SKILLENAI_APP_TOKEN", "synthetic-token")
                if "--stdin" in words:
                    monkeypatch.setattr("sys.stdin", io.StringIO(shlex.split(command)[2]))
                assert cli.main(words[1:] + ["--oauth"]) == 0
                assert requests[-1] == (*requests[-2][:2], "synthetic-token")
                assert requests[-2][-1] == "synthetic"
    assert requests
    for host, path, key in requests:
        if skill["access"] == "anonymous":
            assert host == "skillenai.com" and path.startswith("/api/public/") and key is None
        elif skill["access"] == "app":
            assert host == "skillenai.com" and path.startswith("/api/backend/")
            assert key in {"synthetic", "synthetic-token"}
        else:
            assert host == "api.skillenai.com" and path.startswith("/v1/") and key == "synthetic"
    if skill["name"] == "skillenai-open-data":
        assert saves[0][1:] == ("/releases/occupation-demand/v1/data.parquet", Path("demand.parquet"))


def test_public_coverage_matrix():
    readme = (ROOT / "README.md").read_text()
    coverage = {
        "anonymous": {"research", "open-data", "employer-research"},
        "key": {"api", "job-search", "talent-graph"},
        "app": {"applications", "career-planning", "interview", "job-fit", "learning", "resume", "salary"},
    }
    for access, expected in coverage.items():
        assert {s["name"] for s in SKILLS if s["access"] == access} == {
            "skillenai-" + suffix for suffix in expected}
    for skill in SKILLS:
        assert readme.count(f'[{skill["name"]}](portable/{skill["path"]})') == 1
        assert len(skill["example"].split()) >= 6


@pytest.mark.parametrize("suffix,operation,guard", [
    ("applications", "trackJob", "already_applied"),
    ("career-planning", "updateCareerDirection", "confirm_clears"),
    ("interview", "sendInterviewTurn", "original credential"),
    ("job-fit", "analyzeJobFit", "original credential"),
    ("learning", "saveLearningPath", "reciprocal matches"),
    ("resume", "scoreResume", "scoreResumeFree"),
    ("salary", "compareOffers", "unknown"),
    ("talent-graph", "getTalentAggregation", "suppressed"),
    ("employer-research", "getResearchReport", "canonical URL"),
])
def test_workflow_contract(suffix, operation, guard):
    text = (LIBRARY / ("skillenai-" + suffix) / "SKILL.md").read_text()
    assert operation in text and guard in text
    for scope in describe(operation).get("x-app-grants", []):
        assert scope in text
    if suffix in {"interview", "job-fit", "resume"}:
        assert "getAgentUsage" in text and "Never automatically retry" in text
    if suffix in {"job-fit", "applications"}:
        assert "jobs:search" in text and "one day" in text


def test_estimate_and_scoring_consent():
    fit = (LIBRARY / "skillenai-job-fit/SKILL.md").read_text()
    assert fit.index("For an estimate only, stop") < fit.index("getAgentUsage")
    assert "organization allowance separately" in fit
    resume = (LIBRARY / "skillenai-resume/SKILL.md").read_text()
    assert "only `resume:read` for a quote" in resume
    assert resume.index("storage of a draft snapshot and report") < resume.index("scoreResumeFree")
