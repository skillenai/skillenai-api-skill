"""Compare the client's offline routing table with a local public OpenAPI file.

Print changes for manual review. Never fetch, install or execute a remote schema.
"""

import argparse
import difflib
import json
from pathlib import Path

INDEX = Path(__file__).resolve().parents[1] / "src/skillenai/operations.json"


def project(document):
    result = {}
    for path, methods in document["paths"].items():
        for method, op in methods.items():
            name = op["operationId"]
            if name in result:
                raise ValueError("Duplicate operation ID")
            server = "https://api.skillenai.com" if path.startswith("/v1/") else "https://skillenai.com"
            if op["servers"] != [{"url": server}] or not path.startswith(("/v1/", "/api/")):
                raise ValueError("Review server assignment")
            entry = {
                "method": method.upper(), "path": path,
                "security": op["security"],
            }
            for key in ("x-app-grants", "x-app-grant-alternatives", "x-user-confirmation"):
                if key in op:
                    entry[key] = op[key]
            # Conditional grants and visibility effects depend on current state.
            if "x-user-confirmation" in op or path.startswith("/api/backend/alerts"):
                entry["description"] = op["description"]
            for arg in op.get("parameters", []):
                if arg["in"] == "query":
                    entry.setdefault("query", []).append(arg["name"])
                    if arg.get("required"):
                        entry.setdefault("requiredQuery", []).append(arg["name"])
                elif arg["in"] == "header" and arg["name"] == "Idempotency-Key" and arg["required"]:
                    entry["idempotencyKey"] = True
                elif arg["in"] != "path" or "{" + arg["name"] + "}" not in path:
                    raise ValueError("Review new parameter type")
            if "requestBody" in op:
                body = op["requestBody"]
                if not body["required"] or set(body["content"]) != {"application/json"}:
                    raise ValueError("Review request encoding")
                schema = body["content"]["application/json"]["schema"]
                if "$ref" in schema:
                    schema = document["components"]["schemas"][schema["$ref"].split("/")[-1]]
                entry["requiredBody"] = schema.get("required", [])
            result[name] = entry
    return result


def render(operations):
    return "{\n" + ",\n".join(
        f"  {json.dumps(name)}: {json.dumps(operations[name])}" for name in sorted(operations)
    ) + "\n}\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", type=Path)
    parser.add_argument("--print-index", action="store_true")
    args = parser.parse_args()
    actual = render(project(json.loads(args.spec.read_text(encoding="utf-8"))))
    if args.print_index:
        print(actual, end="")
    else:
        expected = INDEX.read_text(encoding="utf-8")
        if actual != expected:
            print("".join(difflib.unified_diff(expected.splitlines(True), actual.splitlines(True),
                                               "installed", "contract")))
            raise SystemExit(1)
