"""One user-paired Crystal desktop per MCP stdio process. No desktop API token."""
from __future__ import annotations

import http.client
import json
import os
from pathlib import Path
import re
import secrets
import socket
from threading import Event


class Unavailable(Exception):
    """Messages are deliberately fixed. Do not expose local paths or tokens."""


def sessions():
    """Read only a non-secret rendezvous file. Ignore links and stale records."""
    parent = os.environ.get("LOCALAPPDATA")
    if not parent:
        return {}
    folder = Path(parent) / "CrystalDataToolkit"
    result = {}
    try:
        for path in folder.glob("mcp-*.json"):
            m = re.fullmatch(r"mcp-([1-9][0-9]{0,9})\.json", path.name)
            if not m or path.is_symlink() or not path.is_file() or path.stat().st_size > 320:
                continue
            try:
                record = json.loads(path.read_bytes())
                if not isinstance(record, dict) or record.get("pid") != int(m[1]):
                    continue
                port = record.get("port")
                if (record.get("schema") != 1 or type(port) is not int or not 1024 <= port <= 65535
                        or not re.fullmatch("[0-9a-f]{32}", str(record.get("instance", "")))):
                    continue
                result[m[1]] = (port, record["instance"])
                if len(result) == 20:
                    break
            except (ValueError, OSError):
                continue
    except OSError:
        pass
    return result


class Session:
    def __init__(self):
        self.binding = None
        self.secret = None
        self.code = None
        self.pid = None
        self.cancelled = Event()

    def interrupt(self):
        """Cancel pending local confirmations as well as the stdio reply."""
        self.cancelled.set()
        if self.binding:
            try:
                self._send("disconnect", {}, timeout=1)
            except Unavailable:
                pass

    def _send(self, operation, args, timeout=150):
        if not self.binding:
            raise Unavailable("尚未配对。打开 Crystal 的设置 › AI 接入 · MCP，允许连接，再调用 crystal_connect。")
        if self.cancelled.is_set() and operation != "disconnect":
            raise Unavailable("请求已取消。")
        port, instance = self.binding
        # Explicit loopback, no system proxy, DNS endpoint, redirect or URL from
        # the requesting model. A new app instance always needs new consent.
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
        try:
            body = json.dumps({"action": operation, "params": args}, ensure_ascii=False,
                              allow_nan=False, separators=(",", ":")).encode("utf-8")
            conn.request("POST", "/crystal/mcp", body, {
                "Content-Type": "application/json",
                "X-Crystal-Mcp": self.secret,
                "X-Crystal-Instance": instance,
            })
            # An interrupt racing initial pairing may arrive before the
            # request reaches the app. Invalidate that pairing as well.
            if operation != "disconnect" and self.cancelled.is_set():
                self.interrupt()
                raise Unavailable("请求已取消。")
            reply = conn.getresponse()
            if reply.status in (401, 403):
                raise Unavailable("工作台尚未授权或已撤销，请在本机检查连接。")
            if reply.status == 409:
                raise Unavailable("工作台正处理另一个操作或等待本人确认。请查看当前窗口。")
            if reply.status != 200:
                raise Unavailable("操作未获许可或请求不适用。请在工作台核对。")
            data = reply.read(1024 * 1024 + 1)
            if len(data) > 1024 * 1024:
                raise Unavailable("返回内容过大。请只请求摘要或缩小范围。")
            packet = json.loads(data)
            if not isinstance(packet, dict):
                raise ValueError()
            if packet.get("ok") is not True:
                failure = packet.get("error")
                raise Unavailable(failure if isinstance(failure, str) and 0 < len(failure) <= 200
                                  else "操作未完成。请在工作台查看详情。")
            if not isinstance(packet.get("result"), dict):
                raise ValueError()
            return packet["result"]
        except (TimeoutError, socket.timeout):
            if operation != "disconnect":
                self.interrupt()
            raise Unavailable("等待超时。操作可能已开始，请先核对工作台及记录，勿重复提交。") from None
        except (http.client.HTTPException, ValueError, OSError):
            if operation != "disconnect":
                self.interrupt()
            raise Unavailable("无法连接当前工作台。请核对连接状态和已执行的操作。") from None
        finally:
            conn.close()

    def connect(self, target=None):
        available = sessions()
        if not available:
            raise Unavailable("请在 Crystal 的设置 › AI 接入 · MCP 中开启本次连接。")
        if target is None and len(available) > 1:
            return {"state": "choose", "instances": sorted(available)}
        pid = target if target is not None else next(iter(available))
        if pid not in available:
            raise Unavailable("工作台编号无效或已关闭。")
        if self.binding != available[pid]:
            self.close()
            self.binding, self.pid = available[pid], pid
            self.secret = secrets.token_hex(32)
            self.code = f"{secrets.randbelow(1000000):06d}"
        result = self._send("connect", dict(code=self.code, pid=os.getpid()), timeout=6)
        return dict(result, instance=self.pid, pairingCode=self.code)

    def request(self, operation, args):
        if self.binding and sessions().get(self.pid) != self.binding:
            self.binding = self.secret = self.code = self.pid = None
            raise Unavailable("原工作台已关闭或撤销授权。请重新配对。")
        return self._send(operation, args)

    def close(self):
        if self.binding:
            try:
                self._send("disconnect", {}, timeout=1)
            except Unavailable:
                pass
        self.binding = self.secret = self.code = self.pid = None
