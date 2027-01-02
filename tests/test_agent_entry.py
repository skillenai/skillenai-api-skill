"""Exercise the plugin entry point with the separately installed release."""

from importlib.metadata import version
import json
from pathlib import Path
import subprocess
import sys

AGENT = Path(__file__).resolve().parents[1] / "scripts/agent.py"


def test_installed_release_matches_script_pin():
    assert f'# dependencies = ["skillenai=={version("skillenai")}"]' in AGENT.read_text()


def test_discovery_outside_checkout(tmp_path):
    output = subprocess.check_output(
        [sys.executable, "-I", AGENT, "describe"], cwd=tmp_path,
    )
    operations = json.loads(output)
    assert len(operations) == 73
    assert operations["analyzeJobFit"]["approvalRequired"]
