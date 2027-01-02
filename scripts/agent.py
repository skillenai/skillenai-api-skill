"""Use the bundled client from the plugin checkout without a package install."""

from pathlib import Path
import sys

if __name__ == "__main__":
    vendor = Path(__file__).resolve().parents[1] / "vendor"
    if not (vendor / "skillenai" / "__init__.py").is_file():
        raise SystemExit("Missing bundled client. Reinstall the Skillenai plugin.")
    sys.path.insert(0, str(vendor))
    from skillenai.cli import main

    raise SystemExit(main())
