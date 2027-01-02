"""The plugin uses a pinned, install-free copy of the official SDK."""

import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def test_agent_without_site_packages(tmp_path):
    output = subprocess.check_output(
        [sys.executable, "-I", "-S", ROOT / "scripts/agent.py", "describe"], cwd=tmp_path,
    )
    operations = json.loads(output)
    assert len(operations) == 73
    assert operations.keys() == json.loads((ROOT / "vendor/skillenai/operations.json").read_bytes()).keys()


def test_snapshot_uses_committed_files_and_detects_drift(tmp_path):
    sdk = tmp_path / "sdk"
    source = sdk / "src/skillenai"
    source.mkdir(parents=True)
    client = source / "client.py"
    client.write_text("original\n")

    def git(*args):
        return subprocess.check_output(["git", "-C", sdk, *args]).decode().strip()

    git("init", "-q")
    git("add", "src")
    git("-c", "user.name=Test", "-c", "user.email=test@example.invalid",
        "-c", "commit.gpgsign=false", "commit", "-qm", "Example SDK")
    revision = git("rev-parse", "HEAD")
    client.write_text("uncommitted\n")

    script = tmp_path / "scripts/vendor_sdk.py"
    script.parent.mkdir()
    shutil.copyfile(ROOT / "scripts/vendor_sdk.py", script)
    snapshot = tmp_path / "vendor/skillenai/client.py"
    snapshot.parent.mkdir(parents=True)
    snapshot.write_text("old\n")
    command = [sys.executable, "-I", script, sdk]
    subprocess.run([*command, "--update", revision], check=True)
    assert snapshot.read_text() == "original\n"
    assert (tmp_path / "vendor/revision").read_text().strip() == revision
    subprocess.run(command, check=True)
    snapshot.write_text("edited\n")
    result = subprocess.run(command, capture_output=True, text=True)
    assert result.returncode != 0 and "differs" in result.stderr
    assert snapshot.read_text() == "edited\n"
