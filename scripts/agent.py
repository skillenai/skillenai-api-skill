"""Use the bundled client from the plugin checkout without a package install."""

from pathlib import Path
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
    from skillenai.cli import main

    raise SystemExit(main())
