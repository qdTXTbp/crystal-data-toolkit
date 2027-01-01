"""Synthetic, in-memory checks of the figure workflow. No charts, dialogs or files are produced."""
from collections import OrderedDict
from contextlib import contextmanager
from copy import deepcopy
from io import BytesIO
from math import isfinite
from pathlib import PureWindowsPath
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from server import export_prompt, figure_delivery, ternary_table
from workbench import figure_proof, paper_tables, result_tables, sc_fonts


@contextmanager
def _table(contents, name="演示.csv"):
    """Keep the real parser and delimiter detection. Only replace the filesystem boundary."""
    raw = contents.encode("utf-8") if isinstance(contents, str) else contents
    source = SimpleNamespace(name=name, is_file=lambda: True, read_bytes=lambda: raw,
                             open=lambda mode: BytesIO(raw))
    with patch.object(ternary_table, "Path", return_value=source):
        yield name


class TernaryInput(TestCase):
    def test_rowwise_normalization_preserves_component_and_group_order(self):
        source = ("\ufeff# 合成示例\nNa+K,Ca,空位,组别\n"
                  '65,25,10,"甲,乙"\n0,1,0,  丙  \n2e-8,3e-8,5e-8,"甲,乙"\n')
        with _table(source, "练习.CSV") as path:
            self.assertEqual(ternary_table.chart_hint(path), {"chart_hint": "ternary"})
            points, labels, groups = ternary_table.read_components(path)
        self.assertEqual(labels, ("Na+K", "Ca", "空位"))
        self.assertEqual(groups, ["甲,乙", "丙", "甲,乙"])
        for actual, expected in zip(points, [(.65, .25, .1), (0, 1, 0), (.2, .3, .5)], strict=True):
            self.assertAlmostEqual(sum(actual), 1)
            for value, fraction in zip(actual, expected, strict=True):
                self.assertTrue(isfinite(value))
                self.assertAlmostEqual(value, fraction)

    def test_headerless_input_keeps_the_first_point_and_explicit_labels(self):
        with _table("1 2 1\n2 1 1\n1 1 2\n", "练习.dat") as path:
            self.assertFalse(ternary_table.chart_hint(path))
            points, labels, groups = ternary_table.read_components(path, " Ab , An, Or ")
            self.assertEqual(labels, ("Ab", "An", "Or"))
            self.assertEqual(points[0], (.25, .5, .25))
            self.assertIsNone(groups)
            for invalid in ("A,A,C", "A,,C", "A,B", "A,B,C,D"):
                with self.subTest(labels=invalid), self.assertRaises(ValueError):
                    ternary_table.read_components(path, invalid)

    def test_tab_file_keeps_textual_group_ids_and_explicit_labels(self):
        source = ("Ca\tMg\tFe\tGrOuP\n1\t1\t2\t01\n"
                  "3\t2\t1\t1\n5\t1\t2\t第一组\n").encode("gb18030")
        with _table(source, "练习.tsv") as path:
            points, labels, groups = ternary_table.read_components(path, "钙,镁,铁")
        self.assertEqual(labels, ("钙", "镁", "铁"))
        self.assertEqual(groups, ["01", "1", "第一组"])
        self.assertEqual(points[0], (.25, .25, .5))

    def test_invalid_compositions_never_silently_disappear(self):
        for first in ("1,,2", "x,1,2", "1,2", "-1,2,3", "0,0,0", "inf,1,1",
                      "nan,1,1", "1e308,1e308,0", "1,2,3,4", "1,2,3,4,5"):
            with self.subTest(first=first), _table(first + "\n1,2,3\n2,3,4\n3,4,5\n") as path:
                with self.assertRaisesRegex(ValueError, r"第\s*1\s*行"):
                    ternary_table.read_components(path)
        for data in ("Ca,Mg,Fe\n1,2,3\n2,3,4", "Ca,Ca,Fe\n1,2,3\n2,3,4\n3,4,5",
                     "Ca,Mg,Fe,group\n1,2,3,甲\n2,3,4, \n3,4,5,乙"):
            with self.subTest(data=data), _table(data) as path, self.assertRaises(ValueError):
                ternary_table.read_components(path)

    def test_hint_accepts_explicit_members_and_valid_group_headers(self):
        for header, sep in (("Or Ab An", "\t"), ("组分1 组分2 组分3", ";"),
                            ("A B C GrOuP", ","), ("Na+K Ca □ 类别", "\t")):
            with self.subTest(header=header), _table(sep.join(header.split()) + "\n", "演示.tsv") as path:
                self.assertEqual(ternary_table.chart_hint(path).get("chart_hint"), "ternary")

    def test_hint_rejects_invalid_fourth_columns_consistently_with_import(self):
        for header in ("Ca,Mg,Fe,总量", "Na+K,Ca,空位,样品编号", "A,B,C,备注", "Ca,Mg,Fe,"):
            with self.subTest(header=header), _table(header + "\n1,2,3,0\n"*3) as path:
                self.assertFalse(ternary_table.chart_hint(path))
                with self.assertRaisesRegex(ValueError, "分组"):
                    ternary_table.read_components(path)

    def test_no_guess_from_file_name_or_numeric_sums_or_incomplete_input(self):
        for data in ("", "10,20,70\n", "A,B,C\n", "X,Y,Z\n", "Ca,Ca,Fe\n",
                     "Ca,Mg,Fe,分组,说明\n", '"Ca,Mg,Fe', b"\xff", "#" + "x"*9000 + "\nCa,Mg,Fe"):
            with self.subTest(data=str(data)[:30]), _table(data, "Ca-Mg-Fe.csv") as path:
                self.assertFalse(ternary_table.chart_hint(path))
        with _table("Ca,Mg,Fe\n", "练习.xlsx") as path:
            self.assertFalse(ternary_table.chart_hint(path))
            with self.assertRaises(ValueError):
                ternary_table.read_components(path)
        with patch.object(ternary_table, "Path", side_effect=FileNotFoundError):
            self.assertFalse(ternary_table.chart_hint("missing.csv"))
        self.assertFalse(ternary_table.chart_hint(None))


