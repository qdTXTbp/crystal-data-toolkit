"""Independent checks for the clipboard acceptance driver. Never access WinSta0 data."""
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import verify_windows_clipboard as check


class ClipboardValidation(unittest.TestCase):
    def test_terminator_is_aligned_and_required(self):
        text = '0008\tÅ\tμm\r\n100000\t2θ\t🔬'
        raw = text.encode('utf-16-le')
        self.assertEqual(check.unicode_text(raw + b'\0\0' + b'padding'), text)
        for data in (b'', raw, raw+b'\0', b'\x00\xd8\x00\x00'):
            with self.assertRaises(ValueError):
                check.unicode_text(data)

    def test_changed_or_truncated_rows_fail(self):
        cases = json.loads(check.ROWS.read_text('utf8'))
        self.assertEqual(len(cases), 8)
        self.assertEqual(len({row[0] for row in cases}), 8)
        for row in cases:
            self.assertRegex(row[0], r'^0\d{3}$')
            self.assertRegex(row[1], r'Å|μm|2θ|cm⁻¹')
        for data in ('', '1\t0001\t12.5 Å\t"α\tβ"', '1\t1\t12.5 Å\t"α\tβ"'):
            with self.assertRaises(ValueError):
                check.validate(data, cases)

    def test_reject_interactive_station_before_loading_any_api(self):
        with patch.object(check, 'api') as api:
            for label in ('WinSta0', 'Default', '', 'CDTClip-123'):
                with self.assertRaises(ValueError):
                    check.require_hidden(None, label)
            api.assert_not_called()

    @unittest.skipUnless(sys.platform == 'win32', 'Windows station')
    def test_reject_wrong_random_name_before_open_clipboard(self):
        allowed = {'GetProcessWindowStation', 'GetUserObjectInformationW'}
        real_api = check.api
        def station_only(dll, name, *signature):
            self.assertIn(name, allowed)
            return real_api(dll, name, *signature)
        with patch.object(check, 'api', side_effect=station_only):
            with self.assertRaisesRegex(RuntimeError, 'noninteractive'):
                check.read_unicode('CDTClip-' + '0'*32)
