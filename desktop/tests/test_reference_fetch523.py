"""Transport contracts for reference lookups; synthetic HTTPS and a fake clock only."""
from http.client import IncompleteRead
import gzip
from threading import BoundedSemaphore
from unittest import TestCase
from unittest.mock import Mock, patch

from workbench import reference_online523 as online
from workbench.reference_directory523 import DIRECT


HOST = "public.example"
URL = "https://" + HOST + "/entry"
_AUTO = object()


class _Clock:
    def __init__(self):
        self.now = 100.
        self.pauses = []

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.pauses.append(seconds)
        self.now += seconds


class _Reply:
    """A streaming response; length is bytes remaining, as in HTTPResponse."""
    def __init__(self, data=b"ok", *, length=_AUTO, status=200, headers=None,
                 block=65536, before_read=None):
        self.data = data
        self.status = status
        self.length = len(data) if length is _AUTO else length
        self.headers = headers or {}
        self.block = block
        self.before_read = before_read
        self.sizes = []
        self.offset = 0
        self.closed = False

    def getheader(self, key, default=None):
        return self.headers.get(key, default)

    def read1(self, size):
        if self.closed:
            raise AssertionError("Attempted a read after close")
        self.sizes.append(size)
        if self.before_read:
            self.before_read()
        chunk = self.data[self.offset:self.offset+min(size, self.block)]
        self.offset += len(chunk)
        if self.length is not None:
            self.length -= len(chunk)
        return chunk

    def close(self):
        self.closed = True

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