_COORDS = ("分数坐标 x", "分数坐标 y", "分数坐标 z")


class TableHeadings(TestCase):
    def test_only_a_complete_ordered_fractional_block_spans_three_columns(self):
        self.assertEqual(result_tables.coordinate_columns(_COORDS), 0)
        head = ["标签", *_COORDS, "占位率"]
        self.assertEqual(result_tables.coordinate_columns(head), 1)
        doc = result_tables.html_table(head, [["A&B", .1, .2, .3, 1]], 3)
        self.assertIn('scope="colgroup"', doc)
        self.assertIn('colspan="3"', doc)
        self.assertIn("A&amp;B", doc)
        for name in _COORDS:
            self.assertIn(f'aria-label="{name}"', doc)
        for flat in (["X", "Y", "Z"], ["X (Å)", "Y (Å)", "Z (Å)"], _COORDS[:2],
                     _COORDS[::-1], [_COORDS[0], "标签", *_COORDS[1:]]):
            with self.subTest(head=flat):
                self.assertIsNone(result_tables.coordinate_columns(flat))
                self.assertNotIn("colgroup", result_tables.html_table(flat, [], 3))

    def test_alias_preserves_original_unit_without_duplication_or_conversion(self):
        heading = "反算浓度 (mg/L)"
        field = dict(heading=heading, unit_suffix=paper_tables.unit_suffix(heading))
        self.assertEqual(paper_tables.paper_heading(field, "浓度"), "浓度 (mg/L)")
        self.assertEqual(paper_tables.paper_heading(field, "浓度 [mg/L]"), "浓度 [mg/L]")
        self.assertEqual(paper_tables.unit_suffix("原谱（同网格）"), "")
        self.assertEqual(paper_tables.unit_suffix("响应 (mV/(mg/L))", "mV/(mg/L)"), " (mV/(mg/L))")
        for alias in ("浓度 (μg/L)", "浓度 [g/L]", "浓度（mol/L）", "浓度 [ppm]",
                      "浓度(μg/mL)", "浓度 [mg/L/s]", "浓度 (mg/dL)"):
            with self.subTest(alias=alias), self.assertRaisesRegex(ValueError, "单位"):
                paper_tables.paper_heading(field, alias)

    def test_precision_and_missing_values_are_distinct(self):
        self.assertEqual(paper_tables.printed(None, 4), "—")
        self.assertEqual(paper_tables.printed(0, 4), "0.0000")
        self.assertNotEqual(float(paper_tables.printed(1.2e-8, 4)), 0)
        self.assertEqual(paper_tables.printed("1.234(5)", 2), "1.234(5)")
        for digits in (-1, 13, True, 1.5):
            with self.subTest(digits=digits), self.assertRaises(ValueError):
                paper_tables.validate_fields([dict(key="a", decimals=digits)], ["a"])


