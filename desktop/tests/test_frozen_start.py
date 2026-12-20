"""Exercise the packaged entry point without touching user data or opening a socket."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import sys
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

import server_main


class FrozenStartTests(TestCase):
    def setUp(self):
        self.env = {}
        self.enterContext(patch.object(server_main, "os", SimpleNamespace(environ=self.env)))
        self.enterContext(patch.object(sys, "frozen", True, create=True))
        self.out = self.enterContext(redirect_stdout(StringIO()))
        self.err = self.enterContext(redirect_stderr(StringIO()))

    def test_missing_or_blank_session_rejected_before_webhost_import(self):
        # A premature import should fail this test even if serve() is never called.
        with patch.dict(sys.modules, webhost=None):
            for value in (None, "", " \t\r\n", "\u3000"):
                with self.subTest(value=value):
                    if value is not None:
                        self.env["CRYSTAL_DESKTOP_TOKEN"] = value
                    self.err.seek(0)
                    self.err.truncate()
                    with self.assertRaises(SystemExit) as failure:
                        server_main.main([] if value is None else ["--port", "0", "--watch-parent"])
                    self.assertEqual(failure.exception.code, 2)
                    self.assertIn("缺少桌面会话令牌", self.err.getvalue())
                    self.assertNotIn("CRYSTAL_DESKTOP_TOKEN", self.err.getvalue())
                    self.assertEqual(self.out.getvalue(), "")

    def check_service(self, token):
        server, host = Mock(), Mock()
        host.serve.return_value = server, 3210
        events = Mock()
        events.Event.return_value.wait.return_value = True
        with patch.dict(sys.modules, webhost=host), patch.object(server_main, "threading", events):
            self.assertEqual(server_main.main(["--port", "0", "--watch-parent"]), 0)
        host.serve.assert_called_once_with(0, token=token)
        events.Thread.return_value.start.assert_called_once_with()
        server.shutdown.assert_called_once_with()
        server.server_close.assert_called_once_with()
        self.assertEqual(self.out.getvalue(), "PORT 3210\n")
        self.assertEqual(self.err.getvalue(), "")

    def test_frozen_server_forwards_original_session_without_logging(self):
        self.env["CRYSTAL_DESKTOP_TOKEN"] = "synthetic-session-_="
        self.check_service("synthetic-session-_=")

    def test_source_server_keeps_legacy_development_mode(self):
        with patch.object(server_main, "sys", SimpleNamespace()):
            self.check_service("")

    def test_authorized_workers_run_without_desktop_session(self):
        for flag, module in (("--visa-status-worker", "workbench.visa_status_worker"),
                             ("--extension-worker", "workbench.extension_worker")):
            with self.subTest(flag=flag):
                worker = Mock()
                worker.main.return_value = 9
                with patch.dict(sys.modules, {module: worker, "webhost": None}):
                    self.assertEqual(server_main.main([flag]), 9)
                worker.main.assert_called_once_with()
        self.assertEqual(self.out.getvalue(), "")
        self.assertEqual(self.err.getvalue(), "")

    def test_old_ui_stays_disabled(self):
        with patch.dict(sys.modules, webhost=None), self.assertRaises(SystemExit) as failure:
            server_main.main(["--legacy"])
        self.assertEqual(failure.exception.code, 2)
        self.assertIn("已停用", self.err.getvalue())
