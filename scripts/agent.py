# /// script
# requires-python = ">=3.10"
# dependencies = ["skillenai==0.3.0"]
# ///
"""Run with uv run --no-config --script scripts/agent.py."""

from skillenai.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
