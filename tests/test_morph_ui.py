#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import os
import tempfile
import unittest

from backend.presets import PRESETS, PRODUCT_BP_BLUEPRINT, THESIS_SPATIAL_BLUEPRINT
from backend.sandbox_injector import inject_sandbox_bridge, strip_markdown_fences
from backend.telemetry import TelemetryStore
from skill.scripts.render_morph import render_spatial_3d


class TestMorphSpatial3D(unittest.TestCase):
    def test_strip_markdown_fences(self):
        raw = "```json\n{\"title\": \"Test\"}\n```"
        self.assertEqual(strip_markdown_fences(raw), '{"title": "Test"}')

    def test_block_external_cdn_and_inject_bridge(self):
        raw = """<!DOCTYPE html><html><head>
        <script src="https://cdn.example.com/chart.js"></script>
        <link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter">
        </head><body><div id="app"></div><script>console.log(1)</script></body></html>"""
        res = inject_sandbox_bridge(raw)
        self.assertTrue(res["valid_structure"])
        self.assertEqual(len(res["blocked_cdns"]), 2)
        self.assertNotIn("cdn.example.com", res["html"])
        self.assertIn("MORPH_ERROR", res["html"])
        self.assertIn("MORPH_INTERACTION", res["html"])

    def test_asymmetric_spatial_presets_and_offline_webgl(self):
        self.assertEqual(len(PRESETS), 4)
        modes = {p["blueprint"].get("workspace_mode") for p in PRESETS}
        self.assertEqual(modes, {"structure", "schedule"})
        for p in PRESETS:
            bp = p["blueprint"]
            html = p["html"]
            self.assertGreaterEqual(len(bp["layers"]), 3)
            weights = {n["weight"] for n in bp["nodes"]}
            self.assertGreaterEqual(len(weights), 3)
            self.assertGreaterEqual(len(bp["links"]), 8)
            self.assertIn("THREE.WebGLRenderer", html)
            self.assertNotIn("https://unpkg.com/three", html)
            self.assertIn("THREE.ConeGeometry", html)
            self.assertNotIn("activePulses", html)
            self.assertIn("btn-manage-models", html)
            self.assertNotIn("btn-clue-mode", html)
            self.assertNotIn("btn-flat", html)
            self.assertIn("brand-title-input", html)
            self.assertIn("localStorage.setItem", html)
            self.assertIn("btn-manage-layers", html)
            self.assertIn("#f2efe9", html)
            self.assertIn("btn-only-pinned", html)
            self.assertIn("card-star-btn", html)
            self.assertIn("timeline-modal", html)
            self.assertIn('window.addEventListener("wheel"', html)
            self.assertIn("btn-diag", html)
            self.assertIn("btn-pres", html)
            self.assertIn("zoom-compact", html)
            self.assertIn("btn-undo", html)
            self.assertIn("computeDiffLines", html)
            self.assertIn("ed-source", html)

    def test_compiler_handles_custom_blueprint(self):
        custom = {
            "title": "测试项目结构",
            "subtitle": "验证自定义2层蓝图",
            "layers": [{"id": "L0", "name": "目标"}, {"id": "L1", "name": "任务"}],
            "nodes": [
                {"id": "g1", "title": "总目标", "layer": 0, "order": 1, "weight": 5},
                {"id": "t1", "title": "任务一", "layer": 1, "order": 1, "weight": 3},
            ],
            "links": [{"from": "t1", "to": "g1", "label": "支撑"}],
        }
        out = render_spatial_3d(custom)
        self.assertIn("测试项目结构", out)
        self.assertIn("THREE.CatmullRomCurve3", out)

    def test_long_document_section_chunking_no_blind_tail_loss(self):
        from skill.scripts.parse_input import parse_file_bytes
        long_doc = "\n\n".join(
            f"# 第{i}章 章节标题{i}\n" + (f"这是第{i}章的实证分析正文内容，包含核心数据指标{i * 100}。" * 40)
            for i in range(1, 15)
        )
        res = parse_file_bytes("long_thesis.md", long_doc.encode("utf-8"))
        self.assertEqual(res["kind"], "text")
        self.assertGreaterEqual(res["chunk_count"], 8)
        # Must preserve BOTH Chapter 1 AND final Chapter 14 (no naive front-truncation!)
        self.assertIn("第1章", res["summary"])
        self.assertIn("第14章", res["summary"])
        self.assertIn("全文结构目录", res["summary"])

    def test_telemetry_funnel_and_voc(self):
        with tempfile.TemporaryDirectory() as td:
            db = os.path.join(td, "test.db")
            store = TelemetryStore(db)
            store.log_event("u1", "page_view")
            store.log_event("u1", "preset_click", preset_id="thesis_spatial_3d")
            store.log_event("u1", "sandbox_interact")
            store.log_event("u1", "generate", latency_ms=2100, success=True, repair_count=0)
            store.log_event("u1", "voc_feedback", feedback_score=5, feedback_text="清晰可操纵")
            store.log_event("u2", "page_view")

            summary = store.get_summary()
            self.assertEqual(summary["funnel"]["uv_total"], 2)
            self.assertEqual(summary["funnel"]["uv_activated"], 1)
            self.assertEqual(summary["funnel"]["activation_rate_pct"], 50.0)
            self.assertEqual(summary["voc"]["positive_rate_pct"], 100.0)


if __name__ == "__main__":
    unittest.main()
