"""Check the plugin snapshot or refresh it from a trusted local SDK repository."""

import argparse
import os
from pathlib import Path
import re
import subprocess

VENDOR = Path(__file__).resolve().parents[1] / "vendor"
PIN = VENDOR / "revision"
PACKAGE = VENDOR / "skillenai"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repository", type=Path)
    parser.add_argument("--update", metavar="COMMIT", help="replace the snapshot with this reviewed commit")
    args = parser.parse_args()
    if any(path.is_symlink() for path in (VENDOR, PIN, PACKAGE)):
        parser.error("Use a local copy of the vendor directory")
    revision = args.update if args.update is not None else PIN.read_text().strip()
    if not re.fullmatch("[0-9a-f]{40}", revision):
        parser.error("Expected a full SDK commit SHA")

    def git(*command):
        return subprocess.check_output(
            ["git", "-C", str(args.repository), *command],
            env={**os.environ, "GIT_NO_LAZY_FETCH": "1", "GIT_NO_REPLACE_OBJECTS": "1"},
        )

    tree = revision + ":src/skillenai"
    files = {}
    for line in git("ls-tree", tree).splitlines():
        mode, kind, oid, name = line.decode().split(maxsplit=3)
        if mode != "100644" or kind != "blob" or not re.fullmatch(r"\w+\.py|operations\.json|py\.typed", name):
            parser.error("Review unexpected SDK files before updating the snapshot")
        files[name] = git("cat-file", "blob", oid)

    # Stop for a deliberate review if the package layout changes.
    current = {path.name for path in PACKAGE.iterdir() if path.name != "__pycache__"}
    if not files or current != files.keys() or any((PACKAGE / name).is_symlink() for name in current):
        parser.error("SDK package layout changed. Review the new files first.")
    if args.update:
        for name, content in files.items():
            (PACKAGE / name).write_bytes(content)
        PIN.write_text(revision + "\n")
    elif any((PACKAGE / name).read_bytes() != content for name, content in files.items()):
        parser.error("Plugin snapshot differs from the pinned SDK")
    print(f"Verified {len(files)} files at {revision}")


if __name__ == "__main__":
    main()
