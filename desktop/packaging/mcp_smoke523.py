"""Offline stdio contract for the source server and verified Windows candidate.

Keep this client independent of the app, its tests and any configured MCP client.
The ten requests use public labels only and never attempt to pair.
"""
import json
import os
from pathlib import Path
import subprocess

PROTOCOL = "2026-07-28"
PREFIX = "io.modelcontextprotocol/"
PUBLIC = {"crystal_find", "crystal_method", "crystal_suggest", "crystal_routes", "crystal_sources"}
FULL = PUBLIC | {"crystal_connect", "crystal_status", "crystal_open", "crystal_ui",
                 "crystal_request", "crystal_disconnect"}


def packet(method, key=1, **params):
    return {"id": key, "jsonrpc": "2.0", "method": method,
            "params": {"_meta": {PREFIX+"protocolVersion": PROTOCOL,
                                 PREFIX+"clientCapabilities": {}}, **params}}


def tool(name, key=1, **args):
    return packet("tools/call", key, name=name, arguments=args)


def _environment(folder):
    # Only OS runtime paths survive. No parent session, credentials, project,
    # proxy or Python startup settings are needed by an unpaired stdio client.
    env = {k: os.environ[k] for k in ("SystemRoot", "WINDIR") if k in os.environ}
    if "SystemRoot" in env:
        env["PATH"] = str(Path(env["SystemRoot"])/"System32")
    for key in ("HOME", "USERPROFILE", "LOCALAPPDATA", "APPDATA", "TEMP", "TMP", "TMPDIR"):
        env[key] = str(folder)
    env.update(CRYSTAL_DATA_ROOT=str(folder), CRYSTAL_PROJECT_DB=str(folder/"locked.sqlite3"),
               PYINSTALLER_RESET_ENVIRONMENT="1", PYTHONDONTWRITEBYTECODE="1",
               PYTHONUTF8="1", PYTHONNOUSERSITE="1")
    return env


def _verify(output, readonly, version):
    replies = [json.loads(line) for line in output.splitlines()]
    if (len(replies) != 10 or any(x["jsonrpc"] != "2.0" or type(x["id"]) is not int for x in replies)
            or {x["id"] for x in replies} != set(range(1, 11))):
        raise AssertionError("Unexpected MCP stdio traffic or request IDs")
    items = {x["id"]:x for x in replies}
    discover = items[1]["result"]
    info = discover["_meta"][PREFIX+"serverInfo"]
    if (discover["resultType"] != "complete" or PROTOCOL not in discover["supportedVersions"]
            or info["name"] != "crystal-data-toolkit" or info["version"] != version):
        raise AssertionError("Unexpected MCP discovery or server version")
    tools = [v["name"] for v in items[2]["result"]["tools"]]
    if len(tools) != len(set(tools)) or set(tools) != (PUBLIC if readonly else FULL):
        raise AssertionError("Wrong MCP client scope")
    values = {}
    for i in (3, 4, 5, 6, 8, 9, 10):
        result = items[i]["result"]
        if result["isError"] or result["structuredContent"] != json.loads(result["content"][0]["text"]):
            raise AssertionError(f"MCP response {i} did not round-trip")
        values[i] = result["structuredContent"]
    if (values[3]["items"][0]["id"] != "mcp" or not values[4]["fields"]
            or values[5]["charts"] != ["phosphorescence"] or values[6]["kind"] is not None
            or not values[8]["items"]):
        raise AssertionError("Wrong MCP catalog, UTF-8 search or ambiguous unit")
    found, providers = values[9], values[10]
    modes = {v["id"]:v["mode"] for v in providers["items"]}
    if (found["items"][0]["id"] != "pubchem" or found["items"][0]["mode"] != "compound"
            or not providers["total"] == len(modes) == len(providers["items"]) == 33
            or modes.get("heas") != "heas" or modes.get("rruff") != "local"
            or any(set(v) != {"id", "title", "terms", "mode", "access", "group"}
                   for v in providers["items"])):
        raise AssertionError("Public provider catalog incomplete or overexposed")
    blocked = items[7]
    if readonly:
        if "result" in blocked or blocked.get("error", {}).get("code") != -32602:
            raise AssertionError("Read-only MCP access leak")
    elif (blocked["result"].get("isError") is not True or
          "尚未配对" not in json.loads(blocked["result"]["content"][0]["text"])["error"]):
        raise AssertionError("Expected an explicit unpaired MCP refusal")
    return len(items)


def transcript(command, folder, readonly, *, version):
    """Use only an explicit absolute command and a fresh, isolated scratch directory."""
    if (not Path(command[0]).is_absolute() or folder.resolve(strict=True) != folder
            or not folder.is_dir() or any(folder.iterdir())):
        raise ValueError("MCP probe requires an explicit executable and an empty local scratch directory")
    requests = [packet("server/discover"), packet("tools/list",2),
                tool("crystal_find",3,query="mcp"), tool("crystal_method",4,id="phosphorescence"),
                tool("crystal_suggest",5,headers=["编号","体色","磷光"]),
                tool("crystal_suggest",6,headers=["cm⁻¹","强度"]),
                tool("crystal_request",7,route="project/import",verb="POST",params={}),
                tool("crystal_find",8,query="角度"), tool("crystal_sources",9,query="pubchem"),
                tool("crystal_sources",10,limit=40)]
    source = "".join(json.dumps(p, ensure_ascii=False)+"\n" for p in requests).encode("utf-8")
    proc = subprocess.run([*command, "--mcp-readonly" if readonly else "--mcp"],
                          cwd=folder, env=_environment(folder), input=source, capture_output=True,
                          timeout=40, check=True, creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    if proc.stderr or any(folder.rglob("*.sqlite3")):
        raise AssertionError("Unexpected MCP stderr or database access")
    return _verify(proc.stdout, readonly, version)
