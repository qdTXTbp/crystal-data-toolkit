"""The publication evidence reader must not hide lost precision or unsafe CSV."""
import csv
from io import StringIO
import unittest

from verify_research_output523 import csv_field
from workbench.app import csv_result


class PublicationCsvContract(unittest.TestCase):
    def check_cells(self, pairs):
        data = {"research": True, "rows": [{"U²³ (Å²)": value} for value, _ in pairs]}
        actual = list(csv.reader(StringIO(csv_result(data).decode("utf-8-sig"), newline="")))
        self.assertEqual(actual[0], ["U²³ (Å²)"])
        for (source, expected), row in zip(pairs, actual[1:], strict=True):
            with self.subTest(source=source):
                self.assertEqual(row, [expected])
                self.assertEqual(csv_field(source), expected)

    def test_signed_measurements_keep_sign_precision_and_uncertainty(self):
        self.check_cells([(v, v) for v in (
            "-0.0004(1)", "-0.0020(3)", "+2", "-.75", "+4.", "-0.020(3)e+2", "+7E-9(2)",
            "-4.5e-6", "Si1", "未测", "0.123(7)",
        )] + [(None, ""), (-0.002, "-0.002")])

    def test_formula_prefix_never_qualifies_as_a_signed_measurement(self):
        self.check_cells([(v, "'" + v) for v in (
            "-0.0004(1)+1", "+1+2", "-4(2)(3)", "-1e", "=1", "@A1", "+.3/2",
            "+1(2)E4(7)", "\t-12", "\u200b-1", "\ufeff=0", " -2.1", "-2.1 ", "-１２",
        )])


if __name__ == "__main__":
    unittest.main()
