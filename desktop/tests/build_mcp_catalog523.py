"""Freeze public documentation for the stdio broker. Reads no user project."""
import ast
import json
import re
import sys

from research_catalog523 import DOCS, ROOT, registry, research

TARGET = ROOT / "assets" / "mcp_catalog.json"
FLUTTER = ROOT / "flutter_ui/lib/ui/mcp_routes.dart"


def catalog():
    top, steps = registry()
    for line in (DOCS / "命令目录-v5.2.3.md").read_text("utf-8").splitlines():
        m = re.match(r'\| <a id="cmd-([^"]+)"></a>\*\*(.+?)\*\* · (.+?)<br>', line)
        if m:
            item = top[m[1]]
            item["english"] = m[3]
            fields = line.split(" | ")
            item["requires"], item["help"] = fields[2:4]
    if any(not entry.get("english") for entry in top.values()):
        raise ValueError("Missing public command titles")
    # The only relay routes are JSON paths in the desktop registry. No debug,
    # legacy, filesystem, arbitrary interpreter or user-defined URL endpoint.
    source = ast.parse((ROOT / "server" / "routes_desktop.py").read_text("utf-8-sig"))
    routes = {}
    for node in source.body:
        if isinstance(node, ast.Assign) and any(getattr(x, "id", None) == "ROUTES" for x in node.targets):
            for expr in node.value.keys:
                method, path = ast.literal_eval(expr)
                if not re.fullmatch(r"/api/desktop/[\w/-]+", path) or method not in {"GET", "POST"}:
                    raise ValueError("Unexpected route in desktop registry")
                name = path.removeprefix("/api/desktop/")
                if name != "legacy":
                    routes.setdefault(name, []).append(method)
    if not {"research", "project/create", "documents/inspect", "project/import", "references"} <= routes.keys():
        raise ValueError("Missing scientific routes")
    methods = {op: dict(title=m.label, hint=m.hint, input=m.kind, papers=m.papers, fields=m.fields)
               for op, m in research.METHODS.items()}
    # The command IDs remain pinned to the reviewed 5.2.3 catalog. The
    # protocol greeting must identify the actual engine that handles the call.
    manifest = (ROOT / "flutter_ui/pubspec.yaml").read_text("utf-8")
    [release] = re.findall(r'^version: (\d+\.\d+\.\d+)(?:\+\d+)?$', manifest, re.M)
    return dict(version=release, commands={**top, **steps}, methods=methods, routes=routes)


def frozen():
    return json.dumps(catalog(), sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False) + "\n"


def route_file(data):
    paths = json.loads(data)["routes"]
    return ("// Generated from the public desktop registry by tests/build_mcp_catalog523.py.\n"
            "const mcpRoutes = <String>{\n" +
            "".join(f"  '{verb} {path}',\n" for path, verbs in paths.items() for verb in verbs) + "};\n")


if __name__ == "__main__":
    data = frozen()
    if sys.argv[1:] == ["--write"]:
        TARGET.write_text(data, encoding="utf-8", newline="\n")
        FLUTTER.write_text(route_file(data), encoding="utf-8", newline="\n")
    if TARGET.read_text(encoding="utf-8") != data or FLUTTER.read_text(encoding="utf-8") != route_file(data):
        raise SystemExit("Stale MCP catalog. Regenerate after reviewing public fields.")
    print("MCP public entries", {k: len(v) for k, v in json.loads(data).items() if isinstance(v, dict)})