class ReferenceFetch(TestCase):
    def setUp(self):
        self.clock = _Clock()
        self.slot = BoundedSemaphore(1)
        self.last = {}
        self.context = object()
        self.create_context = Mock(return_value=self.context)
        self.reply = _Reply()
        self.connections = []
        self.sent = []
        self.network = Mock(side_effect=AssertionError("Network is forbidden in this suite"))
        self.open = Mock(side_effect=self._open)
        for layer in (
            patch("socket.create_connection", self.network),
            patch.object(online, "time", self.clock),
            patch.object(online, "_NETWORK", self.slot),
            patch.object(online, "_LAST", self.last),
            patch.object(online.ssl, "create_default_context", self.create_context),
            patch.object(online.http.client, "HTTPSConnection", self.open),
        ):
            layer.start()
            self.addCleanup(layer.stop)
        self.addCleanup(self.network.assert_not_called)
        self.fetch = online.ApprovedFetch([HOST])

    def _open(self, host, *, timeout, context):
        self.assertIs(context, self.context)
        self.assertGreater(timeout, 0)
        self.assertLessEqual(timeout, 10)
        conn = Mock()
        conn.request.side_effect = lambda method, target, body=None, headers=None: self.sent.append(
            (host, method, target, body, headers))
        conn.getresponse.return_value = self.reply
        self.connections.append(conn)
        return conn

    def assert_released(self):
        self.assertTrue(self.slot.acquire(blocking=False), "network slot leaked")
        self.slot.release()
        for conn in self.connections:
            conn.close.assert_called_once()

    def test_https_get_forwards_only_encoded_path_and_query(self):
        path = "/ref/Al%202?name=%E7%9F%B3%E8%8B%B1+%26+SiO2&n=1&n=2"
        self.reply = _Reply(b"synthetic", block=2)
        self.assertEqual(self.fetch("https://"+HOST+path), b"synthetic")
        self.create_context.assert_called_once_with()
        (host, method, target, body, headers), = self.sent
        self.assertEqual((host, method, target, body), (HOST, "GET", path, None))
        self.assertEqual(set(headers), {"Accept-Encoding", "Connection", "User-Agent"})
        self.assertEqual(headers["Accept-Encoding"], "gzip, identity")
        self.assertEqual(headers["Connection"], "close")
        self.assertTrue(headers["User-Agent"].startswith("CrystalDataToolkit/"))
        self.assertGreater(len(self.reply.sizes), 1)
        self.assert_released()

    def test_bad_scheme_host_credentials_port_fragments_or_controls_never_connect(self):
        for url in (
            "http://public.example/entry", "file:///unused", "https://public.example",
            "https://private.example/entry", "https://public.example.invalid/entry",
            "https://sub.public.example/entry", "https://public.example:8080/entry",
            "https://u@public.example/entry", "https://public.example@other.example/entry",
            URL + "#fragment", URL + "\r\nX-Other: header", URL+"\\part", URL+"\t",
            URL + "/未编码", URL + "\x7f", URL+"x"*5001, None,
        ):
            with self.subTest(url=str(url)[:50]), self.assertRaises(ValueError):
                self.fetch(url)
        self.open.assert_not_called()
        self.assertEqual(self.fetch.requests, 0)
        self.assert_released()

    def test_redirect_even_to_same_host_and_encoded_content_are_not_followed(self):
        for status in (301, 302, 303, 307, 308):
            for location in (URL+"/new", "https://other.example/path"):
                self.reply = _Reply(status=status, headers={"Location":location})
                before = len(self.sent)
                with self.assertRaises(ValueError):
                    online.ApprovedFetch([HOST])(URL)
                self.assertEqual(len(self.sent), before+1)
                self.assertFalse(self.reply.sizes)
        self.reply = _Reply(headers={"Content-Encoding":"br"})
        with self.assertRaises(ValueError):
            self.fetch(URL)
        self.assertFalse(self.reply.sizes)
        self.assert_released()

    def test_not_found_rate_limited_authorization_and_other_statuses_are_distinct(self):
        for code, typ, text in ((404, ValueError, "接口不可用"), (429, ValueError, "限流"),
                                (501, ValueError, "HTTP 501"),
                                (401, ValueError, "授权"), (403, ValueError, "授权"),
                                (500, ValueError, "来源"), (206, ValueError, "来源")):
            self.reply = _Reply(status=code)
            with self.subTest(status=code), self.assertRaisesRegex(typ, text):
                self.fetch(URL)
            self.assertFalse(self.reply.sizes)
        self.assert_released()

    def test_busy_provider_has_priority_over_transport_fallback(self):
        for code, hint, expected in ((429, "17", 17), (503, "35", 35),
                                     (503, "invalid-date", 60)):
            self.reply = _Reply(status=code, headers={"Retry-After": hint})
            with self.subTest(code=code, hint=hint), self.assertRaises(online.ProviderBusy) as ctx:
                self.fetch(URL)
            self.assertEqual(ctx.exception.retry_after, expected)
            self.assertFalse(self.reply.sizes)
            self.assertTrue(self.reply.closed)
        self.reply = _Reply(status=503)
        with self.assertRaises(online.NetworkUnavailable):
            self.fetch(URL)
        self.assert_released()

    def test_gzip_stream_decodes_incrementally_and_reuses_tls_context(self):
        body = ("结构资料 · SiO2\n"*1600).encode()
        packed = gzip.compress(body)
        self.assertLess(len(packed), len(body))
        for length in (None, len(packed)):
            self.reply = _Reply(packed, headers={"Content-Encoding":"GZIP"}, length=length, block=7)
            before = self.fetch.left
            self.assertEqual(self.fetch(URL), body)
            self.assertEqual(self.fetch.transport, HOST)
            self.assertEqual(before-self.fetch.left, len(body))
            self.assertEqual(self.reply.offset, len(packed))
        self.create_context.assert_called_once_with()
        self.assert_released()

    def test_gzip_truncation_crc_trailing_data_and_expansion_are_rejected(self):
        data = gzip.compress(b"A"*300)
        for payload in (b"bad", data[:-1], data+b"tail", data+data, data[:-5]+b"01234"):
            self.reply = _Reply(payload, headers={"Content-Encoding":"gzip"}, block=13)
            with self.subTest(size=len(payload)), self.assertRaises(ValueError):
                self.fetch(URL)
            self.assertTrue(self.reply.closed)
        with patch.object(online, "MAX_RECORD", 256):
            for size in (256, 257, 1000000):
                self.reply = _Reply(gzip.compress(b"B"*size), length=None, headers={"Content-Encoding":"gzip"})
                fetch = online.ApprovedFetch([HOST])
                if size == 256:
                    self.assertEqual(len(fetch(URL)), size)
                else:
                    with self.assertRaises(ValueError):
                        fetch(URL)
                    self.assertLessEqual(self.reply.offset, 257)
            self.reply = _Reply(data, length=len(data)+1, headers={"Content-Encoding":"gzip"})
            with self.assertRaises(ValueError):
                self.fetch(URL)
        self.assert_released()

    def test_certificate_failure_cannot_trigger_a_mirror_or_stale_row(self):
        self.open.side_effect = online.ssl.SSLCertVerificationError("private")
        with self.assertRaisesRegex(ValueError,"证书") as problem:
            online.search("refractiveindex", "SiO2")
        self.assertNotIsInstance(problem.exception, online.NetworkUnavailable)
        self.open.assert_called_once()
        self.assert_released()

    def test_access_restrictions_and_transient_errors_are_separate(self):
        for status in (457, 401, 403, 429, 408, 502, 504):
            self.reply = _Reply(status=status)
            with self.assertRaises(ValueError) as problem:
                self.fetch(URL)
            self.assertEqual(isinstance(problem.exception, online.NetworkUnavailable), status in (408,502,504))
        self.assert_released()

    def test_declared_size_rejected_without_body_and_missing_length_is_bounded(self):
        self.assertEqual(online.MAX_RECORD, 8*1024**2)
        self.reply = _Reply(length=online.MAX_RECORD+1)
        with self.assertRaises(ValueError):
            self.fetch(URL)
        self.assertFalse(self.reply.sizes)
        with patch.object(online,"MAX_RECORD",65537):
            self.reply = _Reply(b"a"*70000, length=None)
            with self.assertRaises(ValueError):
                online.ApprovedFetch([HOST])(URL)
            self.assertLessEqual(max(self.reply.sizes),65536)
            self.assertLessEqual(self.reply.offset,65538)
            self.reply = _Reply(b"b"*65537, length=None)
            self.assertEqual(len(online.ApprovedFetch([HOST])(URL)),65537)
        self.assert_released()

    def test_total_budget_respects_remainder_and_rejects_more_after_last_byte(self):
        with patch.object(online, "MAX_RECORD", 8):
            fetch = online.ApprovedFetch([HOST])
            self.assertEqual(fetch.left,16)
            for body in (b"12345678",b"abcdef"):
                self.reply = _Reply(body)
                self.assertEqual(fetch(URL), body)
            self.reply = _Reply(b"too long")
            with self.assertRaises(ValueError):
                fetch(URL)
            self.assertFalse(self.reply.sizes)
            self.reply = _Reply(b"xy")
            self.assertEqual(fetch(URL), b"xy")
            before = self.open.call_count
            with self.assertRaises(ValueError):
                fetch(URL)
            self.assertEqual(self.open.call_count, before)
        self.assert_released()

    def test_request_count_and_host_spacing(self):
        for _ in range(8):
            self.reply = _Reply()
            self.fetch(URL)
        with self.assertRaises(ValueError):
            self.fetch(URL)
        self.assertEqual(self.open.call_count, 8)
        self.assertEqual(len(self.clock.pauses), 7)
        for pause in self.clock.pauses:
            self.assertAlmostEqual(pause, .30)
        self.assert_released()

    def test_empty_or_truncated_body_and_transport_interrupt_do_not_return_partial_bytes(self):
        for body, length in ((b"",None), (b"",0), (b"abc",5)):
            self.reply = _Reply(body, length=length)
            with self.assertRaises(ValueError):
                self.fetch(URL)
        for error in (IncompleteRead(b"x", 3), TimeoutError("private"), OSError("private")):
            self.reply = _Reply(block=1, before_read=Mock(side_effect=[None,error]))
            with self.assertRaisesRegex(ValueError, "数据源") as failure:
                self.fetch(URL)
            self.assertNotIn("private", str(failure.exception))
            self.assertEqual(self.reply.offset,1)
        self.assert_released()

    def test_saturation_and_failure_to_establish_connection_never_leak_slots(self):
        gate = Mock()
        gate.acquire.return_value = False
        with patch.object(online, "_NETWORK", gate), self.assertRaisesRegex(ValueError,"稍后"):
            self.fetch(URL)
        self.open.assert_not_called()
        gate.release.assert_not_called()
        self.open.side_effect = TimeoutError("private")
        with self.assertRaisesRegex(ValueError, "数据源"):
            self.fetch(URL)
        self.assert_released()

    def test_expired_request_and_overdue_stream(self):
        self.clock.now += 33
        with self.assertRaises(ValueError):
            self.fetch(URL)
        self.open.assert_not_called()
        self.reply = _Reply(b"first", before_read=lambda: self.clock.sleep(33))
        with self.assertRaises(ValueError):
            online.ApprovedFetch([HOST])(URL)
        self.assert_released()

    def test_deadline_expires_during_host_throttle_before_a_get_can_leave(self):
        self.last[HOST] = self.clock.now
        self.fetch.deadline = self.clock.now + .1
        with self.assertRaises(ValueError):
            self.fetch(URL)
        self.open.assert_not_called()
        self.assertFalse(self.sent)
        self.assert_released()
        # A short but still valid request cannot receive the full 10 s timeout.
        valid = online.ApprovedFetch([HOST])
        valid.deadline = self.clock.now + 1
        self.assertEqual(valid(URL), b"ok")
        self.assertLessEqual(self.open.call_args.kwargs["timeout"], 1)
        self.assert_released()

    def test_incomplete_and_interrupted_transfers_also_debit_received_bytes(self):
        before = self.fetch.left
        self.reply = _Reply(b"abc", length=5)
        with self.assertRaises(ValueError):
            self.fetch(URL)
        self.assertEqual(self.fetch.left, before-3)
        self.reply = _Reply(b"1234", block=2, before_read=Mock(side_effect=[None, TimeoutError()]))
        with self.assertRaises(ValueError):
            self.fetch(URL)
        self.assertEqual(self.fetch.left, before-5)
        self.assert_released()

    def test_every_response_is_closed_even_when_headers_or_body_are_rejected(self):
        for reply in (_Reply(status=429), _Reply(status=301), _Reply(b"abc", length=5),
                      _Reply(length=online.MAX_RECORD+1)):
            self.reply = reply
            with self.assertRaises(ValueError):
                self.fetch(URL)
            self.assertTrue(reply.closed)
        self.reply = _Reply()
        self.assertEqual(self.fetch(URL), b"ok")
        self.assertTrue(self.reply.closed)
        self.assert_released()

    def test_send_and_receive_failures_both_close_the_connection(self):
        for failing_method in ("request", "getresponse"):
            def broken(*args, **kwargs):
                conn = self._open(*args, **kwargs)
                getattr(conn, failing_method).side_effect = OSError("private transport detail")
                return conn
            self.open.side_effect = broken
            with self.assertRaises(ValueError) as error:
                self.fetch(URL)
            self.assertNotIn("private", str(error.exception))
            self.assert_released()

    def test_all_direct_search_adapters_construct_an_allowed_https_url(self):
        # 404 short-circuits *before* any response parser or desk code.
        for source in sorted(DIRECT.keys()-{"rruff"}):
            before = len(self.sent)
            self.reply = _Reply(status=404)
            with self.subTest(source=source):
                if source == "pubchem":  # PUG encodes a missing compound in the status.
                    self.assertEqual(online.search(source, "SiO2", limit=1), [])
                else:
                    with self.assertRaisesRegex(ValueError, "HTTP 404") as missing:
                        online.search(source, "SiO2", limit=1)
                    self.assertNotIsInstance(missing.exception, online.NoHit)
                self.assertEqual(len(self.sent), before+1)
                host, _, path, _, _ = self.sent[-1]
                self.assertIn(host, online._adapter(source)[1])
                self.assertTrue(path.startswith("/"))
        self.assert_released()

    def test_missing_individual_structure_is_an_empty_hit_not_a_failed_collection(self):
        for source, ident in (("heas", "mp-1021503"), ("materials_project", "mp-1"),
                              ("oqmd", "id:4065228"), ("aflow", "id:aflow:1234")):
            self.reply = _Reply(status=404)
            with self.subTest(source=source):
                self.assertEqual(online.search(source, ident), [])
        self.assert_released()

    def test_connection_errors_are_actionable_without_leaking_request_details(self):
        for exc, label, transient in ((TimeoutError, "超时", True),
                                      (online.socket.gaierror, "域名", True),
                                      (online.ssl.SSLError, "安全连接", False)):
            self.open.side_effect = exc("private-connection-info")
            with self.subTest(exc=exc), self.assertRaisesRegex(ValueError, label) as error:
                self.fetch(URL)
            self.assertNotIn("private", str(error.exception))
            self.assertEqual(isinstance(error.exception, online.NetworkUnavailable), transient)
        self.assert_released()

    def test_structure_record_routes_are_allowed_without_fetching_any_data(self):
        for source, sample_id in (
            ("cod","1234567"), ("optimade","1234567"), ("oqmd","demo"),
            ("materials_project","mp-123"), ("aflow","aflow:1234"), ("nomad","demo"),
        ):
            self.reply = _Reply(status=404)
            with self.subTest(source=source), self.assertRaises(online.NoHit):
                online.acquire(source, sample_id)
        self.assert_released()

    def test_optical_catalog_and_selected_record_both_use_allowed_paths(self):
        # No real database. Check only the second request's host and encoded
        # origin-form target, with 404 terminating the operation there.
        catalog = b"""- SHELF: main
  name: Demo
  content:
    - BOOK: Sample
      name: Sample
      content:
        - PAGE: Record
          name: Demo
          data: main/Sample/nk/Record example.yml
"""
        replies = iter([_Reply(catalog), _Reply(status=404)])
        def connection(*args, **kwargs):
            self.reply = next(replies)
            return self._open(*args, **kwargs)
        self.open.side_effect = connection
        with self.assertRaises(online.NoHit):
            online.acquire("refractiveindex", "main/Sample/Record")
        self.assertEqual(len(self.sent), 2)
        self.assertEqual(self.sent[0][0], self.sent[1][0])
        self.assertIn(self.sent[1][0], online._adapter("refractiveindex")[1])
        self.assertTrue(self.sent[1][2].endswith("/main/Sample/nk/Record%20example.yml"))
        self.assert_released()
