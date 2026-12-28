"""Crystal's optional stdio endpoint. Does not start or import webhost.

Only public metadata and advisory rules are loaded before pairing. No client
can submit an executable, URL, desktop service credential or plugin through
this process. Live calls use a separate, user-approved in-app client.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
import math
from pathlib import Path
import re
import sys
from threading import Lock

from .import_advisor import advise_headers
from .mcp_session import Session, Unavailable

MODERN = "2026-07-28"
HANDSHAKES = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
PREFIX = "io.modelcontextprotocol/"
MAX_LINE = 512 * 1024
CATALOG = json.loads((Path(__file__).resolve().parents[1] / "assets" / "mcp_catalog.json")
                     .read_text(encoding="utf-8"))
INFO = {"name": "crystal-data-toolkit", "version": CATALOG["version"]}
CAPS = {"tools": {"listChanged": False}}
PUBLIC = ("crystal_find", "crystal_method", "crystal_suggest", "crystal_routes", "crystal_sources")
LIVE = ("crystal_status", "crystal_open", "crystal_ui", "crystal_request")
INSTRUCTIONS = ("Use crystal_find to locate commands, crystal_method for research parameters and "
                "crystal_suggest for non-sensitive column labels. Do not supply personal data, raw rows "
                "or credentials. Results are guidance, not identification or proof of origin.")
CONTROL = (" To operate Crystal, enable Settings > AI access · MCP in the running app, "
           "call crystal_connect, and ask the person at the PC to match the pairing code. "
           "Inspect the active window before each gesture. Some requests require local approval. "
           "A submitted action is not evidence of success. Do not repeat an uncertain write.")
NUMBER = {"type": "number", "minimum": -100000, "maximum": 100000}
ID = {"type": "string", "minLength": 1, "maxLength": 96}
WINDOW = dict(ID, maxLength=64, description="main or the opaque id from crystal_status")
SEARCH = {"query": {"type": "string", "maxLength": 96}, "offset": {"type": "integer", "minimum": 0,
          "maximum": 1000}, "limit": {"type": "integer", "minimum": 1, "maximum": 40}}


def _enum(*names):
    return {"type": "string", "enum": list(names)}


def _tool(name, help_text, fields=None, required=()):
    read = name in PUBLIC or name == "crystal_status"
    return dict(name=name, description=help_text,
                inputSchema=dict(type="object", properties=fields or {}, required=list(required),
                                 additionalProperties=False),
                annotations=dict(readOnlyHint=read, destructiveHint=name in LIVE and not read,
                                 openWorldHint=not read, idempotentHint=read))


TOOLS = {t["name"]: t for t in (
    _tool("crystal_find", "Search built-in commands and editor steps by id, Chinese or English. No sample data.",
          SEARCH),
    _tool("crystal_method", "Get public research method fields, constraints, defaults and paper numbers.",
          {"id": _enum(*CATALOG["methods"])}, ("id",)),
    _tool("crystal_suggest", "Suggest an import type and plots from a short list of non-sensitive header names only. "
          "Null kind means manual confirmation. No paths, measurements or raw rows.",
          {"headers": dict(type="array", minItems=1, maxItems=128,
                           items=dict(type="string", minLength=1, maxLength=140))}, ("headers",)),
    _tool("crystal_sources", "Search the built-in reference providers without transmitting anything. "
          "Use crystal_open id=reference.explore or crystal_request POST references with params "
          "{action:feed,query:...} for local results, or {action:online,source:...,query:...,confirm:true} "
          "for an approved single-source lookup. Reader providers use the in-app official site.",SEARCH),
    _tool("crystal_routes", "Find available Crystal desktop API operations. Each route has a fixed name and verb.",
          SEARCH),
    _tool("crystal_connect", "Request approval for the current connection. Show the code to the person at the PC. "
          "When multiple instances exist use the instance number shown in Settings.",
          {"instance": dict(ID, maxLength=10)}),
    _tool("crystal_status", "Get connection status and anonymous window IDs. No sample contents."),
    _tool("crystal_open", "Invoke a registered command in the running workbench using its stable id. "
          "A step id opens its parent editor. Continue via crystal_ui.", {"id": ID}, ("id",)),
    _tool("crystal_ui", "Operate visible Crystal controls only. Inspect to get node ids and logical coordinates, "
          "then perform a single gesture. Text requires value, scroll uses dx/dy, drag uses toX/toY. "
          "Use focus for a child window. Native system dialogs require local interaction.",
          {"window": WINDOW,
           "details": {"type": "boolean", "description": "Inspect only. Request private labels with explicit local approval."},
           "action": _enum("inspect", "focus", "tap", "doubleTap", "longPress", "text", "scroll", "drag",
                           "hover", "back"),
           "node": ID, "value": {"type": "string", "maxLength": 4096},
           **{k: NUMBER for k in ("x", "y", "dx", "dy", "toX", "toY")}}, ("action",)),
    _tool("crystal_request", "Run a documented operation in the paired Crystal app using a route name without "
          "a leading slash and its GET query or POST body. Use crystal_routes. Never submit secrets. "
          "The app confirms the request and any result sent back. reply=none runs without sending data.",
          {"route": _enum(*CATALOG["routes"]), "verb": _enum("GET", "POST"), "params": {"type": "object"},
           "reply": _enum("none", "result")}, ("route", "verb")),
    _tool("crystal_disconnect", "End the pairing immediately, leaving the selected sample and documents intact."),
)}


def _valid(v, spec):
    if "enum" in spec:
        return isinstance(v, str) and v in spec["enum"]
    t = spec["type"]
    if t == "string":
        return isinstance(v, str) and spec.get("minLength", 0) <= len(v) <= spec["maxLength"] and "\0" not in v
    if t == "boolean":
        return type(v) is bool
    if t == "array":
        return (isinstance(v, list) and spec["minItems"] <= len(v) <= spec["maxItems"]
                and all(_valid(e, spec["items"]) for e in v))
    if t == "object":
        if not isinstance(v, dict):
            return False
        if "properties" not in spec:
            return True
        props = spec["properties"]
        return (set(spec["required"]) <= v.keys() <= props.keys()
                and all(_valid(value, props[key]) for key, value in v.items()))
    if t in ("number", "integer"):
        return (type(v) in ((int, float) if t == "number" else (int,)) and
                spec["minimum"] <= v <= spec["maximum"])
    return False


def _search(data, args):
    term = args.get("query", "").strip().casefold()
    matches = [dict(id=k, **v) for k, v in data.items()
               if not term or term in k.casefold() or term in " ".join(v.values()).casefold()]
    matches.sort(key=lambda row: row["id"].lower() != term)
    start = args.get("offset", 0)
    items = matches[start:start + args.get("limit", 20)]
    return {"total": len(matches), "items": items, "offset": start}


def _tool_result(data, version, error=False):
    result = dict(content=[{"type": "text", "text": _encode(data)}], isError=error)
    if not error and version in (MODERN, *HANDSHAKES[:2]):
        result["structuredContent"] = data
    return result


def _encode(data):
    return json.dumps(data, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def _invalid(_):
    raise ValueError()


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError()
    return result


def parse(raw):
    def finite(x):
        n = float(x)
        return n if math.isfinite(n) else _invalid(x)
    value = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique,
                       parse_float=finite, parse_constant=_invalid)
    _encode(value).encode("utf-8")  # also rejects unpaired surrogate escapes
    return value


def _error(key, code, message, data=None):
    return dict(jsonrpc="2.0", id=key,
                error=dict(code=code, message=message, **({"data": data} if data is not None else {})))


class Broker:
    def __init__(self, readonly=False):
        self.session = Session()
        self.tools = {k: v for k, v in TOOLS.items() if not readonly or k in PUBLIC}
        self.instructions = INSTRUCTIONS + ("" if readonly else CONTROL)
        self.legacy = None
        self.initialized = False

    def _call(self, name, args):
        if name == "crystal_find":
            return _search(CATALOG["commands"], args)
        if name == "crystal_method":
            return dict(id=args["id"], **CATALOG["methods"][args["id"]])
        if name == "crystal_sources":
            from .reference_directory523 import DIRECTORY
            return _search({k:{f:v[f] for f in ("title","terms","mode","access","group")}
                            for k,v in DIRECTORY.items()},args)
        if name == "crystal_routes":
            return _search({k: {"verb": "/".join(v)} for k, v in CATALOG["routes"].items()}, args)
        if name == "crystal_suggest":
            if any(re.search(r"[/\\]{2}|^[a-zA-Z]:[\\/]|^\s*[/\\]|[\r\n\t]|[^\s]+@[^\s]+", s)
                   for s in args["headers"]):
                raise Unavailable("仅接受非敏感的单行列名，不接受文件路径或联系方式。")
            advice = advise_headers(args["headers"])
            return dict(advice, plotTitles=[CATALOG["methods"][k]["title"] for k in advice["charts"]],
                        reviewRequired=True)
        if name == "crystal_connect":
            return self.session.connect(args.get("instance"))
        if name == "crystal_disconnect":
            self.session.close()
            return {"state": "disconnected"}
        if name == "crystal_request" and args["verb"] not in CATALOG["routes"][args["route"]]:
            raise Unavailable("此接口不支持指定的请求方式。")
        if name == "crystal_open" and args["id"] not in CATALOG["commands"]:
            raise Unavailable("请选择命令目录中的编号。")
        if name in LIVE:
            return self.session.request(name.removeprefix("crystal_"), args)
        raise Unavailable("此操作不可用。")

    def handle(self, message):
        if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
            return _error(None, -32600, "Invalid request")
        method, key = message.get("method"), message.get("id")
        params = message.get("params", {})
        if not isinstance(method, str) or not method:
            # Ignore responses. The broker never originates server requests.
            if "result" in message or "error" in message:
                return None
            return _error(None, -32600, "Invalid request")
        if "id" not in message:
            if method == "notifications/initialized" and self.legacy:
                self.initialized = True
            return None
        if type(key) not in (str, int):
            return _error(None, -32600, "Invalid id")
        if not isinstance(params, dict) or not isinstance(params.get("_meta", {}), dict):
            return _error(key, -32602, "Invalid params")
        meta = params.get("_meta", {})
        version = meta.get(PREFIX + "protocolVersion")
        if method == "initialize" and version is None:
            offered = params.get("protocolVersion")
            client = params.get("clientInfo")
            if (not isinstance(offered, str) or not isinstance(params.get("capabilities"), dict)
                    or not isinstance(client, dict) or not all(isinstance(client.get(k), str)
                                                              for k in ("name", "version"))):
                return _error(key, -32602, "Invalid initialization")
            self.legacy = offered if offered in HANDSHAKES else HANDSHAKES[0]
            self.initialized = False
            return dict(jsonrpc="2.0", id=key, result=dict(protocolVersion=self.legacy, capabilities=CAPS,
                        serverInfo=INFO, instructions=self.instructions))
        if version is not None or not self.legacy:
            if not isinstance(version, str) or not isinstance(meta.get(PREFIX + "clientCapabilities"), dict):
                return _error(key, -32602, "Missing MCP request metadata")
            if version != MODERN:
                return _error(key, -32022, "Unsupported protocol version",
                              {"requested": version, "supported": [MODERN, *HANDSHAKES]})
        else:
            if not self.initialized and method != "ping":
                return _error(key, -32600, "Initialize first")
            version = self.legacy
        if method == "ping":
            result = {}
        elif method == "server/discover" and version == MODERN:
            result = dict(supportedVersions=[MODERN, *HANDSHAKES], capabilities=CAPS,
                          instructions=self.instructions)
        elif method == "tools/list":
            if params.get("cursor"):
                return _error(key, -32602, "Invalid cursor")
            result = {"tools": [{k: v for k, v in tool.items()
                                 if version != "2024-11-05" or k != "annotations"}
                                for tool in self.tools.values()]}
        elif method == "tools/call":
            name, args = params.get("name"), params.get("arguments", {})
            if not isinstance(name, str) or name not in self.tools:
                return _error(key, -32602, "Unknown tool")
            if not _valid(args, self.tools[name]["inputSchema"]):
                result = _tool_result({"error": "Invalid arguments. Use the declared tool schema."}, version, True)
            else:
                try:
                    result = _tool_result(self._call(name, args), version)
                except Unavailable as exc:
                    result = _tool_result({"error": str(exc)}, version, True)
        else:
            return _error(key, -32601, "Method not found")
        if version == MODERN:
            result.update(resultType="complete", _meta={PREFIX + "serverInfo": INFO})
            if method in ("tools/list", "server/discover"):
                result.update(ttlMs=60000, cacheScope="private")
        return dict(jsonrpc="2.0", id=key, result=result)


def serve(*, readonly=False, source=None, sink=None):
    """One JSON-RPC packet per line. Suppress responses cancelled while pairing
    or waiting for a user. A cancellation cannot undo an already confirmed write.
    """
    source = source or sys.stdin.buffer
    sink = sink or sys.stdout.buffer
    broker = Broker(readonly)
    pending, lock = {}, Lock()

    def send(packet):
        if packet is not None:
            sink.write(_encode(packet).encode("utf-8") + b"\n")
            sink.flush()

    def dispatch(packet):
        try:
            return broker.handle(packet)
        except Exception:
            # Never dump credentials, tracebacks, data or local paths to stdout.
            return _error(packet.get("id") if isinstance(packet, dict) else None, -32603, "Internal error")

    def live(packet, marker):
        reply = dispatch(packet)
        with lock:
            if pending.pop(packet["id"], None) is marker:
                send(reply)

    try:
        with ThreadPoolExecutor(max_workers=1, thread_name_prefix="crystal-client") as requests:
            while raw := source.readline(MAX_LINE + 1):
                try:
                    if len(raw) > MAX_LINE:
                        while raw and not raw.endswith(b"\n"):
                            raw = source.readline(MAX_LINE + 1)
                        raise ValueError()
                    packet = parse(raw)
                except (ValueError, RecursionError, OverflowError):
                    with lock:
                        send(_error(None, -32700, "Parse error"))
                    continue
                method = packet.get("method") if isinstance(packet, dict) else None
                params = packet.get("params") if isinstance(packet, dict) else None
                key = packet.get("id") if isinstance(packet, dict) else None
                with lock:
                    if (method == "notifications/cancelled" and packet.get("jsonrpc") == "2.0"
                            and "id" not in packet and isinstance(params, dict)
                            and type(params.get("requestId")) in (int, str)):
                        if pending.get(params["requestId"]) is not None:
                            pending[params["requestId"]] = None
                            broker.session.interrupt()
                        continue
                    if type(key) in (str, int) and key in pending:
                        send(_error(key, -32600, "Request already pending"))
                    elif (method == "tools/call" and isinstance(params, dict) and
                          params.get("name") in (*LIVE, "crystal_connect", "crystal_disconnect") and
                          type(key) in (int, str) and not readonly):
                        if pending:
                            send(_error(key, -32001, "Wait for the current operation"))
                        else:
                            broker.session.cancelled.clear()
                            pending[key] = marker = object()
                            requests.submit(live, packet, marker)
                    else:
                        send(dispatch(packet))
            # EOF is the client's normal stdio shutdown. Do not leave a
            # review dialog capable of submitting a deferred operation.
            with lock:
                if pending and broker.session.binding:
                    broker.session.interrupt()
    except (BrokenPipeError, KeyboardInterrupt):
        pass
    finally:
        broker.session.close()
    return 0
