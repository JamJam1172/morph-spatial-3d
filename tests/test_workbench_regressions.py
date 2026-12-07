import io
import json
import re
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from backend.engine import MorphUIEngine
from eval.run_skill_eval import _score_any_html_ab
from skill.scripts.blueprint import BlueprintError
from skill.scripts.parse_input import parse_file_bytes
from skill.scripts.render_morph import render_spatial_3d


def embedded_blueprint(html):
    match = re.search(r'<script id="morph-blueprint" type="application/json">(.*?)</script>', html, re.S)
    return json.loads(match.group(1))


class TestWorkbenchRegressions(unittest.TestCase):
    def test_sparse_excel_cells_keep_column_and_sheet_identity(self):
        workbook = io.BytesIO()
        sheet = """<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>
          <row r="1"><c r="A1" t="inlineStr"><is><t>项目</t></is></c>
            <c r="B1" t="inlineStr"><is><t>预算</t></is></c><c r="C1" t="inlineStr"><is><t>实际支出</t></is></c></row>
          <row r="2"><c r="A2" t="inlineStr"><is><t>项目一</t></is></c><c r="C2"><v>100</v></c></row>
          <row r="3"><c r="A3" t="inlineStr"><is><t>项目二</t></is></c><c r="C3"><v>200</v></c></row>
        </sheetData></worksheet>"""
        with zipfile.ZipFile(workbook, "w") as archive:
            archive.writestr(
                "xl/workbook.xml",
                '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                '<sheets><sheet name="支出明细" sheetId="5" r:id="rId5"/></sheets></workbook>',
            )
            archive.writestr(
                "xl/_rels/workbook.xml.rels",
                '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                '<Relationship Id="rId5" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
                'Target="worksheets/sheet5.xml"/></Relationships>',
            )
            archive.writestr("xl/worksheets/sheet5.xml", sheet)
        parsed = parse_file_bytes("report.xlsx", workbook.getvalue())
        self.assertEqual(parsed["status"], "ok")
        self.assertEqual(parsed["sections"][0]["ref"], "Sheet 1 · 支出明细")
        stats = parsed["table"]["numeric_stats"]
        self.assertNotIn("预算", stats)
        self.assertEqual(stats["实际支出"]["sum"], 300)

    def test_long_source_companion_preserves_middle_evidence_and_first_anchor(self):
        document = "\n\n".join(
            f"# 第{i}章 数据\n" + "背景说明" * 180 + f"证据标记X{i:02d}" + "结论说明" * 180
            for i in range(1, 31)
        )
        parsed = parse_file_bytes("long.md", document.encode(), include_chunks=True)
        self.assertTrue(parsed["truncated"])
        self.assertEqual(parsed["chunks"][0]["ref"], "第1章 数据")
        for i in range(1, 31):
            with self.subTest(chapter=i):
                self.assertTrue(any(chunk["ref"] == f"第{i}章 数据" and f"证据标记X{i:02d}" in chunk["text"]
                                    for chunk in parsed["chunks"]))

    def test_empty_and_invalid_inputs_return_failure_status(self):
        self.assertEqual(parse_file_bytes("empty.md", b" \n")["status"], "empty")
        self.assertEqual(parse_file_bytes("bad.xlsx", b"not a workbook")["status"], "error")

    def test_blueprint_errors_are_actionable(self):
        with self.assertRaisesRegex(BlueprintError, "nodes"):
            render_spatial_3d({"layers": ["目标"]})
        with self.assertRaisesRegex(BlueprintError, "nodes\\[1\\].id"):
            render_spatial_3d({"layers": ["目标"], "nodes": [{"id": "same"}, {"id": "same"}]})
        with self.assertRaisesRegex(BlueprintError, "links\\[0\\]"):
            render_spatial_3d({"layers": ["目标"], "nodes": [{"id": "goal"}],
                               "links": [{"from": "goal", "to": "unknown"}]})
        with self.assertRaisesRegex(BlueprintError, "source_quote"):
            render_spatial_3d({"layers": ["目标"], "nodes": [{"id": "goal", "source_kind": "explicit"}]})

    def test_comparison_uses_identical_graph_and_verbatim_support(self):
        directory = Path(__file__).resolve().parents[1] / "eval"
        blueprint = json.loads((directory / "compare_blueprint.json").read_text())
        source = (directory / "compare_source.md").read_text()
        for item in blueprint["nodes"] + blueprint["links"]:
            self.assertIn(item["source_ref"], source)
            self.assertIn(item["source_quote"], source)
        spatial = render_spatial_3d(blueprint)
        self.assertIn('data-start-view="3d"', spatial)
        self.assertNotIn('id="btn-flat"', spatial)
        self.assertNotIn('id="btn-clue-mode"', spatial)
        self.assertIn('<input class="brand-title-input" id="doc-title"', spatial)
        self.assertIn('depthSorted.sort', spatial)
        self.assertIn('if (isPinned || dFlag)', spatial)
        self.assertEqual(embedded_blueprint(spatial)["title"], blueprint["title"])

    def test_generated_quotes_are_checked_against_input(self):
        blueprint = {"layers": ["目标"], "nodes": [
            {"id": "verified", "source_ref": "第 1 页", "source_quote": "真实证据", "source_kind": "explicit"},
            {"id": "unsupported", "source_ref": "第 2 页", "source_quote": "缺少依据", "source_kind": "explicit"},
        ]}
        engine = MorphUIEngine()
        with patch.object(engine, "_chat", return_value=(
            json.dumps(blueprint), {"prompt_tokens": 0, "completion_tokens": 0},
        )):
            result = engine.generate_app("[第 1 页]\n真实证据")
        approved, downgraded = embedded_blueprint(result["html"])["nodes"]
        self.assertEqual(approved["source_kind"], "explicit")
        self.assertEqual(downgraded["source_kind"], "unverified")
        self.assertEqual(downgraded["source_quote"], "")

    def test_empty_or_truncated_html_has_no_static_ab_credit(self):
        for html in ("", "<html><body>出错</body></html>", "<html><body><script>console.log(1)"):
            with self.subTest(html=html):
                self.assertEqual(_score_any_html_ab(html)["score"], 0)


if __name__ == "__main__":
    unittest.main()