class TableLayout(TestCase):
    def setUp(self):
        import matplotlib as mpl
        # page_layout measures text only. No canvas, axes or chart exporter are invoked.
        self.enterContext(mpl.rc_context(sc_fonts.print_fonts()))
        self.paper = dict(title="合成表", note="按原表顺序列示。")
        self.style = dict(width=85, font=8)

    def test_single_column_keeps_complete_coordinates_and_numeric_precision(self):
        head = ["标签", "元素", *_COORDS, "占位率", "组别"]
        row = ["Si1", "Si", "0.015000", "0.310000", "0.515000", "1.000000", "A"]
        rows = [row.copy() for _ in range(2)]
        before = deepcopy((head, rows))
        layout = paper_tables.page_layout(self.paper, head, rows, self.style)
        self.assertEqual((head, rows), before)
        self.assertEqual(layout["coord"], 2)
        self.assertEqual(len(layout["widths"]), len(head))
        self.assertLessEqual(sum(layout["widths"]), self.style["width"])
        self.assertEqual(len(layout["lines"]), 3)
        self.assertEqual(layout["lines"][0][0][2:5], [["x"], ["y"], ["z"]])
        self.assertEqual(layout["lines"][1][0][2:6], [[s] for s in row[2:6]])

    def test_too_wide_a_coordinate_block_is_never_partially_published(self):
        head = ["标签", *_COORDS, "占位率"]
        rows = [["A"*35, "0.123456789012", "0.232145678912", "0.543219876512", "1.0"]]
        with self.assertRaisesRegex(ValueError, "分数坐标"):
            paper_tables.page_layout(self.paper, head, rows, dict(width=70, font=8))

    def test_continue_in_workbook_and_reject_invisible_table(self):
        head, rows = ["编号", "浓度 (mg/L)"], [["A", "1.234(5)"], ["B", "2.338(7)"]]
        layout = paper_tables.page_layout(self.paper, head, rows, self.style, total_rows=35)
        notice = "".join(layout["footer"])
        self.assertIn("2/35", notice)
        self.assertIn("工作簿", notice)
        self.assertIsNone(layout["coord"])
        with self.assertRaises(ValueError):
            paper_tables.page_layout(self.paper, head, rows, self.style, max_height=8)
        with self.assertRaises(ValueError):
            paper_tables.page_layout(self.paper, head, [], self.style)


