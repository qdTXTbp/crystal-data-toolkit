"""Exercise the real stdio process and its public catalog, without any user credentials."""
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import build_mcp_catalog523 as build
from workbench import mcp_server as mcp
from workbench import mcp_session as pair


sys.path.insert(0, str(build.ROOT/"packaging"))
try:
    import mcp_smoke523 as probe
    from mcp_smoke523 import packet, tool
finally:
    sys.path.pop(0)


def initialize(version):
    return dict(id=1, jsonrpc="2.0", method="initialize",
                params=dict(protocolVersion=version, capabilities={}, clientInfo={"name":"test","version":"1"}))


def call(payload):
    return mcp.Broker().handle(payload)


class MCP(unittest.TestCase):
    def test_exact_public_registry_and_fixed_routes(self):
        src=build.frozen()
        self.assertEqual(src,build.TARGET.read_text(encoding="utf8"))
        self.assertEqual(build.route_file(src),build.FLUTTER.read_text(encoding="utf8"))
        self.assertEqual(len(mcp.CATALOG["commands"]),434)
        self.assertEqual(len(mcp.CATALOG["methods"]),22)
        self.assertNotIn("legacy",mcp.CATALOG["routes"])
        for op in mcp.CATALOG["methods"]:
            self.assertIn(op,mcp.CATALOG["commands"])
            self.assertEqual(call(tool("crystal_method",id=op))["result"]["structuredContent"]["id"],op)
        self.assertEqual(25,len(set(n for m in mcp.CATALOG["methods"].values() for n in m["papers"])))

    def test_both_stdio_modes_without_database_or_server(self):
        command = [sys.executable, "-B", build.ROOT/"server_main.py"]
        for readonly in (True, False):
            with self.subTest(readonly=readonly), tempfile.TemporaryDirectory(
                    prefix="MCP 离线 ", dir=Path(__file__).resolve().parent) as temp:
                root = Path(temp)
                self.assertEqual(probe.transcript(command, root, readonly, version=mcp.INFO["version"]), 10)
                self.assertFalse(list(root.rglob("*.sqlite3")))

    def test_probe_never_inherits_host_or_reuses_application_storage(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent) as temp:
            root = Path(temp)
            with patch.dict(os.environ, CRYSTAL_DATA_ROOT="unrelated", USER_DEFINED_OPTION="skip"):
                env = probe._environment(root)
            self.assertNotIn("USER_DEFINED_OPTION", env)
            for key in ("CRYSTAL_DATA_ROOT", "APPDATA", "TEMP", "LOCALAPPDATA", "USERPROFILE", "HOME"):
                self.assertEqual(Path(env[key]), root)
            (root/"already used").touch()
            with patch.object(probe.subprocess, "run") as start, self.assertRaises(ValueError):
                probe.transcript([sys.executable], root, True, version=mcp.INFO["version"])
            start.assert_not_called()

    def test_legacy_negotiation_and_modern_interop(self):
        for version in (*mcp.HANDSHAKES,"2099-01-01"):
            b=mcp.Broker()
            expected = version if version in mcp.HANDSHAKES else mcp.HANDSHAKES[0]
            self.assertEqual(b.handle(initialize(version))["result"]["protocolVersion"],expected)
            request=dict(id="one",method="tools/list",jsonrpc="2.0")
            self.assertEqual(b.handle(request)["error"]["code"],-32600)
            self.assertIsNone(b.handle(dict(method="notifications/initialized",jsonrpc="2.0")))
            tools=b.handle(request)["result"]["tools"]
            self.assertEqual(len(tools),len(mcp.TOOLS))
            self.assertEqual("annotations" in tools[0],expected!="2024-11-05")
            self.assertEqual(b.handle(packet("ping"))["result"]["resultType"],"complete")
            self.assertNotIn("resultType",b.handle(request)["result"])
        self.assertIn("error",call(dict(id=1,jsonrpc="2.0",method="tools/list")))
        bad=packet("server/discover")
        bad["params"]["_meta"][mcp.PREFIX+"protocolVersion"]="2000-01-01"
        self.assertEqual(call(bad)["error"]["code"],-32022)

    def test_deny_paths_extra_keys_and_privileged_calls_before_pairing(self):
        fake="DO-NOT-ECHO"
        for request in (tool("crystal_open",id="nonexistent"),tool("crystal_open",id="import"),
                tool("crystal_suggest",headers=["C:\\private\\"+fake,"X"]),
                tool("crystal_suggest",headers=["x","y"],rows=[[fake]]),
                tool("crystal_ui",action="exec",value=fake),
                tool("crystal_ui",action="tap",node="n1",details=1),
                tool("crystal_ui",action="text",value="hello"),
                tool("crystal_request",route="project/create",verb="GET"),
                tool("crystal_request",route="project/create",verb="POST",params={"name":fake}),
                tool("crystal_request",route="https://localhost/"+fake,verb="POST"),
                tool("crystal_request",route="../tmp/"+fake,verb="GET"),
                tool("crystal_request",route="legacy",verb="POST")):
            response=call(request)
            self.assertNotIn(fake,str(response))
            self.assertTrue(response["result"]["isError"])
        self.assertEqual(call(tool("crystal_exec",path=fake))["error"]["code"],-32602)
        with patch.object(pair,"sessions",return_value={}):
            self.assertTrue(call(tool("crystal_connect"))["result"]["isError"])

    def test_invalid_message_then_recover(self):
        stream=io.BytesIO(b'\xff\n'+b'1'*mcp.MAX_LINE+b'9\n'+b'{"id":4,"id":4}\n'+
            b'[1]\n'+br'{"id":"\ud900"}'+b'\n'+b'{"id":NaN}\n'+
            b'{"jsonrpc":"2.0","method":"unknown"}\n'+json.dumps(packet("ping")).encode()+b'\n')
        out=io.BytesIO()
        mcp.serve(source=stream,sink=out)
        records=[json.loads(row) for row in out.getvalue().splitlines()]
        self.assertEqual([r["error"]["code"] for r in records[:-1]],[-32700]*3+[-32600]+[-32700]*2)
        self.assertEqual(records[-1]["result"]["resultType"],"complete")

    def test_pairing_does_not_attach_to_an_arbitrary_port_or_other_instance(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as temp, patch.dict(os.environ,LOCALAPPDATA=temp):
            root=Path(temp)/"CrystalDataToolkit"
            root.mkdir()
            path=root/"mcp-42.json"
            record={"schema":1,"pid":42,"port":14000,"instance":"a"*32}
            for malformed in [None,{**record,"port":99},{**record,"pid":1},{**record,"instance":"x"},
                              {**record,"port":"14000"}]:
                path.write_text(json.dumps(malformed),encoding="utf8")
                self.assertEqual(pair.sessions(),{})
            path.write_text(json.dumps(record),encoding="utf8")
            self.assertEqual(pair.sessions(),{"42":(14000,"a"*32)})
            client=pair.Session()
            with patch.object(client,"_send",return_value={"state":"pending"}) as send:
                self.assertRaises(pair.Unavailable,client.connect,"10")
                self.assertFalse(send.called)
                code=client.connect("42")["pairingCode"]
                self.assertEqual(len(code),6)
                self.assertEqual(client.connect()["pairingCode"],code)
                path.unlink()
                self.assertRaises(pair.Unavailable,client.request,"status",{})
                self.assertIsNone(client.binding)


if __name__=="__main__":
    unittest.main()
