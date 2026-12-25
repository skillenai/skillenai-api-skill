"""Build, verify or install self-contained skills from a trusted source checkout."""

import argparse
import hashlib
import json
from pathlib import Path
import re

LIBRARY = Path(__file__).resolve().parents[1] / "portable"


def entry(path, content):
    # Restrict frontmatter to a predictable YAML subset without a runtime parser.
    lines = content.decode("utf-8").splitlines()
    name = path.parent.name
    if (not re.fullmatch(r"skillenai-[a-z0-9]+(?:-[a-z0-9]+)*", name) or len(name) > 64
            or lines[:2] != ["---", f"name: {name}"] or lines[4:5] != ["---"]
            or not lines[2].startswith("description: ") or not lines[3].startswith("metadata: ")):
        raise ValueError(f"Invalid name or frontmatter in {path}")
    description = json.loads(lines[2].removeprefix("description: "))
    meta = json.loads(lines[3].removeprefix("metadata: "))
    if (not isinstance(description, str) or not 20 <= len(description.strip()) <= 1024
            or not isinstance(meta, dict) or set(meta) != {"version", "access", "example"}
            or not isinstance(meta["version"], str)
            or not re.fullmatch(r"(0|[1-9][0-9]*)(\.(0|[1-9][0-9]*)){2}", meta["version"])
            or meta["access"] not in ("anonymous", "key", "app")
            or not isinstance(meta["example"], str) or len(meta["example"].strip()) < 15
            or not any(line.startswith("# ") for line in lines[5:])):
        raise ValueError(f"Invalid skill metadata or body in {path}")
    return {"name": name, **meta, "description": description, "path": f"{name}/SKILL.md",
            "sha256": hashlib.sha256(content).hexdigest()}


def load_library():
    entries = []
    files = {}
    for directory in sorted(LIBRARY.iterdir()):
        if directory.name == "manifest.json":
            continue
        path = directory / "SKILL.md"
        if (directory.is_symlink() or not directory.is_dir() or path.is_symlink()
                or not path.is_file() or list(directory.iterdir()) != [path]):
            raise ValueError(f"Expected one standalone SKILL.md in {directory}")
        content = path.read_bytes()
        entries.append(entry(path, content))
        files[directory.name] = content
    if not entries or any(len({e[key] for e in entries}) != len(entries)
                          for key in ("description", "example")):
        raise ValueError("Expected skills with distinct descriptions and example prompts")
    return {"schemaVersion": 1, "skills": entries}, files


def install(destination, files, names):
    names = names or list(files)
    if len(set(names)) != len(names) or any(name not in files for name in names):
        raise ValueError("Specify distinct names listed in the manifest")
    for name in names:
        folder = destination / name
        if folder.exists() or folder.is_symlink():
            raise FileExistsError(f"Refusing to replace {folder}")
    destination.mkdir(parents=True, exist_ok=True)
    for name in names:
        folder = destination / name
        folder.mkdir()
        with (folder / "SKILL.md").open("xb") as output:
            output.write(files[name])
        print(f"Installed {name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="command", required=True)
    modes.add_parser("build", help="Regenerate manifest after reviewing changes")
    modes.add_parser("check", help="Verify skill metadata and file digests")
    copy = modes.add_parser("install", help="Copy selected skills or the whole library")
    copy.add_argument("destination", type=Path, help="Host's skills directory")
    copy.add_argument("names", nargs="*")
    args = parser.parse_args()
    try:
        manifest, files = load_library()
        target = LIBRARY / "manifest.json"
        if target.is_symlink():
            raise ValueError("Manifest must not be a symlink")
        if args.command == "build":
            target.write_bytes((json.dumps(manifest, indent=2, ensure_ascii=False) + "\n").encode())
        elif manifest != json.loads(target.read_bytes()):
            raise ValueError("Portable skill manifest mismatch")
        elif args.command == "install":
            install(args.destination, files, args.names)
        else:
            print(f"Verified {len(files)} skills")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