class FigureText(TestCase):
    def test_punctuation_stays_on_correct_side_of_a_line_break(self):
        for text in ("合成样品（A）结果如下，使用基线。", "图示“左侧”与【右侧】。", "数据列 ABCDEFGHIJKLMNOP。"):
            for limit in (6, 9):
                with self.subTest(text=text, limit=limit):
                    lines = sc_fonts.wrap_measured(text, len, limit)
                    self.assertEqual("".join(lines).replace(" ", ""), text.replace(" ", ""))
                    for line in lines:
                        self.assertLessEqual(len(line), limit)
                        self.assertNotRegex(line, r"^[，、。；）】”]")
                        self.assertNotRegex(line, r"[（【“]$")

    def test_ranges_units_and_uncertainties_are_not_split_when_they_fit(self):
        for run in ("445–482 cm⁻¹。", "1.234(5) mg/L。", "1.2 ± 0.3 mg/L。", "4.2e-3 Å。", "3.5 μm。"):
            with self.subTest(run=run):
                self.assertIn(run, sc_fonts.wrap_measured("数值 " + run, len, len(run)))
        lines = sc_fonts.wrap_measured("测试 1.2 ± 0.3 mg/L。", len, 14)
        self.assertTrue(any("0.3 mg/L。" in line for line in lines))
        self.assertIn("±", "".join(lines))
        self.assertTrue(all(len(line) <= 14 for line in lines))

    def test_compound_units_stay_with_the_reading_when_the_whole_block_fits(self):
        for run in ("2.0 counts · cm⁻¹。", "1.2 mg L⁻¹。"):
            with self.subTest(run=run):
                lines = sc_fonts.wrap_measured("样品结果 " + run, len, len(run))
                self.assertIn(run, lines)
                self.assertTrue(all(len(line) <= len(run) for line in lines))

    def test_author_line_breaks_and_explicit_truncation(self):
        self.assertEqual(sc_fonts.wrap_measured("先校正\r\n再积分", len, 10), ["先校正", "再积分"])
        result = sc_fonts.wrap_measured("测量条件与方法记录" * 10, len, 5, max_lines=3)
        self.assertEqual(len(result), 3)
        self.assertEqual(result[-1], "…")


def _summary(operation, data):
    return figure_proof._summary(dict(
        id="v1", project="demo", asset="input", operation=operation, engine="demo", created="",
        params={"provenance": {"version": 1}}, data=data))


class FigureMetadata(TestCase):
    def test_concentration_not_wavelength_is_the_calibration_axis(self):
        data = dict(axis="波长 (nm)", quantitation=dict(unit="mg/L", response_unit="counts"))
        before = deepcopy(data)
        summary = _summary("quantitation", data)
        self.assertEqual(summary["axis"], "波长 (nm)")
        self.assertIn("参考浓度", summary["x"])
        self.assertIn("mg/L", summary["x"])
        self.assertIn("残差", summary["y"])
        self.assertIn("counts", summary["y"])
        self.assertEqual(data, before)
        self.assertNotIn("nm", str(figure_proof._figure_axes(dict(axis="波长 (nm)", pls={"unit": "mg/L"}))))

    def test_polar_height_area_and_ratios_use_distinct_units(self):
        for metric, signal, spectral in (("height", True, False), ("area", True, True),
                                         ("height_ratio", False, False), ("area_ratio", False, False)):
            with self.subTest(metric=metric):
                info = dict(mode="polar", metric=metric, unit="counts")
                summary = _summary("spectral_stats", dict(axis="拉曼位移 (cm⁻¹)", spectral_stats=info))
                self.assertTrue(summary["figure"])
                self.assertIn("偏振角", summary["x"])
                self.assertIn("°", summary["x"])
                self.assertEqual("counts" in summary["y"], signal)
                self.assertEqual("cm⁻¹" in summary["y"], spectral)

    def test_spectral_and_diffraction_results_are_visible_without_generic_series(self):
        cases = [
            ("spectral_stats", {"spectral_stats": {"mode": "pca", "explained": [70, 25]},
                                "axis": "拉曼位移 (cm⁻¹)"}, ("PC1", "PC2", "载荷", "cm⁻¹")),
            ("cell_refine", {"cell_refinement": {"n": 4}}, ("2θ", "实测", "计算")),
            ("width_standard", {"line_width": {"mode": "standard"}}, ("2θ", "FWHM", "残差")),
            ("crystallite", {"line_width": {"mode": "sample", "power": 2}}, ("2θ", "²", "nm")),
        ]
        for operation, data, tokens in cases:
            with self.subTest(operation=operation):
                item = _summary(operation, data)
                self.assertTrue(item["figure"])
                for token in tokens:
                    self.assertIn(token, item["x"] + item["y"])

    def test_one_component_and_selected_signal_keep_their_actual_axes(self):
        info = dict(mode="pca", explained=[100])
        x, y = figure_proof._figure_axes(dict(axis="波长 (nm)", spectral_stats=info))
        self.assertIn("PC1", x)
        self.assertIn("波长 (nm)", x)
        self.assertNotIn("PC2", y)
        workspace = dict(source=dict(x_unit="nm", channel=0), output_unit="A",
                         range=[400, 520], points=121)
        summary = _summary("preprocess", dict(axis="波长 (nm)", ylabel="counts", workspace=workspace))
        self.assertEqual((summary["x"], summary["y"]), ("nm", "A"))
        self.assertEqual(summary["range"], [400, 520])
        self.assertEqual(summary["points"], 121)

    def test_historical_results_do_not_invent_missing_units(self):
        source = dict(spectral_stats=dict(mode="polar", metric="area"))
        x, y = figure_proof._figure_axes(source)
        self.assertIn("偏振角", x)
        self.assertIn("面积", y)
        for missing in ("()", "None", "cm⁻¹", "nm"):
            self.assertNotIn(missing, y)

    def test_layout_metadata_reaches_the_proof_without_changing_requested_style(self):
        metadata = dict(font=6.5, columns=7, shown=2, coordinate_group=2)

        def metadata_only(record, name, style, preview, *, table_info, objects):
            self.assertTrue(preview)
            self.assertEqual(objects, {})
            self.assertIsNot(objects, table_info)
            table_info.update(metadata)
            return b""

        proof = figure_proof.Proof(None, "publication", {"name": "合成表"}, [{}], {"font": 8}, [], {})
        # Replace the complete publication boundary, not the layout calculation above.
        with patch.object(figure_proof.publication, "build", side_effect=metadata_only):
            summary = proof.render(preview=True)
        self.assertEqual(summary["table_layout"], metadata)
        self.assertNotIn("objects", summary)
        self.assertEqual(proof.style, {"font": 8})


