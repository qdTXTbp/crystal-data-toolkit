"""Synthetic verification stages only; never launch a packaged program or visible UI."""
import ctypes as c
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace
import uuid

HERE = Path(__file__).resolve().parent
with patch.object(sys, 'path', [str(HERE.parent / 'packaging'), *sys.path]):
    import smoke_frozen
    import smoke_window as smoke


class WindowSmoke(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory(dir=HERE)))
        self.enterContext(patch.object(smoke_frozen, 'STAGING', self.root))
        self.enterContext(patch.object(smoke_frozen, 'verification_prefix', return_value='verify-v5.0.2-'))
        self.stage = self.root / 'verify-v5.0.2-abcdefgh'
        self.dist = self.stage / '_desktop_build/candidate-v5.0.2-abcdefgh/CrystalDataToolkit'
        self.dist.mkdir(parents=True)
        self.exe = self.dist / (smoke.TITLE + '.exe')
        self.start = self.stage / 'Start.exe'
        self.exe.touch()
        self.start.touch()

    def test_reject_nonstage_targets_before_desktop_creation(self):
        with patch.object(smoke, '_Windows') as windows:
            for dist, launcher in ((self.root, self.start), (self.stage, self.start),
                                   (self.dist / '..' / self.dist.name, self.start),
                                   (self.dist, self.root / 'Start.exe'), (self.dist, self.exe)):
                with self.subTest(dist=dist, launcher=launcher), self.assertRaises(ValueError):
                    smoke.run(self.stage, dist=dist, launcher=launcher)
            windows.assert_not_called()

    def test_two_starts_same_private_desktop_with_or_without_launcher(self):
        for launcher in (None, self.start):
            stage = self.stage if launcher else self.root / 'verify-v5.0.2-12345678'
            if not launcher:
                (stage / 'dist').mkdir(parents=True)
                (stage / 'dist' / self.exe.name).touch()
            windows = Mock()
            with (patch.object(smoke, '_Windows', return_value=windows),
                  patch.object(smoke, 'os', SimpleNamespace(environ={'SystemRoot': 'X:/test'}))):
                if launcher:
                    smoke.run(stage, dist=self.dist, launcher=launcher)
                else:
                    smoke.run(stage)
            self.assertEqual(windows.attempt.call_count, 2)
            a, b = [call.args for call in windows.attempt.call_args_list]
            self.assertEqual(a[:3], b[:3])
            self.assertEqual(a[2], self.exe if launcher else stage / 'dist' / self.exe.name)
            self.assertIsNone(a[3])
            self.assertEqual(b[3], launcher)
            self.assertEqual(b[4].parent, stage)
            self.assertEqual((a[-1], b[-1]), (1, 2))
            windows.release.assert_called_once_with(a[0])

    def test_launcher_wait_rechecks_before_close_and_never_posts_after_failure(self):
        profile = self.stage / '临时配置'
        data = profile / '研究数据'
        marker = data / '备份' / '增量' / 'session.state'
        marker.parent.mkdir(parents=True)
        (data / '项目').mkdir()
        (data / '项目' / 'projects.sqlite3').touch()
        for failure in ('launcher', 'replaced', None):
            marker.write_bytes(b'closed')
            win = Mock()
            win.make_job.return_value = 40
            win.launch.return_value = SimpleNamespace(pid=100, process=10)
            win.members.side_effect = [{200}, set()]
            win.owned_windows.side_effect = [[(200, 300)], [] if failure == 'replaced' else [(200, 300)]]
            win.verified_process.return_value = 20
            win.wait.return_value = 258

            def exited(handle, timeout, label):
                if handle == 10 and failure == 'launcher':
                    raise RuntimeError('launcher')
                marker.write_bytes(b'open' if handle == 10 else b'closed')

            win.exited.side_effect = exited
            args = (win, 1, 'private', self.exe, self.start, profile, 2, 2)
            with self.subTest(failure=failure), patch('builtins.print'):
                if failure:
                    with self.assertRaises(RuntimeError):
                        smoke._Windows.attempt(*args)
                    win.post.assert_not_called()
                else:
                    smoke._Windows.attempt(*args)
                    win.verified_process.assert_called_once_with(40, 200, self.exe)
                    win.post.assert_called_once_with(300, 0x10, 0, 0)
                win.launch.assert_called_once_with(40, 'private', self.start, profile, 2)
                self.assertEqual(win.close.call_args.args, (40,))

    @unittest.skipUnless(sys.platform == 'win32', 'Private desktop requires Windows')
    def test_immediately_exiting_parent_and_its_windowless_child(self):
        win = smoke._Windows()
        name = 'CrystalTest-' + uuid.uuid4().hex
        desktop = win.make(name, None, None, 0, 0xC7, None)
        self.assertTrue(desktop)
        self.addCleanup(win.release, desktop)
        win.isolated(desktop)
        self.assertEqual(win.owned_windows(desktop, set()), [])
        job = win.make_job(None, None)
        self.assertTrue(job)
        child = None
        try:
            limits = smoke.JobLimits(flags=0x2000)
            self.assertTrue(win.limit(job, 9, c.byref(limits), c.sizeof(limits)))
            real_start = win.start
            # Both synthetic processes are console-less. The child only sleeps.
            script = ("import subprocess,sys;subprocess.Popen([sys.executable,'-I','-B','-c',"
                      "'import time;time.sleep(30)'],creationflags=subprocess.CREATE_NO_WINDOW)")
            python = Path(sys.executable).resolve()

            def start(program, cmd, *args):
                self.assertEqual(program, str(python))
                self.assertEqual(cmd.value, f'"{python}"')
                self.assertEqual(args[5], str(self.root))
                line = subprocess.list2cmdline([program, '-I', '-B', '-c', script])
                return real_start(program, c.create_unicode_buffer(line), *args)

            win.start = start
            env = c.create_unicode_buffer(f"SystemRoot={os.environ['SystemRoot']}\0TEMP={self.root}\0TMP={self.root}\0")
            parent = win.launch(job, name, python, self.root, env)
            self.addCleanup(win.close, parent.process)
            win.exited(parent.process, 10000, 'test parent')
            pids = win.members(job)
            self.assertNotIn(parent.pid, pids)
            # Windows may also assign console helpers. Only the expected image qualifies.
            matches = []
            for pid in pids:
                self.assertIsNone(win.verified_process(job, pid, self.exe))
                handle = win.verified_process(job, pid, python)
                if handle:
                    self.addCleanup(win.close, handle)
                    matches.append(handle)
            self.assertEqual(len(matches), 1)
            child = matches[0]
        finally:
            win.close(job)
        self.assertEqual(win.wait(child, 5000), 0)
