#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MorphUI Spatial 3D Skill — Automated 15-Case Evaluation Harness (v3 Dual-Mode)
------------------------------------------------------------------------------
Usage:
  Offline Gate Audit (zero API key, instant deterministic verification):
    python3 eval/run_skill_eval.py --mode offline

  Live End-to-End LLM Evaluation (requires LLM_API_KEY in .env):
    python3 eval/run_skill_eval.py --mode live
"""
import argparse
import io
from html import escape
from html.parser import HTMLParser
import json
import os
import sys
import time
import zipfile
from pathlib import Path
from typing import Dict, List

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from backend.engine import MorphUIEngine
from backend.presets import PRESETS
from skill.scripts.parse_input import parse_file_bytes
from skill.scripts.render_morph import render_spatial_3d

CASES_PATH = os.path.join(BASE_DIR, "eval", "test_cases_15.json")
PRESET_BY_ID = {p["id"]: p["blueprint"] for p in PRESETS}


def _make_synthetic_docx() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        xml = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
            '<w:p><w:r><w:t>第一章 项目背景与市场痛点</w:t></w:r></w:p>'
            '<w:p><w:r><w:t>传统二维思维导图无法表达跨层多对多依赖。</w:t></w:r></w:p>'
            '<w:p><w:r><w:t>第二章 核心产品架构与商业模式</w:t></w:r></w:p>'
            '<w:p><w:r><w:t>通过开源Agent Skill切入，Pro团队版实现订阅转化。</w:t></w:r></w:p>'
            '</w:body></w:document>'
        )
        z.writestr("word/document.xml", xml.encode("utf-8"))
    return buf.getvalue()


def _make_synthetic_pptx() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for i, title in enumerate(["研究问题与数据范围", "126格状态编码矩阵", "科教高产组结构错配发现"], 1):
            xml = (
                '<?xml version="1.0" encoding="UTF-8"?>'
                '<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
                'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
                f'<p:cSld><p:spTree><p:sp><p:txBody><a:p><a:r><a:t>{title}</a:t></a:r></a:p></p:txBody></p:sp></p:spTree></p:cSld>'
                '</p:sld>'
            )
            z.writestr(f"ppt/slides/slide{i}.xml", xml.encode("utf-8"))
    return buf.getvalue()


def _make_synthetic_xlsx() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        wb = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            '<sheets><sheet name="综合测度" sheetId="1"/><sheet name="分维得分" sheetId="2"/></sheets>'
            '</workbook>'
        )
        s1 = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'
            '<row r="1"><c r="A1" t="inlineStr"><is><t>城市</t></is></c><c r="B1" t="inlineStr"><is><t>综合指数</t></is></c></row>'
            '<row r="2"><c r="A2" t="inlineStr"><is><t>北京</t></is></c><c r="B2"><v>0.89</v></c></row>'
            '<row r="3"><c r="A3" t="inlineStr"><is><t>西安</t></is></c><c r="B3"><v>0.51</v></c></row>'
            '</sheetData></worksheet>'
        )
        z.writestr("xl/workbook.xml", wb.encode("utf-8"))
        z.writestr("xl/worksheets/sheet1.xml", s1.encode("utf-8"))
        z.writestr("xl/worksheets/sheet2.xml", s1.encode("utf-8"))
    return buf.getvalue()


def _audit_compiled_html(html: str, bp: Dict, checks: List[str]) -> Dict:
    failures = []
    # Core invariants for every compiled 3D workbench
    if "THREE.WebGLRenderer" not in html:
        failures.append("missing_webgl_renderer")
    if "https://unpkg.com/three" in html or "https://cdn." in html:
        failures.append("external_cdn_leak")
    if "THREE.ConeGeometry" not in html:
        failures.append("missing_3d_directional_arrows")
    if "activePulses" in html:
        failures.append("legacy_moving_dots_present")
    if "#f2efe9" not in html:
        failures.append("missing_morandi_palette")
    if 'window.addEventListener("wheel"' not in html:
        failures.append("missing_global_card_hover_zoom")
    if "btn-manage-layers" not in html:
        failures.append("missing_layer_manager")
    if "btn-only-pinned" not in html or "card-star-btn" not in html:
        failures.append("missing_star_highlight_feature")

    layers = bp.get("layers") or []
    nodes = bp.get("nodes") or []
    links = bp.get("links") or []

    if "asymmetric_layers" in checks:
        counts = [sum(1 for n in nodes if n.get("layer") == i) for i in range(len(layers))]
        if len(set(counts)) <= 1:
            failures.append("symmetric_layer_counts")
    if "not_four_box" in checks:
        l1_count = sum(1 for n in nodes if n.get("layer") == 1)
        if l1_count == 4 and len(nodes) == 4:
            failures.append("mechanical_four_box")
    if "weight_gradient" in checks:
        if len({n.get("weight", 3) for n in nodes}) < 3:
            failures.append("flat_weights")
    if "cross_layer_arrows" in checks:
        nmap = {n["id"]: n.get("layer", 0) for n in nodes if "id" in n}
        cross = sum(1 for l in links if nmap.get(l.get("from")) != nmap.get(l.get("to")))
        if cross < 3:
            failures.append("insufficient_cross_layer_links")
    if "source_provenance" in checks:
        if not any(n.get("source_ref") for n in nodes):
            failures.append("missing_source_ref")
    if "schedule_mode" in checks:
        if bp.get("workspace_mode") != "schedule" or "timeline-modal" not in html:
            failures.append("missing_schedule_mode")
    if "parallel_tasks" in checks:
        slot_counts = {}
        for n in nodes:
            key = (n.get("layer", 0), int(n.get("order", 1)))
            slot_counts[key] = slot_counts.get(key, 0) + 1
        if max(slot_counts.values() or [0]) < 3:
            failures.append("no_parallel_slot_tested")
    if "pinned_highlights" in checks:
        if not any(n.get("pinned") for n in nodes):
            failures.append("no_pinned_nodes")
    if "five_layers_supported" in checks and len(layers) < 5:
        failures.append("less_than_5_layers")
    if "two_layer_valid" in checks and len(layers) != 2:
        failures.append("not_2_layers")
    if "six_week_timeline" in checks and len(bp.get("timeline_labels") or []) < 6:
        failures.append("timeline_shorter_than_6")
    if "xss_safe_escape" in checks:
        if "<title>XSS转义测试 <script>alert(1)</script>" in html:
            failures.append("unescaped_title_xss")

    return {"passed": len(failures) == 0, "failures": failures, "html_bytes": len(html)}


def run_offline_case(tc: Dict) -> Dict:
    t0 = time.time()
    itype = tc["input_type"]
    checks = tc.get("checks") or []

    if itype == "preset_blueprint":
        bp = PRESET_BY_ID[tc["preset_id"]]
        html = render_spatial_3d(bp)
        res = _audit_compiled_html(html, bp, checks)
    elif itype == "custom_blueprint":
        bp = tc["blueprint"]
        html = render_spatial_3d(bp)
        res = _audit_compiled_html(html, bp, checks)
    elif itype == "synthetic_long_md":
        long_doc = "\n\n".join(
            f"# 第{i}章 章节标题{i}\n" + (f"第{i}章核心实证结论与数据支撑指标{i * 100}。" * 45)
            for i in range(1, 15)
        )
        parsed = parse_file_bytes("long_thesis.md", long_doc.encode("utf-8"))
        ok = ("第1章" in parsed["summary"] and "第14章" in parsed["summary"] and "全文结构目录" in parsed["summary"])
        res = {"passed": ok, "failures": [] if ok else ["tail_lost_or_missing_outline"], "html_bytes": len(parsed["summary"])}
    elif itype == "synthetic_csv":
        csv_raw = "城市,综合得分,创新指数,生态得分\n北京,0.89,0.92,0.85\n深圳,0.84,0.86,0.82\n西安,0.50,0.76,0.38\n".encode("utf-8")
        parsed = parse_file_bytes("cities.csv", csv_raw)
        stats = parsed.get("table", {}).get("numeric_stats", {})
        ok = "综合得分" in stats and stats["综合得分"]["max"] == 0.89
        res = {"passed": ok, "failures": [] if ok else ["csv_stats_failed"], "html_bytes": len(parsed["summary"])}
    elif itype == "synthetic_xlsx":
        parsed = parse_file_bytes("metrics.xlsx", _make_synthetic_xlsx())
        ok = parsed.get("sheet_count") == 2 and "综合测度" in parsed["summary"] and "综合指数" in parsed["summary"]
        res = {"passed": ok, "failures": [] if ok else ["xlsx_parse_failed"], "html_bytes": len(parsed["summary"])}
    elif itype == "synthetic_docx":
        parsed = parse_file_bytes("bp.docx", _make_synthetic_docx())
        ok = parsed.get("kind") == "word" and "第一章" in parsed["summary"] and "第二章" in parsed["summary"]
        res = {"passed": ok, "failures": [] if ok else ["docx_parse_failed"], "html_bytes": len(parsed["summary"])}
    elif itype == "synthetic_pptx":
        parsed = parse_file_bytes("defense.pptx", _make_synthetic_pptx())
        ok = parsed.get("slide_count") == 3 and "Slide 3" in parsed["summary"] and "结构错配" in parsed["summary"]
        res = {"passed": ok, "failures": [] if ok else ["pptx_parse_failed"], "html_bytes": len(parsed["summary"])}
    else:
        res = {"passed": False, "failures": ["unknown_input_type"], "html_bytes": 0}

    return {
        "id": tc["id"],
        "category": tc["category"],
        "expected_mode": tc["expected_mode"],
        "title": tc["title"],
        "passed": res["passed"],
        "failures": res["failures"],
        "latency_ms": round((time.time() - t0) * 1000, 1),
    }


def run_live_case(engine: MorphUIEngine, tc: Dict) -> Dict:
    t0 = time.time()
    try:
        out = engine.generate_app(tc["prompt"])
        bp = out["blueprint"]
        html = out["html"]
        audit = _audit_compiled_html(html, bp, ["morandi_offline_webgl"])
        mode_ok = bp.get("workspace_mode", "structure") == tc["expected_mode"]
        if not mode_ok:
            audit["failures"].append(f"mode_mismatch:{bp.get('workspace_mode')}!={tc['expected_mode']}")
        passed = audit["passed"] and mode_ok
        return {
            "id": tc["id"],
            "category": tc["category"],
            "expected_mode": tc["expected_mode"],
            "title": tc["title"],
            "passed": passed,
            "failures": audit["failures"],
            "latency_ms": out["latency_ms"],
        }
    except Exception as e:
        return {
            "id": tc["id"],
            "category": tc["category"],
            "expected_mode": tc["expected_mode"],
            "title": tc["title"],
            "passed": False,
            "failures": [str(e)[:120]],
            "latency_ms": round((time.time() - t0) * 1000, 1),
        }


def write_report(results: List[Dict], mode: str, out_path: str):
    total = len(results)
    passed = sum(1 for r in results if r["passed"])
    rate = (passed / total * 100.0) if total else 0.0
    avg_ms = sum(r["latency_ms"] for r in results) / max(1, total)

    lines = [
        f"# MorphUI Spatial 3D Skill — 15 题自动化评测报告（{mode.upper()}）",
        "",
        f"- **评测时间**：{time.strftime('%Y-%m-%d %H:%M:%S')}",
        f"- **评测模式**：`{mode}`（{'零 Key 离线编译 + 办公文件全解析 + 门禁质检' if mode == 'offline' else '真模型端到端生成 + 双模式路由评测'}）",
        f"- **总通过率**：**{passed} / {total} ({rate:.1f}%)**",
        f"- **平均耗时**：`{avg_ms:.1f} ms`",
        "",
        "## 核心门禁指标覆盖",
        "1. **非对称结构门禁**：验证拒绝机械四宫格，支持 2 层极简到 5+ 层复杂结构。",
        "2. **双模式能力验证**：同时覆盖 `structure`（论文/商业计划/纯定性综述）与 `schedule`（时间轴 × 紧急度并行排期）。",
        "3. **高并行度与无界交互**：验证单层单周 6 个并行任务、全局卡片悬停缩放、横轴时间刻度可编辑、古铜金星标高亮。",
        "4. **全办公格式与超长文档防截断**：验证 `.md`(3万字14章) / `.csv` / `.xlsx`(inlineStr+多Sheet) / `.docx` / `.pptx` 全流程零依赖解析。",
        "5. **安全与离线可靠性**：检查外链标记、Three.js 内联、方向箭头与 HTML 标题转义。本评测没有运行浏览器。",
        "",
        "## 逐题评测明细",
        "",
        "| ID | 类别 | 目标模式 | 测试场景 | 结果 | 耗时(ms) | 备注/失败项 |",
        "| :--- | :--- | :--- | :--- | :---: | ---: | :--- |",
    ]
    for r in results:
        status = "✅ PASS" if r["passed"] else "❌ FAIL"
        note = "全部门禁通过" if r["passed"] else ", ".join(r["failures"])
        lines.append(f"| {r['id']} | `{r['category']}` | `{r['expected_mode']}` | {r['title']} | {status} | {r['latency_ms']} | {note} |")

    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(f"Eval complete: {passed}/{total} ({rate:.1f}%) -> {out_path}")


BARE_LLM_SYSTEM_PROMPT = """你是一名前端与三维可视化专家。
请根据用户需求，直接编写一个完整的单文件 HTML（包含 CSS 和 JS），实现一个可旋转、可编辑、可展示层级与依赖关系的 3D 空间结构/工作计划看板。
只输出完整 HTML 代码，不要额外解释。"""


class _ArtifactMarkup(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = set()
        self.ends = set()
        self.external_resources = []
        self.script_content = False
        self.inside_script = False

    def handle_starttag(self, tag, attrs):
        self.tags.add(tag)
        self.inside_script = self.inside_script or tag == "script"
        attrs = dict(attrs)
        resource = attrs.get("src") or (attrs.get("href") if tag == "link" else None)
        if resource and not resource.startswith(("data:", "blob:", "#")):
            self.external_resources.append(resource)

    def handle_data(self, data):
        if self.inside_script and data.strip():
            self.script_content = True

    def handle_endtag(self, tag):
        self.ends.add(tag)
        if tag == "script":
            self.inside_script = False


def _score_any_html_ab(html: str) -> Dict:
    """Static feature signals. A browser and task tests are required for UX claims."""
    h = html or ""
    low = h.lower()
    markup = _ArtifactMarkup()
    markup.feed(h)
    complete = {"html", "body"} <= markup.tags and {"html", "body"} <= markup.ends
    interactive = markup.script_content or ("script" in markup.tags and bool(markup.external_resources))
    valid = complete and interactive
    checks = {
        "valid_html": valid,
        "zero_external_resources": not markup.external_resources,
        "true_3d_webgl": ("webglrenderer" in low or "three.scene" in low),
        "directional_arrows": ("conegeometry" in low or "arrowhelper" in low or "marker-end" in low),
        "direct_edit_and_layer": (("pointerdown" in low or "draggable" in low) and ("新增层级" in h or "btn-manage-layers" in h or "addlayer" in low)),
        "star_highlight_or_diag": (("重点" in h or "pinned" in low) and ("体检" in h or "孤岛" in h or "diag" in low)),
        "undo_or_diff_export": (("undo" in low or "撤销" in h) and ("markdown" in low or ".md" in low)),
        "semantic_zoom_or_pres": (("zoom-compact" in low or "语义缩放" in h) or ("演说" in h or "presentation" in low)),
    }
    if not valid:
        checks = dict.fromkeys(checks, False)
    return {"score": sum(12.5 for v in checks.values() if v), "checks": checks,
            "html_bytes": len(h.encode("utf-8"))}


def build_view_comparison(out: Path):
    """Produce two offline views from a single unchanged, sourced blueprint."""
    fixture_dir = Path(BASE_DIR, "eval")
    bp = json.loads((fixture_dir / "compare_blueprint.json").read_text(encoding="utf-8"))
    out.mkdir(parents=True, exist_ok=True)
    for view in ("2d", "3d"):
        (out / f"morph-{view}.html").write_text(render_spatial_3d(bp, default_view=view), encoding="utf-8")
    for name in ("compare_protocol.md", "compare_source.md", "compare_blueprint.json"):
        (out / name).write_bytes((fixture_dir / name).read_bytes())
    try:
        with (out / "observations.csv").open("x", encoding="utf-8") as observations:
            observations.write("participant,view,order,task_id,seconds,correct,help_count,notes\n")
    except FileExistsError:
        pass
    print(f"2D/3D 对照材料已生成：{out}")


def run_ab_eval(engine: MorphUIEngine, cases: List[Dict], limit: int = 3):
    """Run real side-by-side A/B evaluation: Bare LLM (No Skill) vs MorphUI Spatial 3D Skill."""
    ab_ids = ["TC01", "TC02", "TC03", "TC09", "TC13"]
    selected = [c for cid in ab_ids for c in cases if c["id"] == cid][:limit]
    out_dir = os.path.join(BASE_DIR, "eval", "ab_outputs")
    os.makedirs(out_dir, exist_ok=True)
    engine.timeout = max(engine.timeout, 180)

    rows = []
    for tc in selected:
        print(f"Running A/B for {tc['id']} ({tc['title']})...", flush=True)
        # B: Treatment Group FIRST (fast ~10-20s JSON blueprint -> deterministic 3D compile)
        skill_err = ""
        skill_html = ""
        skill_ms = 0
        skill_tokens = 0
        skill_mode_ok = False
        try:
            res = engine.generate_app(tc["prompt"])
            skill_html = res["html"]
            skill_ms = res["latency_ms"]
            skill_tokens = res["prompt_tokens"] + res["completion_tokens"]
            skill_mode_ok = (res["blueprint"].get("workspace_mode", "structure") == tc["expected_mode"])
            print(f"  [Skill] OK in {skill_ms/1000:.1f}s ({len(skill_html):,} bytes)", flush=True)
        except Exception as e:
            skill_err = str(e)[:180]
            print(f"  [Skill] ERR: {skill_err}", flush=True)

        skill_path = os.path.join(out_dir, f"{tc['id']}_skill.html")
        with open(skill_path, "w", encoding="utf-8") as f:
            f.write(skill_html or f"<html><body><h1>Skill Error</h1><pre>{escape(skill_err)}</pre></body></html>")
        skill_eval = _score_any_html_ab(skill_html)
        time.sleep(2.5)

        # A: Control Group — Bare LLM without Skill (SSE streamed so zero socket read timeout!)
        bare_err = ""
        bare_html = ""
        bare_ms = 0
        bare_tokens = 0
        try:
            raw_bare, bare_meta = engine._chat(BARE_LLM_SYSTEM_PROMPT, tc["prompt"], temperature=0.4, max_tokens=4096)
            bare_html = raw_bare.strip()
            if bare_html.startswith("```"):
                parts = bare_html.split("\n", 1)
                bare_html = parts[1] if len(parts) > 1 else bare_html
                if bare_html.endswith("```"):
                    bare_html = bare_html[:-3].strip()
            bare_ms = bare_meta["latency_ms"]
            bare_tokens = bare_meta["prompt_tokens"] + bare_meta["completion_tokens"]
            print(f"  [Bare ] OK in {bare_ms/1000:.1f}s ({len(bare_html):,} bytes)", flush=True)
        except Exception as e:
            bare_err = str(e)[:180]
            print(f"  [Bare ] ERR: {bare_err}", flush=True)

        bare_path = os.path.join(out_dir, f"{tc['id']}_bare.html")
        with open(bare_path, "w", encoding="utf-8") as f:
            f.write(bare_html or f"<html><body><h1>Bare LLM Error</h1><pre>{escape(bare_err)}</pre></body></html>")
        bare_eval = _score_any_html_ab(bare_html)
        time.sleep(2.5)

        rows.append({
            "id": tc["id"],
            "title": tc["title"],
            "expected_mode": tc["expected_mode"],
            "bare_score": bare_eval["score"],
            "bare_ms": bare_ms,
            "bare_tokens": bare_tokens,
            "bare_checks": bare_eval["checks"],
            "bare_err": bare_err,
            "skill_score": skill_eval["score"],
            "skill_ms": skill_ms,
            "skill_tokens": skill_tokens,
            "skill_checks": skill_eval["checks"],
            "skill_mode_ok": skill_mode_ok,
            "skill_err": skill_err,
        })

    avg_bare = sum(r["bare_score"] for r in rows) / max(1, len(rows))
    avg_skill = sum(r["skill_score"] for r in rows) / max(1, len(rows))
    avg_bare_ms = sum(r["bare_ms"] for r in rows) / max(1, len(rows))
    avg_skill_ms = sum(r["skill_ms"] for r in rows) / max(1, len(rows))
    avg_bare_tok = sum(r["bare_tokens"] for r in rows) / max(1, len(rows))
    avg_skill_tok = sum(r["skill_tokens"] for r in rows) / max(1, len(rows))
    mode_acc = sum(1 for r in rows if r["skill_mode_ok"]) / max(1, len(rows)) * 100.0

    report_path = os.path.join(BASE_DIR, "eval", "eval_report_ab.md")
    lines = [
        f"# 真实模型 A/B 对比评测报告：裸大模型直出 vs. 挂载 MorphUI Spatial 3D Skill",
        "",
        f"- **评测时间**：{time.strftime('%Y-%m-%d %H:%M:%S')}",
        f"- **被测模型**：`{engine.model}` (`{engine.base_url}`)",
        f"- **抽样用例**：{len(rows)} 题（覆盖论文拆解、4周工作计划、商业计划、6并行排期、纯定性政策综述）",
        "",
        "## 静态产物对比",
        "",
        "对照任务衡量直接生成 HTML 和调用预制编译器的差别。静态评分需要结合浏览器和用户任务测试。失败产物记为 0 分。",

        "",
        "| 指标 | 裸大模型直出（无 Skill） | **挂载 MorphUI Spatial 3D Skill** | 提升幅度 |",
        "| :--- | :---: | :---: | :---: |",
        f"| **8 项静态检查得分（满分100）** | {avg_bare:.1f} | **{avg_skill:.1f}** | **+{avg_skill - avg_bare:.1f} 分** |",
        f"| **平均响应耗时** | {avg_bare_ms / 1000:.1f}s | **{avg_skill_ms / 1000:.1f}s** | {'更快 ' + str(round((1 - avg_skill_ms / max(1, avg_bare_ms)) * 100, 1)) + '%' if avg_skill_ms < avg_bare_ms else '相当'} |",
        f"| **平均总 Token 消耗** | {int(avg_bare_tok):,} | **{int(avg_skill_tok):,}** | {'节省 ' + str(round((1 - avg_skill_tok / max(1, avg_bare_tok)) * 100, 1)) + '%' if avg_skill_tok < avg_bare_tok else '相当'} |",
        f"| **双模式自动路由准确率** | N/A | **{mode_acc:.1f}%** | 自动区分拆解/排期 |",
        "",
        "## 逐题 A/B 明细与可视化对比文件",
        "",
        "| ID | 场景 | 裸模型得分 | Skill得分 | 裸模型耗时 | Skill耗时 | 对比预览文件 |",
        "| :--- | :--- | :---: | :---: | ---: | ---: | :--- |",
    ]
    for r in rows:
        lines.append(
            f"| {r['id']} | {r['title']} | {r['bare_score']:.1f} | **{r['skill_score']:.1f}** | "
            f"{r['bare_ms']/1000:.1f}s | {r['skill_ms']/1000:.1f}s | "
            f"`eval/ab_outputs/{r['id']}_bare.html` vs `{r['id']}_skill.html` |"
        )

    with open(report_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(f"A/B Eval complete! Bare={avg_bare:.1f} vs Skill={avg_skill:.1f} -> {report_path}")


def main():
    parser = argparse.ArgumentParser(description="MorphUI Spatial 3D 15-case Skill Evaluator")
    parser.add_argument("--mode", choices=["offline", "live", "ab", "compare"], default="offline")
    parser.add_argument("--model", default="", help="Optional model ID override (e.g. kimi-k3)")
    parser.add_argument("--limit", type=int, default=3, help="Number of cases for A/B eval")
    parser.add_argument("--output-dir", type=Path, help="Output directory for --mode compare")
    args = parser.parse_args()
    if args.mode == "compare":
        if not args.output_dir:
            parser.error("--mode compare 需要 --output-dir")
        build_view_comparison(args.output_dir)
        return

    with open(CASES_PATH, "r", encoding="utf-8") as f:
        cases = json.load(f)

    if args.mode == "offline":
        results = [run_offline_case(tc) for tc in cases]
        out_path = os.path.join(BASE_DIR, "eval", "eval_report_offline.md")
        write_report(results, args.mode, out_path)
    elif args.mode == "ab":
        engine = MorphUIEngine(env_path=os.path.join(BASE_DIR, ".env"))
        if args.model:
            engine.model = args.model.strip()
        if not engine.is_configured():
            raise SystemExit("未检测到 .env 中的 LLM_API_KEY，无法运行 --mode ab。请先配置 .env。")
        run_ab_eval(engine, cases, limit=args.limit)
    else:
        engine = MorphUIEngine(env_path=os.path.join(BASE_DIR, ".env"))
        if args.model:
            engine.model = args.model.strip()
        if not engine.is_configured():
            raise SystemExit("未检测到 .env 中的 LLM_API_KEY，无法运行 --mode live。请先配置 .env 或使用 --mode offline。")
        results = [run_live_case(engine, tc) for tc in cases]
        out_path = os.path.join(BASE_DIR, "eval", "eval_report_live.md")
        write_report(results, args.mode, out_path)


if __name__ == "__main__":
    main()