class SaveSuggestion(TestCase):
    def setUp(self):
        self.enterContext(patch.object(figure_delivery, "_suggestions", OrderedDict()))
        self.clock = self.enterContext(patch.object(figure_delivery, "monotonic", return_value=100))
        self.identity = dict(project="p", revision="a"*64, kind="publication")

    @staticmethod
    def _plan(identity, **kwargs):
        args = dict(identity, action="choose", **kwargs)
        return export_prompt.plan_for("POST", "/api/desktop/figures/proof", args)

    def test_unreviewed_or_expired_names_cannot_claim_preview_metadata(self):
        untrusted = dict(name="请求名称", path="请求来源.csv", expected="请求路径.dat",
                         _source_name="请求别名", result="请求结果")
        self.assertFalse(figure_delivery.suggested_label(self.identity))
        self.assertNotIn("请求", self._plan(self.identity, **untrusted).name)
        proof = dict(self.identity, name="合成表", results=[{"name": "光谱统计", "version": 3}])
        figure_delivery._remember_preview(proof)
        plan = self._plan(self.identity, **untrusted)
        self.assertFalse(plan.folder)
        for text in ("合成表", "光谱统计", "v3", self.identity["revision"][:8]):
            self.assertIn(text, plan.name)
        self.assertNotIn("请求", plan.name)
        self.assertTrue(plan.name.endswith(".zip"))
        for change in ({"project": "q"}, {"revision": "b"*64}, {"kind": "report"}):
            other = dict(self.identity, **change)
            self.assertFalse(figure_delivery.suggested_label(other))
            self.assertNotIn("合成表", self._plan(other).name)
        self.clock.return_value += figure_delivery._LIFETIME + 1
        self.assertFalse(figure_delivery.suggested_label(self.identity))
        self.assertNotIn("合成表", self._plan(self.identity).name)

    def test_reviewed_title_still_produces_a_safe_windows_leaf(self):
        identity = dict(self.identity, kind="report")
        figure_delivery._remember_preview(dict(identity, name='合成:表/甲\\乙?*\u202e', results=[]))
        plan = self._plan(identity)
        self.assertFalse(plan.folder)
        self.assertEqual(PureWindowsPath(plan.name).name, plan.name)
        self.assertNotRegex(plan.name, r'[<>:"/\\|?*\x00-\x1f\u202e]')
        self.assertTrue(plan.name.endswith(".html"))
