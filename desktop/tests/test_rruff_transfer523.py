"""Offline RRUFF transfer contract. No URLs are opened, even in the timing run."""
from email.message import Message
from hashlib import file_digest, sha256
from io import BytesIO
import math
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from threading import Barrier, Event, get_ident
from time import perf_counter, sleep
import unittest
from unittest.mock import patch
from zipfile import BadZipFile, ZipFile, ZipInfo

from workbench import first_run as wizard

KEY = "fair_oriented"
MIB = 1024**2
SPLIT = 8*MIB
ETAG = '"synthetic-1"'


def archive(size, level=1):
    """One reproducible, uncompressed Raman record with an exact ZIP size."""
    info = ZipInfo("Quartz__R90001__synthetic.txt")
    overhead = 22 + 30 + 46 + 2*len(info.filename)
    head = b"##NAMES=Quartz\n##RRUFFID=R90001\n"
    length = size - overhead - len(head)
    row = f"464,{level}0\n".encode()
    raw = BytesIO()
    with ZipFile(raw, "w") as z:
        z.writestr(info, head + (row * (length // len(row) + 1))[:length])
    assert len(raw.getvalue()) == size
    return raw.getvalue()


class Response:
    def __init__(self, raw, start=0, *, headers=None, status=None, stop=None, eof=False,
                 barrier=None, speed=0, first_read=None):
        self.raw = raw
        self.start = start
        self.stop = stop
        self.eof = eof
        self.status = status if status is not None else 206 if start else 200
        self.headers = Message()
        fields = {"ETag": ETAG, "Accept-Ranges": "bytes", "Content-Length": str(len(raw)-start),
                  "Content-Encoding": "identity", "Content-Type": "application/zip"}
        if start:
            fields["Content-Range"] = f"bytes {start}-{len(raw)-1}/{len(raw)}"
        for key, value in {**fields, **(headers or {})}.items():
            if value is not None:
                self.headers[key] = value
        self.closed = False
        self.read_bytes = 0
        self.barrier = barrier
        self.speed = speed
        self.first_read = first_read
        self.threads = set()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def close(self):
        self.closed = True

    def read(self, n):
        if self.closed or n <= 0:
            raise AssertionError("Read on a closed response or unbounded read")
        self.threads.add(get_ident())
        if self.first_read and not self.read_bytes:
            self.first_read()
        pos = self.start + self.read_bytes
        if self.stop is not None and pos >= self.stop:
            if self.eof:
                return b""
            raise ConnectionResetError("Synthetic interrupted transfer")
        end = min(pos + n, len(self.raw), self.stop or len(self.raw))
        if pos >= end:
            return b""
        if self.barrier is not None and self.read_bytes >= MIB:
            # A serial implementation cannot rendezvous halfway through both streams.
            self.barrier.wait(timeout=5)
            self.barrier = None
        if self.speed:
            sleep((end-pos) / self.speed)
        self.read_bytes += end - pos
        return self.raw[pos:end]


class Transfer(wizard.Installer):
    def __init__(self, *responses):
        self.responses = responses
        self.requests = []
        self.samples = []
        super().__init__(self.open_response)

    def open_response(self, url, *, start=0, etag=None):
        index = len(self.requests)
        self.requests.append((url, start, etag))
        if index >= len(self.responses):
            raise AssertionError("Unexpected request")
        item = self.responses[index]
        if isinstance(item, Exception):
            raise item
        return item

    def update(self, **fields):
        with self.lock:
            super().update(**fields)
            self.samples.append(self.status())


class RruffTransfer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.large = archive(SPLIT + 123)
        cls.small = archive(MIB + 37)

    def setUp(self):
        root = Path(__file__).resolve().parents[1] / "flutter_ui/build"
        root.mkdir(parents=True, exist_ok=True)
        self.root = Path(self.enterContext(TemporaryDirectory(dir=root, prefix="rruff-transfer-")))
        self.enterContext(patch("socket.getaddrinfo", side_effect=AssertionError("DNS forbidden")))
        self.enterContext(patch("socket.socket.connect", side_effect=AssertionError("Network forbidden")))
        self.url = wizard.engine._package_url(wizard.engine.rruff_package(KEY))

    def check_transfer(self, data, *responses, start=None):
        transfer = Transfer(*responses)
        with TemporaryDirectory(dir=self.root) as tmp:
            path = Path(tmp) / "package.zip"
            begin = perf_counter()
            transfer.download(KEY, path)
            elapsed = perf_counter() - begin
            with path.open("rb") as saved:
                self.assertEqual(file_digest(saved, "sha256").digest(), sha256(data).digest())
            self.assertEqual(list(path.parent.iterdir()), [path])
        expected = [(self.url, 0, None)]
        if start is not None:
            expected.append((self.url, start, ETAG))
        self.assertEqual(transfer.requests, expected)
        self.assertTrue(all(r.closed for r in responses if isinstance(r, Response)))
        status = transfer.status()
        self.assertEqual(status["received"], len(data))
        if responses[0].headers.get("Content-Length"):
            self.assertEqual(status["total"], len(data))
        self.assertEqual(status["eta_seconds"], 0)
        return transfer, elapsed

    def test_real_request_headers_on_a_mock_transport_and_verified_index(self):
        cut = len(self.large)//2
        replies = Response(self.large), Response(self.large, cut)
        paths = (self.root/"demo.zip", self.root/"index.csv")
        with patch.object(wizard, "build_opener") as builder:
            fake = builder.return_value.open
            fake.side_effect = replies
            wizard.Installer(wizard.fetch).install(KEY, paths, None)
        self.assertEqual(fake.call_count, 2)
        for i, call in enumerate(fake.call_args_list):
            request, = call.args
            self.assertEqual(request.full_url, self.url)
            headers = {key.lower(): value for key, value in request.header_items()}
            self.assertEqual(headers["accept-encoding"], "identity")
            self.assertEqual(headers.get("range"), f"bytes={cut}-" if i else None)
            self.assertEqual(headers.get("if-range"), ETAG if i else None)
        self.assertEqual(set(self.root.iterdir()), set(paths))
        self.assertEqual(paths[0].read_bytes(), self.large)
        self.assertIn("R90001", paths[1].read_text("utf-8-sig"))

    def test_two_ranges_have_no_overlap_gap_or_extra_bytes(self):
        for raw in (archive(SPLIT), self.large):
            with self.subTest(size=len(raw)):
                half = len(raw)//2
                meet = Barrier(2)
                main, tail = Response(raw, barrier=meet), Response(raw, half, barrier=meet)
                service, _ = self.check_transfer(raw, main, tail, start=half)
                self.assertEqual((main.read_bytes, tail.read_bytes), (half, len(raw)-half))
                self.assertTrue(main.threads.isdisjoint(tail.threads))
                self.assertEqual(max(r.get("streams", 0) for r in service.samples), 2)
                received = [r["received"] for r in service.samples if "received" in r]
                self.assertEqual(received, sorted(received))
                self.assertTrue(all(0 <= value <= len(raw) for value in received))
                self.assertFalse(service.status()["resumed"])

    def test_small_or_unverifiable_range_support_stays_single_stream(self):
        for raw, headers in ((archive(SPLIT-1), {}), (self.large, {"ETag": None}),
                             (self.large, {"ETag": "W/"+ETAG}), (self.large, {"ETag": "unquoted"}),
                             (self.large, {"Accept-Ranges": "none"}), (self.large, {"Accept-Ranges": None}),
                             (self.large, {"Content-Length": None})):
            with self.subTest(length=len(raw), headers=headers):
                source = Response(raw, headers=headers)
                service, _ = self.check_transfer(raw, source)
                self.assertEqual(source.read_bytes, len(raw))
                self.assertEqual(max(r.get("streams", 0) for r in service.samples), 1)

    def test_bad_second_response_preserves_the_original_open_stream(self):
        n = len(self.large)
        cut = n//2
        other = archive(n, 9)
        invalid = [{"ETag": '"synthetic-2"'}, {"ETag": None}, {"ETag": "W/"+ETAG},
                   {"Content-Length": str(n-cut-1)}, {"Content-Length": None},
                   {"Content-Range": f"bytes {cut+1}-{n-1}/{n}"},
                   {"Content-Range": f"bytes {cut}-{n-2}/{n}"},
                   {"Content-Range": f"bytes {cut}-{n-1}/{n+1}"},
                   {"Content-Range": f"bytes {cut}-{n-1}/*"}, {"Content-Range": None},
                   {"Content-Encoding": "gzip"}, {"Content-Type": "text/html"}]
        tails = [Response(other, cut, headers=h) for h in invalid]
        switched = Response(other, cut)
        switched.geturl = lambda: self.url + "?variant=other"
        ambiguous = Response(other, cut)
        ambiguous.headers["etag"] = '"synthetic-2"'
        tails.extend([switched, ambiguous])
        tails.extend([Response(other), Response(other, cut, status=416),
                      Response(other, cut, stop=cut+251137), Response(other, cut, stop=cut+251137, eof=True),
                      TimeoutError("Synthetic range timeout")])
        for i, tail in enumerate(tails):
            with self.subTest(index=i):
                main = Response(self.large)
                self.check_transfer(self.large, main, tail, start=cut)
                self.assertEqual(main.read_bytes, n)

    def test_interrupted_single_stream_resumes_at_exact_received_offset(self):
        cut = 305101
        for eof in (True, False):
            with self.subTest(early_eof=eof):
                main = Response(self.small, stop=cut, eof=eof)
                tail = Response(self.small, cut)
                service, _ = self.check_transfer(self.small, main, tail, start=cut)
                self.assertEqual(main.read_bytes + tail.read_bytes, len(self.small))
                self.assertTrue(service.status()["resumed"])

    def test_interrupted_first_half_discards_already_written_suffix_and_recovers_once(self):
        cut, split = 1048581, len(self.large)//2
        suffix_done = Event()
        main = Response(self.large, stop=cut)
        tail = Response(archive(len(self.large), 7), split)
        continuation = Response(self.large, cut)
        main.first_read = lambda: self.assertTrue(suffix_done.wait(timeout=5))
        close = tail.close

        def signal_closed():
            close()
            suffix_done.set()

        tail.close = signal_closed
        service = Transfer(main, tail, continuation)
        path = self.root/"recovered.zip"
        service.download(KEY, path)
        self.assertEqual(service.requests, [(self.url, 0, None), (self.url, split, ETAG), (self.url, cut, ETAG)])
        self.assertEqual(tail.read_bytes, len(self.large)-split)
        self.assertEqual(path.read_bytes(), self.large)
        self.assertEqual(service.status()["received"], len(self.large))
        self.assertTrue(service.status()["resumed"])
        self.assertTrue(all(r.closed for r in service.responses))

    def test_resume_retry_is_bounded_and_requires_the_original_location(self):
        cut = 221003
        wrong = Response(self.small, cut)
        wrong.geturl = lambda: self.url + "?variant=other"
        for retry in (wrong, Response(self.small, cut, stop=cut+891)):
            with self.subTest(response=retry):
                transfer = Transfer(Response(self.small, stop=cut), retry)
                self.no_delivery(transfer)
                self.assertEqual(transfer.requests, [(self.url, 0, None), (self.url, cut, ETAG)])
                self.assertTrue(all(r.closed for r in transfer.responses))

    def test_200_after_interruption_restarts_from_zero_with_new_version(self):
        cut = 305101
        new = archive(len(self.small)-207, 8)
        main = Response(self.small, stop=cut)
        restart = Response(new, headers={"ETag": '"synthetic-2"'})
        transfer, _ = self.check_transfer(new, main, restart, start=cut)
        self.assertFalse(transfer.status()["resumed"])
        self.assertEqual((main.read_bytes, restart.read_bytes), (cut, len(new)))

    def test_invalid_resume_and_unverified_truncation_publish_nothing(self):
        cut = 305101
        altered = archive(len(self.small), 7)
        for headers in ({"ETag": '"synthetic-2"'}, {"ETag": None}, {"Content-Range": None},
                        {"Content-Length": str(len(altered)-cut-1)}, {"Content-Encoding": "gzip"},
                        {"Content-Range": f"bytes {cut}-{len(altered)-1}/{len(altered)+1}"}):
            with self.subTest(headers=headers):
                main = Response(self.small, stop=cut)
                bad = Response(altered, cut, headers=headers)
                self.no_delivery(Transfer(main, bad))
                self.assertTrue(main.closed and bad.closed)
        for headers in ({"ETag": "W/"+ETAG}, {"ETag": None}, {"Content-Length": None}):
            with self.subTest(headers=headers):
                service = Transfer(Response(self.small, headers=headers, stop=cut))
                self.no_delivery(service)
                self.assertEqual(service.requests, [(self.url, 0, None)])

    def no_delivery(self, service):
        with TemporaryDirectory(dir=self.root) as tmp:
            files = (Path(tmp)/"demo.zip", Path(tmp)/"index.csv")
            with self.assertRaises((OSError, ValueError, BadZipFile)):
                service.install(KEY, files, None)
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_checksum_failure_after_a_valid_range_never_publishes_an_index(self):
        raw = self.large
        cut = len(raw)//2
        pos = cut + 71
        damaged = raw[:pos] + bytes([raw[pos] ^ 1]) + raw[pos+1:]
        service = Transfer(Response(raw), Response(damaged, cut))
        self.no_delivery(service)
        self.assertEqual(len(service.requests), 2)
        self.assertEqual(service.status()["stage"], "verify")

    def test_cancellation_closes_both_responses_and_discards_staging(self):
        cut = len(self.large)//2
        second = Response(self.large, cut)
        service = Transfer(Response(self.large), second)
        second.first_read = service.stop.set
        files = (self.root/"demo.zip", self.root/"index.csv")
        with self.assertRaises(wizard.Cancelled):
            service.install(KEY, files, None)
        self.assertTrue(all(r.closed for r in service.responses))
        self.assertEqual(len(service.requests), 2)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_out_of_bounds_length_and_unsolicited_partial_response(self):
        ambiguous = Response(self.small)
        ambiguous.headers["content-length"] = "42"
        for response in (ambiguous, Response(self.small, headers={"Content-Length": str(513*MIB)}),
                         Response(self.small, headers={"Transfer-Encoding": "chunked"}),
                         Response(self.small, headers={"Content-Encoding": "gzip"}),
                         Response(self.small, status=206), Response(self.small, status=416)):
            with self.subTest(status=response.status):
                service = Transfer(response)
                self.no_delivery(service)
                self.assertEqual(response.read_bytes, 0)
                self.assertTrue(response.closed)

    def test_synthetic_equal_rate_medians_and_progress(self):
        # Report timings, do not fail on a noisy CI host. Concurrent reading
        # is proven independently with Barrier, and traffic is measured here.
        raw = self.large
        rate = 16*MIB
        samples = {1: [], 2: []}
        for order in ((1, 2), (2, 1), (1, 2)):
            for count in order:
                if count == 1:
                    responses = [Response(raw, headers={"Accept-Ranges": "none"}, speed=rate)]
                    offset = None
                else:
                    offset = len(raw)//2
                    responses = [Response(raw, speed=rate), Response(raw, offset, speed=rate)]
                service, duration = self.check_transfer(raw, *responses, start=offset)
                samples[count].append(duration)
                self.assertEqual(sum(r.read_bytes for r in responses), len(raw))
                readings = [s for s in service.samples if 0 < s.get("received", 0) < len(raw)]
                self.assertTrue(readings)
                self.assertTrue(any(s.get("rate_bps", 0) > 0 and s.get("eta_seconds") is not None
                                    for s in readings))
                for s in readings:
                    self.assertEqual(s["total"], len(raw))
                    for metric in ("rate_bps", "eta_seconds"):
                        if s.get(metric) is not None:
                            self.assertTrue(math.isfinite(s[metric]) and s[metric] >= 0)
        one, two = (median(samples[i]) for i in (1, 2))
        print(f"RRUFF simulated, 3 runs per mode, {len(raw)} bytes/run, {rate/MIB:g} MiB/s per stream. "
              f"Median serial {one:.4f} s, parallel {two:.4f} s, ratio {one/two:.2f}x.")


if __name__ == "__main__":
    unittest.main()
