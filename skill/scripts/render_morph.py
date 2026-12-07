#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MorphUI Spatial 3D Workbench Compiler (v4 · Multi-Model Parallel Space + FBI Clue Board)
----------------------------------------------------------------------------------------
Supports:
  - Multiple Parallel 3D Models / Towers side-by-side in one unified 3D space
    (1 mission = 1 tower, 2 parallel missions = 2 towers, 3+ = 3+ independent towers)
  - Cross-Model FBI Clue Board: 3D Pushpins, 4 semantic thread types
    (Red Risk/Critical, Blue Support, Green Verified, Yellow Dashed Hypothesis),
    live Reasoning Chain Breadcrumb, and toggleable Cork/Linen Clue Board mode
  - Dual Mode: Structure Decomposition ("structure") & Work Plan Schedule ("schedule")
  - Auto-Save via localStorage + One-Click Reset + Undo/Redo (Cmd/Ctrl+Z) + Diff/MD Export
  - GPU-Light Performance: On-demand idle-sleep rendering (0% GPU at rest),
    capped pixelRatio (<=1.5), and zero heavy backdrop-filter on 3D cards

CLI Usage:
    python3 skill/scripts/render_morph.py --blueprint bp.json --output out.html
"""
import argparse
import hashlib
import html as html_lib
import json
import os
from typing import Dict

if __package__:
    from .blueprint import validate_blueprint
else:
    from blueprint import validate_blueprint

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
THREE_ASSET_PATH = os.path.normpath(os.path.join(BASE_DIR, "..", "assets", "three.min.js"))
FALLBACK_THREE_PATH = os.path.normpath(os.path.join(BASE_DIR, "..", "..", "frontend", "three.min.js"))

MORANDI_PALETTE = [
    "#6B8199",  # 雾霾蓝灰（一般/主干）
    "#6F8F83",  # 鼠尾草绿（已验证/达成）
    "#B68B6B",  # 焦糖陶土（执行落地）
    "#8E7D95",  # 烟熏藕紫（核心枢纽）
    "#B8534B",  # 莫兰迪砖红（重点/警示）
    "#C49A45",  # 暖麦金（高亮/待确认）
    "#B07D7E",  # 干枯玫瑰
    "#6B8C91",  # 青灰海盐
    "#9A9379",  # 暖卡其苔
    "#A6907C",  # 燕麦驼灰
    "#788096",  # 暮蓝石灰
    "#847E76",  # 暖石炭灰
]


def _load_three_js() -> str:
    for p in (THREE_ASSET_PATH, FALLBACK_THREE_PATH):
        if os.path.exists(p):
            with open(p, "r", encoding="utf-8") as f:
                return f.read()
    return ""


def _esc(text) -> str:
    return html_lib.escape(str(text if text is not None else ""))


def _normalize_blueprint(bp: Dict) -> Dict:
    """Normalize single-model or multi-model blueprint JSON into canonical v4 schema."""
    validate_blueprint(bp)
    title = bp.get("title") or bp.get("board_title") or bp.get("app_title") or "3D 空间结构工作台"
    subtitle = bp.get("subtitle") or bp.get("summary") or ""
    doc_type = bp.get("doc_type") or "结构化文档"
    workspace_mode = bp.get("workspace_mode") if bp.get("workspace_mode") in ("structure", "schedule") else "structure"
    theme = bp.get("theme") if bp.get("theme") in ("light", "dark", "clueboard") else "light"
    timeline_labels = bp.get("timeline_labels") if isinstance(bp.get("timeline_labels"), list) else []

    raw_models = bp.get("models")
    if isinstance(raw_models, list) and len(raw_models) >= 1:
        models = []
        for mi, m in enumerate(raw_models[:8]):
            m_col = MORANDI_PALETTE[mi % len(MORANDI_PALETTE)]
            if isinstance(m, str):
                models.append({"id": f"M{mi+1}", "name": m, "desc": "", "color": m_col})
            else:
                raw_col = str(m.get("color") or "")
                models.append({
                    "id": str(m.get("id") or f"M{mi+1}"),
                    "name": str(m.get("name") or f"并行模型 {mi+1}"),
                    "desc": str(m.get("desc") or ""),
                    "color": raw_col if raw_col in MORANDI_PALETTE else m_col,
                    "timeline_labels": [str(t) for t in m.get("timeline_labels", timeline_labels)],
                    "show_axis": bool(m.get("show_axis", workspace_mode == "schedule")),
                    "yaw": float(m.get("yaw") or 0.0),
                    "posX": m.get("posX"),
                    "posZ": m.get("posZ"),
                })
    else:
        models = [{
            "id": "M1",
            "name": title[:16],
            "desc": "",
            "color": MORANDI_PALETTE[0],
            "timeline_labels": [str(t) for t in timeline_labels],
            "show_axis": workspace_mode == "schedule",
            "yaw": 0.0,
            "posX": None,
            "posZ": None,
        }]

    raw_layers = bp.get("layers")
    raw_nodes = bp.get("nodes")
    raw_links = bp.get("links")

    if raw_layers is not None and raw_nodes is not None:
        layers = []
        prefix = "P" if workspace_mode == "schedule" else "L"
        for i, lyr in enumerate(raw_layers[:12]):
            m_col = MORANDI_PALETTE[i % len(MORANDI_PALETTE)]
            if isinstance(lyr, str):
                layers.append({"id": f"{prefix}{i}", "name": lyr, "desc": "", "color": m_col})
            else:
                raw_col = str(lyr.get("color") or "").strip()
                col = raw_col if (raw_col.startswith("#") and len(raw_col) == 7) else m_col
                layers.append({
                    "id": str(lyr.get("id") or f"{prefix}{i}"),
                    "name": str(lyr.get("name") or f"层级 {i}"),
                    "desc": str(lyr.get("desc") or ""),
                    "color": col,
                    "row": int(lyr["row"]) if isinstance(lyr.get("row"), (int, float)) else i,
                    "row_order": int(lyr["row_order"]) if isinstance(lyr.get("row_order"), (int, float)) else 0,
                    "offset_x": float(lyr.get("offset_x") or 0.0),
                    "offset_y": float(lyr.get("offset_y") or 0.0),
                    "offset_z": float(lyr.get("offset_z") or 0.0),
                })
        nodes = []
        for idx, n in enumerate(raw_nodes):
            lyr_idx = max(0, min(len(layers) - 1, int(n.get("layer", 0))))
            mod_idx = max(0, min(len(models) - 1, int(n.get("model", 0))))
            weight = max(1, min(5, int(n.get("weight", 3))))
            order = float(n.get("order", idx + 1))
            pts = n.get("points") or n.get("bullets") or n.get("details") or []
            if isinstance(pts, str):
                pts = [pts]
            tags = n.get("tags") or []
            if isinstance(tags, str):
                tags = [tags]
            raw_node_col = str(n.get("color") or "").strip()
            node_col = raw_node_col if (raw_node_col.startswith("#") and len(raw_node_col) == 7) else ""
            nodes.append({
                "id": str(n.get("id") or f"node_{idx+1}"),
                "title": str(n.get("title") or f"节点 {idx+1}"),
                "summary": str(n.get("summary") or ""),
                "model": mod_idx,
                "layer": lyr_idx,
                "order": order,
                "weight": weight,
                "status": str(n.get("status") or ("待开始" if workspace_mode == "schedule" else "已确立")),
                "metric": str(n.get("metric") or ""),
                "due": str(n.get("due") or ""),
                "pinned": bool(n.get("pinned", False)),
                "color": node_col,
                "source_ref": n.get("source_ref", ""),
                "source_quote": n.get("source_quote", ""),
                "source_kind": n.get("source_kind") or "unverified",
                "tags": [str(t) for t in tags],
                "points": [str(p) for p in pts],
                "x": n.get("x"),
                "z": n.get("z"),
            })
        valid_ids = {n["id"] for n in nodes}
        links = []
        if isinstance(raw_links, list):
            for lk in raw_links:
                src = str(lk.get("from") or lk.get("source") or "")
                dst = str(lk.get("to") or lk.get("target") or "")
                kind = str(lk.get("kind") or "support")
                if kind not in ("support", "risk", "verified", "hypothesis"):
                    kind = "support"
                if src in valid_ids and dst in valid_ids and src != dst:
                    raw_lk_col = str(lk.get("color") or "").strip()
                    lk_col = raw_lk_col if (raw_lk_col.startswith("#") and len(raw_lk_col) == 7) else ""
                    cmode = lk.get("curve_mode") if lk.get("curve_mode") in ("auto", "straight", "curved") else "auto"
                    links.append({
                        "from": src,
                        "to": dst,
                        "label": str(lk.get("label") or "关联"),
                        "kind": kind,
                        "color": lk_col,
                        "curve_mode": cmode,
                        "bend_x": float(lk.get("bend_x") or 0.0),
                        "bend_y": float(lk.get("bend_y") or 0.0),
                        "bend_z": float(lk.get("bend_z") or 0.0),
                        "user_annotated": bool(lk.get("user_annotated", False)),
                        "source_ref": lk.get("source_ref", ""),
                        "source_quote": lk.get("source_quote", ""),
                        "source_kind": lk.get("source_kind") or "unverified",
                    })
        return {
            "title": title,
            "subtitle": subtitle,
            "doc_type": doc_type,
            "workspace_mode": workspace_mode,
            "timeline_labels": [str(t) for t in timeline_labels],
            "theme": theme,
            "models": models,
            "layers": layers,
            "nodes": nodes,
            "links": links,
        }

    # Legacy fallback
    layers = [
        {"id": "L0", "name": "顶层命题", "desc": "核心研究问题或目标", "color": MORANDI_PALETTE[0]},
        {"id": "L1", "name": "核心支柱", "desc": "按顺序展开的关键模块", "color": MORANDI_PALETTE[1]},
        {"id": "L2", "name": "方法与证据", "desc": "支撑上层结论的细节与交付", "color": MORANDI_PALETTE[2]},
    ]
    nodes = [{
        "id": "core",
        "title": title,
        "summary": subtitle,
        "model": 0,
        "layer": 0,
        "order": 1,
        "weight": 5,
        "status": "核心定锚",
        "metric": "",
        "due": "",
        "pinned": False,
        "source_ref": "",
        "tags": [doc_type],
        "points": [subtitle] if subtitle else [],
    }]
    links = []
    for s_idx, sys_item in enumerate(bp.get("systems") or []):
        sid = str(sys_item.get("id") or f"s_{s_idx+1}")
        nodes.append({
            "id": sid,
            "title": str(sys_item.get("name") or f"模块 {s_idx+1}"),
            "summary": str(sys_item.get("summary") or ""),
            "model": 0,
            "layer": 1,
            "order": s_idx + 1,
            "weight": 4,
            "status": "核心模块",
            "metric": "",
            "due": "",
            "pinned": False,
            "source_ref": "",
            "tags": [],
            "points": [str(sys_item.get("summary") or "")],
        })
        links.append({"from": sid, "to": "core", "label": "构成支柱", "kind": "support"})
    return {
        "title": title,
        "subtitle": subtitle,
        "doc_type": doc_type,
        "workspace_mode": workspace_mode,
        "timeline_labels": [],
        "theme": theme,
        "models": models,
        "layers": layers,
        "nodes": nodes,
        "links": links,
    }


def render_spatial_3d(bp: Dict, *, default_view: str = "3d") -> str:
    """Compile Spatial Blueprint JSON into a GPU-light Multi-Model 3D + FBI Clue Board HTML."""
    norm = _normalize_blueprint(bp)
    if default_view not in ("2d", "3d"):
        raise ValueError("default_view 应为 2d 或 3d")
    serialized = json.dumps(norm, ensure_ascii=False, allow_nan=False)
    board_id = hashlib.sha256(serialized.encode("utf-8")).hexdigest()[:24]
    bp_json = serialized.replace("<", "\\u003c")
    morandi_json = json.dumps(MORANDI_PALETTE)
    three_code = _load_three_js()
    if not three_code:
        raise FileNotFoundError("缺少离线资源 assets/three.min.js，请重新安装完整 Skill。")
    three_tag = f"<script>\n{three_code}\n</script>"

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data: blob:; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width,initial-scale=1.0" />
<title>{_esc(norm['title'])} · 3D 多模型线索板工作台</title>
<style>
  :root {{
    /* Morandi Warm Plaster Studio (Light) */
    --bg: #f2efe9;
    --surface: rgba(250, 248, 244, 0.96);
    --surface-solid: #faf8f4;
    --surface-hover: #ffffff;
    --text: #2e2c2a;
    --text-sub: #5c5852;
    --text-muted: #847e76;
    --border: rgba(74, 68, 60, 0.14);
    --border-strong: rgba(74, 68, 60, 0.28);
    --shadow: 0 8px 22px rgba(68, 60, 50, 0.08), 0 1px 3px rgba(68, 60, 50, 0.05);
    --shadow-active: 0 14px 34px rgba(107, 129, 153, 0.26), 0 0 0 2px #6b8199;
    --accent: #6b8199;
    --upstream: #5e7e98;
    --downstream: #5f8676;
    --warn: #b8534b;
    --amber: #c49a45;
    --purple: #856f8f;
    --pill-bg: rgba(74, 68, 60, 0.065);
    --input-bg: #f4f1eb;
  }}
  body.theme-clueboard {{
    /* FBI Warm Cork / Linen Clue Board */
    --bg: #e8dfd1;
    --surface: rgba(252, 249, 242, 0.97);
    --surface-solid: #fcf9f2;
    --surface-hover: #ffffff;
    --text: #29241f;
    --text-sub: #564c43;
    --text-muted: #7c7063;
    --border: rgba(94, 76, 56, 0.20);
    --border-strong: rgba(94, 76, 56, 0.36);
    --accent: #a64b44;
    --warn: #b83b33;
    --amber: #c28e2e;
    --input-bg: #f4ede1;
  }}
  body.theme-dark {{
    /* Morandi Charcoal Blueprint (Dark) */
    --bg: #1c2024;
    --surface: rgba(34, 39, 44, 0.96);
    --surface-solid: #242a30;
    --surface-hover: #2c333b;
    --text: #ece7df;
    --text-sub: #c6bfb5;
    --text-muted: #968f86;
    --border: rgba(224, 216, 205, 0.15);
    --border-strong: rgba(224, 216, 205, 0.30);
    --shadow: 0 12px 30px rgba(0, 0, 0, 0.40);
    --shadow-active: 0 16px 38px rgba(140, 163, 184, 0.28), 0 0 0 2px #8ca3b8;
    --accent: #8ca3b8;
    --upstream: #8aa8c2;
    --downstream: #88ae9e;
    --warn: #d47168;
    --amber: #d6b060;
    --purple: #a995b3;
    --pill-bg: rgba(224, 216, 205, 0.10);
    --input-bg: #1e2328;
  }}

  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: 100%; height: 100%; overflow: hidden;
    background: var(--bg);
    color: var(--text);
    font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", "Segoe UI", sans-serif;
    -webkit-font-smoothing: antialiased;
    user-select: none;
  }}

  #gl-canvas {{
    position: fixed; inset: 0; width: 100%; height: 100%; display: block;
    cursor: grab;
  }}
  #gl-canvas:active {{ cursor: grabbing; }}

  #overlay-stage {{
    position: fixed; inset: 0; pointer-events: none; overflow: hidden; z-index: 10;
  }}

  /* Parallel Model / Tower Floating Header Pill + Independent Spin Controls */
  .tower-plate-tag {{
    position: absolute;
    transform: translate(-50%, -100%);
    pointer-events: auto;
    display: inline-flex; align-items: center; gap: 5px;
    padding: 4px 7px 4px 11px;
    border-radius: 99px;
    background: var(--surface-solid);
    border: 1.5px solid var(--border-strong);
    box-shadow: 0 6px 18px rgba(46, 44, 42, 0.12);
    font-size: 11.5px; font-weight: 800; color: var(--text);
    white-space: nowrap;
  }}
  .tower-plate-tag.focused {{
    border-color: var(--accent);
    box-shadow: 0 8px 22px rgba(107, 129, 153, 0.28), 0 0 0 1.5px var(--accent);
  }}
  .tower-plate-tag .dot {{ width: 8px; height: 8px; border-radius: 50%; flex-shrink: 0; }}
  .tower-focus-btn {{
    border: none; background: transparent; color: inherit; font: inherit;
    cursor: pointer; display: inline-flex; align-items: center; gap: 6px; padding: 1px 3px;
  }}
  .tower-focus-btn:hover {{ color: var(--accent); }}
  .tower-spin-handle {{
    border: 1px solid var(--border); background: var(--pill-bg); color: var(--text-sub);
    border-radius: 99px; padding: 2px 7px; font-size: 10.5px; font-weight: 700;
    cursor: ew-resize; display: inline-flex; align-items: center; gap: 3px;
    transition: background 0.14s, color 0.14s, border-color 0.14s;
  }}
  .tower-move-handle {{
    border: 1px solid var(--border); background: var(--pill-bg); color: var(--text-sub);
    border-radius: 99px; padding: 2px 7px; font-size: 10.5px; font-weight: 700;
    cursor: move; display: inline-flex; align-items: center; gap: 3px;
    transition: background 0.14s, color 0.14s, border-color 0.14s;
  }}
  .tower-move-handle:hover, .tower-move-handle.moving {{
    background: var(--downstream); color: #faf8f4; border-color: var(--downstream);
  }}
  .tower-spin-handle:hover, .tower-spin-handle.spinning {{
    background: var(--accent); color: #faf8f4; border-color: var(--accent);
  }}
  body.theme-dark .tower-spin-handle:hover, body.theme-dark .tower-spin-handle.spinning {{ color: #1c2024; }}
  .tower-spin-reset {{
    border: none; background: transparent; color: var(--text-muted);
    font-size: 11px; cursor: pointer; padding: 1px 4px; border-radius: 99px;
  }}
  .tower-spin-reset:hover {{ background: var(--pill-bg); color: var(--text); }}

  /* Layer Plate Tags */
  .layer-plate-tag {{
    position: absolute;
    transform: translate(0, -50%);
    pointer-events: auto;
    cursor: pointer;
    display: flex; align-items: center; gap: 8px;
    padding: 6px 14px;
    border-radius: 9px;
    background: var(--surface-solid);
    border: 1.5px solid var(--border-strong);
    box-shadow: 0 5px 16px rgba(68, 60, 50, 0.12);
    font-size: 16px; font-weight: 800; letter-spacing: 0.01em; color: var(--text);
    white-space: nowrap;
  }}
  .layer-plate-tag .dot {{ width: 11px; height: 11px; border-radius: 3px; flex-shrink: 0; }}

  /* Clickable Timeline Axis Ticks */
  .time-tick-tag {{
    position: absolute;
    transform: translate(-50%, 0);
    padding: 4px 10px;
    border-radius: 99px;
    font-size: 10.5px; font-weight: 700;
    background: var(--surface);
    border: 1px solid var(--border-strong);
    color: var(--text);
    white-space: nowrap;
    pointer-events: auto;
    cursor: pointer;
    box-shadow: 0 3px 10px rgba(68, 60, 50, 0.08);
    display: inline-flex; align-items: center; gap: 4px;
  }}
  .time-tick-tag:hover {{ border-color: var(--accent); background: var(--surface-hover); }}
  .time-tick-tag.add-tick {{ border-style: dashed; color: var(--accent); }}
  .time-tick-tag.move-axis-tick {{ cursor: move; color: var(--downstream); border-color: var(--downstream); }}
  .time-tick-tag.stretch-axis-tick {{ cursor: ew-resize; color: var(--accent); border-color: var(--accent); }}

  .link-label-tag {{
    position: absolute;
    transform: translate(-50%, -50%);
    padding: 3px 9px;
    border-radius: 99px;
    font-size: 11px; font-weight: 700;
    background: var(--surface-solid);
    border: 1.5px solid var(--border-strong);
    color: var(--text);
    box-shadow: 0 3px 12px rgba(68, 60, 50, 0.14);
    white-space: nowrap;
    pointer-events: auto;
    cursor: pointer;
    transition: transform 0.12s ease, box-shadow 0.12s ease;
  }}
  .link-label-tag:hover {{
    transform: translate(-50%, -50%) scale(1.06);
    box-shadow: 0 6px 18px rgba(68, 60, 50, 0.22);
    z-index: 9200 !important;
  }}
  .node-card.link-target-hover {{
    box-shadow: 0 0 0 3px var(--downstream), 0 14px 32px rgba(95, 134, 118, 0.34) !important;
  }}

  /* GPU-Light Spatial Node Cards (NO heavy backdrop-filter!) + FBI Pushpin */
  .node-card {{
    position: absolute;
    transform-origin: center center;
    pointer-events: auto;
    background: var(--surface);
    border: 1px solid var(--border);
    border-top: 3.5px solid var(--node-color, #6b8199);
    border-radius: 11px;
    box-shadow: var(--shadow);
    padding: 10px 12px;
    cursor: grab;
    transition: opacity 0.18s ease, box-shadow 0.15s ease, border-color 0.15s ease;
    will-change: transform;
  }}
  /* FBI Pushpin Head at Top-Center of Every Card */
  .card-pin {{
    position: absolute; top: -6px; left: 50%; transform: translateX(-50%);
    width: 11px; height: 11px; border-radius: 50%;
    background: var(--node-color, #6b8199);
    border: 2px solid var(--surface-solid);
    box-shadow: 0 2px 5px rgba(0, 0, 0, 0.25);
    pointer-events: none;
  }}
  .node-card.pinned .card-pin {{ background: #c49a45; width: 13px; height: 13px; top: -7px; }}
  body.theme-clueboard .card-pin {{ background: #b83b33; width: 12px; height: 12px; top: -7px; }}
  body.theme-clueboard .node-card.pinned .card-pin {{ background: #c28e2e; }}

  body:not(.orbiting) .node-card:hover {{ background: var(--surface-hover); border-color: var(--border-strong); z-index: 9000 !important; }}
  .node-card.dragging {{ cursor: grabbing; box-shadow: 0 20px 44px rgba(46, 44, 42, 0.24); z-index: 9500 !important; }}
  .node-card.selected {{ box-shadow: var(--shadow-active); background: var(--surface-solid); }}
  .node-card.link-source {{ box-shadow: 0 0 0 3px var(--amber), 0 12px 28px rgba(196, 154, 69, 0.30); }}
  .node-card.rel-upstream {{ box-shadow: 0 8px 24px rgba(94, 126, 152, 0.22), 0 0 0 2px var(--upstream); }}
  .node-card.rel-downstream {{ box-shadow: 0 8px 24px rgba(95, 134, 118, 0.22), 0 0 0 2px var(--downstream); }}
  .node-card.diag-weak {{ box-shadow: 0 0 0 2.5px var(--warn), 0 10px 26px rgba(184, 83, 75, 0.26); }}
  .node-card.diag-orphan {{ box-shadow: 0 0 0 2.5px var(--amber), 0 10px 26px rgba(196, 154, 69, 0.26); }}
  .node-card.diag-hub {{ box-shadow: 0 0 0 2.5px var(--purple), 0 10px 26px rgba(133, 111, 143, 0.26); }}
  .node-card.pinned {{
    border: 1.5px solid #c49a45;
    border-top: 4.5px solid #c49a45;
    background: linear-gradient(180deg, rgba(196, 154, 69, 0.13) 0%, var(--surface-solid) 42%);
    box-shadow: 0 10px 28px rgba(196, 154, 69, 0.28), 0 0 0 1.5px rgba(196, 154, 69, 0.42);
  }}
  .node-card.dimmed {{ opacity: 0.19 !important; filter: saturate(0.35); }}

  .node-card.w-5 {{ width: 228px; padding: 11px 13px; border-top-width: 4.5px; }}
  .node-card.w-4 {{ width: 200px; padding: 10px 12px; border-top-width: 3.5px; }}
  .node-card.w-3 {{ width: 180px; padding: 9px 11px; border-top-width: 3px; }}
  .node-card.w-2 {{ width: 162px; padding: 8px 10px; border-top-width: 2.5px; }}
  .node-card.w-1 {{ width: 146px; padding: 7px 9px; border-top-width: 2px; }}

  .node-card.zoom-compact:not(:hover):not(.pres-focus) {{ padding: 9px 11px; }}
  .node-card.w-5.zoom-compact:not(:hover):not(.pres-focus) {{ width: 212px; }}
  .node-card.w-4.zoom-compact:not(:hover):not(.pres-focus) {{ width: 192px; }}
  .node-card.w-3.zoom-compact:not(:hover):not(.pres-focus) {{ width: 176px; }}
  .node-card.w-2.zoom-compact:not(:hover):not(.pres-focus) {{ width: 162px; }}
  .node-card.zoom-compact:not(:hover):not(.pres-focus) .card-summary,
  .node-card.zoom-compact:not(:hover):not(.pres-focus) .card-metric,
  .node-card.zoom-compact:not(:hover):not(.pres-focus) .card-source,
  .node-card.zoom-compact:not(:hover):not(.pres-focus) .card-link-count {{ display: none; }}
  .node-card.zoom-compact:not(:hover):not(.pres-focus) .card-star-btn {{ font-size: 18px; opacity: 0.85; padding: 0 3px; }}
  .node-card.zoom-compact:not(:hover):not(.pres-focus) .card-title {{ font-size: 15px; font-weight: 800; line-height: 1.28; margin: 5px 0 6px; }}
  .node-card.w-5.zoom-compact:not(:hover):not(.pres-focus) .card-title {{ font-size: 16px; }}
  .node-card.zoom-compact:not(:hover):not(.pres-focus) .card-weight-dots {{ gap: 3px; }}
  .node-card.zoom-compact:not(:hover):not(.pres-focus) .card-weight-dots span {{ width: 11px; height: 4px; }}

  .card-top {{ display: flex; align-items: center; justify-content: space-between; gap: 4px; margin-bottom: 4px; }}
  .card-ord {{
    font-size: 9.5px; font-weight: 700; color: var(--node-color, #6b8199);
    background: var(--pill-bg); padding: 1px 6px; border-radius: 5px; white-space: nowrap;
  }}
  .card-status {{
    font-size: 9.5px; font-weight: 600; padding: 1px 6px; border-radius: 99px;
    background: var(--pill-bg); color: var(--text-sub); white-space: nowrap;
  }}
  .card-status.risk {{ background: rgba(184, 83, 75, 0.16); color: var(--warn); }}
  .card-status.core {{ background: rgba(107, 129, 153, 0.17); color: var(--accent); }}
  .card-status.done {{ background: rgba(95, 134, 118, 0.17); color: var(--downstream); }}
  .card-star-btn {{
    border: none; background: transparent; cursor: pointer;
    font-size: 15px; line-height: 1; padding: 1px 3px; border-radius: 5px;
    color: var(--text-muted); opacity: 0.65;
    transition: transform 0.14s ease, opacity 0.14s ease, color 0.14s ease;
  }}
  .card-star-btn:hover {{ opacity: 1; background: var(--pill-bg); transform: scale(1.12); }}
  .card-star-btn.on {{ color: #c49a45; opacity: 1; }}

  .card-title {{
    font-size: 13.5px; font-weight: 700; line-height: 1.3; color: var(--text);
    margin-bottom: 3px;
    display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden;
  }}
  .node-card.w-5 .card-title {{ font-size: 14.5px; }}
  .card-summary {{
    font-size: 10.5px; line-height: 1.4; color: var(--text-sub);
    display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden;
    margin-bottom: 4px;
  }}
  .card-metric {{
    margin-top: 4px; display: inline-block; font-size: 9.5px; font-weight: 700;
    color: var(--node-color, #6b8199); background: var(--pill-bg);
    padding: 2px 6px; border-radius: 5px; max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
  }}
  .card-source {{
    margin-top: 4px; font-size: 9.5px; color: var(--text-muted);
    display: flex; align-items: center; gap: 4px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  }}
  .card-diag-pill {{ margin-top: 4px; display: inline-block; font-size: 9.5px; font-weight: 700; padding: 2px 7px; border-radius: 99px; }}
  .card-diag-pill.weak {{ background: rgba(184,83,75,0.16); color: var(--warn); }}
  .card-diag-pill.orphan {{ background: rgba(196,154,69,0.18); color: var(--amber); }}
  .card-diag-pill.hub {{ background: rgba(133,111,143,0.18); color: var(--purple); }}
  .card-weight-dots {{ display: flex; align-items: center; gap: 2px; }}
  .card-weight-dots span {{ width: 8px; height: 3px; border-radius: 2px; background: var(--border); }}
  .card-weight-dots span.on {{ background: var(--node-color, #6b8199); }}
  .card-foot {{ display: flex; align-items: center; justify-content: space-between; margin-top: 5px; }}
  .card-link-count {{ font-size: 9.5px; color: var(--text-muted); font-weight: 600; }}

  /* Top HUD */
  .hud-top {{
    position: fixed; top: 12px; left: 14px; right: 14px;
    display: flex; align-items: flex-start; justify-content: space-between; gap: 10px;
    pointer-events: none; z-index: 30;
  }}
  .brand-pill {{
    pointer-events: auto;
    background: var(--surface-solid);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 8px 13px;
    box-shadow: var(--shadow);
    max-width: 305px;
  }}
  .brand-kicker {{
    display: flex; align-items: center; gap: 5px;
    font-size: 10px; font-weight: 700; color: var(--accent); margin-bottom: 2px; white-space: nowrap;
  }}
  .save-dot {{ color: var(--downstream); font-weight: 700; }}
  .brand-title-input {{
    width: 100%;
    font-family: inherit;
    font-size: 14px; font-weight: 800; color: var(--text); line-height: 1.3;
    background: transparent;
    border: 1px solid transparent;
    border-radius: 6px;
    padding: 2px 5px;
    margin: 0 -5px;
    outline: none;
    transition: background 0.14s, border-color 0.14s;
  }}
  .brand-title-input:hover {{ background: var(--pill-bg); border-color: var(--border); }}
  .brand-title-input:focus {{ background: var(--input-bg); border-color: var(--accent); }}

  .toolbar-cluster {{
    pointer-events: auto;
    display: flex; flex-wrap: wrap; align-items: center; justify-content: flex-end; gap: 5px;
    max-width: calc(100vw - 335px);
  }}
  .bar-group {{
    display: flex; align-items: center; gap: 2px;
    background: var(--surface-solid);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 3px;
    box-shadow: var(--shadow);
  }}
  .tbtn {{
    border: none; background: transparent; color: var(--text-sub);
    font-size: 11px; font-weight: 600;
    padding: 5px 8px; border-radius: 7px;
    cursor: pointer; transition: background 0.12s, color 0.12s;
    display: inline-flex; align-items: center; gap: 3px; white-space: nowrap;
  }}
  .tbtn:hover:not(:disabled) {{ background: var(--pill-bg); color: var(--text); }}
  .tbtn:disabled {{ opacity: 0.34; cursor: not-allowed; }}
  .tbtn.active {{ background: var(--accent); color: #faf8f4; }}
  body.theme-dark .tbtn.active {{ color: #1c2024; }}
  .tbtn.warn-active {{ background: var(--amber); color: #faf8f4; }}
  .tbtn.diag-active {{ background: var(--purple); color: #faf8f4; }}
  .tbtn.pres-active {{ background: var(--downstream); color: #faf8f4; }}
  .tbtn.star-active {{ background: #c49a45; color: #faf8f4; }}
  .tbtn.clue-active {{ background: #a64b44; color: #faf8f4; }}

  /* FBI Reasoning Breadcrumb Bar (Shows active clue chain when a node is selected) */
  #clue-trail {{
    position: fixed; bottom: 72px; left: 50%; transform: translateX(-50%);
    background: var(--surface-solid);
    border: 1.5px solid var(--border-strong);
    border-radius: 99px;
    padding: 6px 14px;
    box-shadow: 0 10px 28px rgba(46, 44, 42, 0.16);
    z-index: 34;
    display: none; align-items: center; gap: 6px;
    max-width: min(820px, 92vw); overflow-x: auto; white-space: nowrap;
    font-size: 11.5px;
  }}
  #clue-trail.open {{ display: flex; }}
  .trail-node {{
    padding: 2px 8px; border-radius: 99px; font-weight: 700; cursor: pointer;
    background: var(--pill-bg); color: var(--text);
  }}
  .trail-node.cur {{ background: var(--accent); color: #faf8f4; }}
  body.theme-dark .trail-node.cur {{ color: #1c2024; }}
  .trail-arrow {{ font-size: 10.5px; color: var(--text-muted); font-weight: 600; }}

  /* Bottom Control Dock */
  .hud-bottom {{
    position: fixed; bottom: 14px; left: 14px; right: 14px;
    display: flex; align-items: flex-end; justify-content: space-between; gap: 10px;
    pointer-events: none; z-index: 30;
  }}
  .dock-panel {{
    pointer-events: auto;
    display: flex; align-items: center; gap: 7px; flex-wrap: wrap;
    background: var(--surface-solid);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 6px 10px;
    box-shadow: var(--shadow);
  }}
  .layer-chip {{
    display: inline-flex; align-items: center; gap: 5px;
    padding: 4px 8px; border-radius: 7px;
    font-size: 11px; font-weight: 600;
    border: 1px solid var(--border); background: var(--surface-solid);
    color: var(--text); cursor: pointer;
  }}
  .layer-chip.off {{ opacity: 0.4; text-decoration: line-through; }}
  .layer-chip .sw {{ width: 8px; height: 8px; border-radius: 3px; }}
  .layer-chip-add {{
    border: 1px dashed var(--border-strong); background: transparent;
    color: var(--text-sub); font-size: 11px; font-weight: 700;
    padding: 4px 8px; border-radius: 7px; cursor: pointer;
  }}
  .layer-chip-add:hover {{ border-color: var(--accent); color: var(--accent); }}
  .ctrl-sep {{
    display: flex; align-items: center; gap: 5px;
    padding-left: 7px; border-left: 1px solid var(--border);
    font-size: 11px; font-weight: 600; color: var(--text-sub);
  }}
  .ctrl-sep input[type="range"] {{ width: 72px; accent-color: var(--accent); cursor: pointer; }}
  .zoom-btn {{
    width: 23px; height: 23px; border-radius: 6px;
    border: 1px solid var(--border); background: var(--surface-solid);
    color: var(--text); font-size: 13px; font-weight: 700;
    cursor: pointer; display: inline-flex; align-items: center; justify-content: center;
  }}
  .hint-pill {{
    pointer-events: auto;
    background: var(--surface-solid);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 6px 10px;
    font-size: 10.5px; color: var(--text-muted);
    box-shadow: var(--shadow);
  }}
  .hint-pill b {{ color: var(--text); }}

  /* Diagnostics Panel, Presentation Bar, Mode Banner, Inspector, Modals */
  #diag-panel {{
    position: fixed; left: 14px; top: 88px; width: 314px; max-height: calc(100vh - 180px);
    background: var(--surface-solid); border: 1px solid var(--border); border-radius: 14px;
    box-shadow: 0 18px 40px rgba(46, 44, 42, 0.16); z-index: 34; display: none; flex-direction: column; overflow: hidden;
  }}
  #diag-panel.open {{ display: flex; }}
  .diag-head {{ padding: 11px 14px; border-bottom: 1px solid var(--border); display: flex; align-items: center; justify-content: space-between; }}
  .diag-score {{ font-size: 11.5px; font-weight: 800; padding: 2px 9px; border-radius: 99px; background: rgba(95, 134, 118, 0.16); color: var(--downstream); }}
  .diag-body {{ padding: 10px 12px; overflow-y: auto; display: flex; flex-direction: column; gap: 8px; }}
  .diag-item {{ padding: 8px 10px; border-radius: 10px; border: 1px solid var(--border); background: var(--input-bg); cursor: pointer; }}
  .diag-item:hover {{ border-color: var(--accent); }}
  .diag-item .dt {{ font-size: 12px; font-weight: 700; color: var(--text); margin-bottom: 2px; display: flex; align-items: center; justify-content: space-between; }}
  .diag-item .dd {{ font-size: 11px; color: var(--text-sub); line-height: 1.4; }}

  #pres-bar {{
    position: fixed; bottom: 72px; left: 50%; transform: translateX(-50%);
    background: var(--surface-solid); border: 1px solid var(--border-strong); border-radius: 14px;
    padding: 8px 14px; box-shadow: 0 16px 40px rgba(46, 44, 42, 0.20); z-index: 38;
    display: none; align-items: center; gap: 10px; max-width: min(680px, 92vw);
  }}
  #pres-bar.open {{ display: flex; }}
  .pres-info {{ min-width: 210px; max-width: 350px; }}
  .pres-step-badge {{ font-size: 10px; font-weight: 800; color: var(--downstream); }}
  .pres-step-title {{ font-size: 13px; font-weight: 800; color: var(--text); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
  .pres-step-sub {{ font-size: 11px; color: var(--text-muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}

  #mode-banner {{
    position: fixed; top: 76px; left: 50%; transform: translateX(-50%);
    background: var(--surface-solid); color: var(--text);
    border: 1.5px solid var(--border-strong);
    padding: 8px 14px; border-radius: 99px; font-size: 11.5px; font-weight: 700;
    box-shadow: 0 12px 32px rgba(46, 44, 42, 0.14); z-index: 40; display: none; align-items: center; gap: 8px;
  }}
  #mode-banner .mb-swatch {{
    width: 22px; height: 22px; border-radius: 50%;
    border: 2px solid var(--surface-solid);
    box-shadow: 0 0 0 1.5px var(--border-strong);
    cursor: pointer; padding: 0; flex-shrink: 0;
    transition: transform 0.12s ease, box-shadow 0.12s ease;
  }}
  #mode-banner .mb-swatch:hover {{ transform: scale(1.12); }}
  #mode-banner .mb-swatch.active {{ box-shadow: 0 0 0 2px var(--text); transform: scale(1.1); }}
  #mode-banner .mb-btn {{
    background: var(--pill-bg); border: 1px solid var(--border); color: var(--text);
    padding: 4px 10px; border-radius: 99px; font-size: 11px; font-weight: 700; cursor: pointer;
    display: inline-flex; align-items: center; gap: 5px;
  }}
  #mode-banner .mb-btn:hover {{ background: var(--surface-hover); border-color: var(--border-strong); }}

  #inspector {{
    position: fixed; top: 104px; right: 14px; bottom: 72px; width: 326px;
    background: var(--surface-solid); border: 1px solid var(--border); border-radius: 15px;
    box-shadow: 0 20px 50px rgba(46, 44, 42, 0.16); z-index: 35;
    display: flex; flex-direction: column; transform: translateX(370px);
    transition: transform 0.2s cubic-bezier(0.22, 1, 0.36, 1); overflow: hidden;
  }}
  #inspector.open {{ transform: translateX(0); }}
  .insp-head {{ padding: 12px 15px; border-bottom: 1px solid var(--border); display: flex; align-items: center; justify-content: space-between; gap: 6px; }}
  .insp-head-edit {{ display: flex; align-items: center; gap: 5px; font-size: 13.5px; font-weight: 800; color: var(--text); min-width: 0; }}
  .insp-back-btn {{
    display: none; align-items: center; gap: 2px;
    border: 1px solid var(--border); background: var(--pill-bg); color: var(--text);
    padding: 2px 7px; border-radius: 7px; font-size: 11.5px; font-weight: 700;
    cursor: pointer; flex-shrink: 0; transition: background 0.14s, border-color 0.14s;
  }}
  .insp-back-btn:hover {{ background: var(--surface-hover); border-color: var(--border-strong); }}
  .insp-back-btn.show {{ display: inline-flex; }}
  .insp-layer-id-input {{
    width: 82px; font-family: inherit; font-size: 13.5px; font-weight: 800; color: var(--text);
    background: var(--input-bg); border: 1px solid var(--border); border-radius: 7px;
    padding: 2px 7px; outline: none; transition: border-color 0.14s, background 0.14s;
  }}
  .insp-layer-id-input:hover {{ border-color: var(--border-strong); }}
  .insp-layer-id-input:focus {{ border-color: var(--accent); background: var(--surface-solid); }}
  .insp-star-btn {{
    border: none; background: transparent; cursor: pointer;
    font-size: 22px; line-height: 1; padding: 2px 6px; border-radius: 7px;
    color: var(--text-muted); transition: transform 0.14s ease, color 0.14s ease, background 0.14s ease;
  }}
  .insp-star-btn:hover {{ background: var(--pill-bg); color: #c49a45; transform: scale(1.12); }}
  .insp-star-btn.star-active {{ color: #c49a45; }}
  .insp-close {{ border: none; background: var(--pill-bg); color: var(--text-sub); width: 26px; height: 26px; border-radius: 7px; cursor: pointer; font-size: 13px; }}
  .insp-body {{ flex: 1; overflow-y: auto; padding: 12px 15px; display: flex; flex-direction: column; gap: 11px; user-select: text; }}
  .field label {{ display: flex; align-items: center; justify-content: space-between; font-size: 13px; font-weight: 800; color: var(--text); margin-bottom: 5px; }}
  .field label span {{ font-size: 12px; font-weight: 700; color: var(--text-muted); }}
  .field input[type="text"], .field input[type="number"], .field select, .field textarea {{
    width: 100%; border: 1px solid var(--border); background: var(--input-bg); color: var(--text);
    border-radius: 8px; padding: 6px 9px; font-size: 12px; font-family: inherit; outline: none;
  }}
  .field textarea {{ resize: vertical; min-height: 76px; line-height: 1.45; }}
  .grid-2 {{ display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }}
  .rel-section {{ border-top: 1px solid var(--border); padding-top: 9px; }}
  .rel-head {{ display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-bottom: 6px; }}
  .rel-title {{ font-size: 13px; font-weight: 800; color: var(--text); margin-bottom: 6px; }}
  .rel-head .rel-title {{ margin-bottom: 0; }}
  .rel-item {{ display: flex; align-items: center; justify-content: space-between; gap: 6px; padding: 5px 8px; border-radius: 7px; background: var(--pill-bg); margin-bottom: 4px; font-size: 11.5px; }}
  .rel-item .rel-go {{ cursor: pointer; color: var(--text); font-weight: 600; flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }}
  .rel-item .rel-go:hover {{ color: var(--accent); text-decoration: underline; }}
  .rel-item .rel-tag {{ font-size: 10px; color: var(--text-muted); padding: 1px 5px; border-radius: 4px; background: var(--surface-solid); }}
  .rel-item .rel-del {{ border: none; background: transparent; color: var(--warn); cursor: pointer; font-size: 12px; padding: 0 4px; }}
  .insp-foot {{ padding: 10px 15px; border-top: 1px solid var(--border); display: flex; align-items: center; justify-content: space-between; gap: 8px; }}
  .btn-danger {{ border: 1px solid rgba(184,83,75,0.35); background: rgba(184,83,75,0.10); color: var(--warn); font-size: 11.5px; font-weight: 700; padding: 6px 11px; border-radius: 8px; cursor: pointer; }}
  .btn-primary {{ border: none; background: var(--accent); color: #faf8f4; font-size: 11.5px; font-weight: 700; padding: 7px 13px; border-radius: 8px; cursor: pointer; }}
  body.theme-dark .btn-primary {{ color: #1c2024; }}

  .modal-backdrop {{ position: fixed; inset: 0; background: rgba(46, 44, 42, 0.44); display: none; align-items: center; justify-content: center; z-index: 60; }}
  .modal-backdrop.open {{ display: flex; }}
  .modal-box {{ width: min(640px, 92vw); max-height: 82vh; background: var(--surface-solid); border: 1px solid var(--border); border-radius: 16px; padding: 18px; display: flex; flex-direction: column; gap: 12px; box-shadow: 0 24px 60px rgba(0, 0, 0, 0.28); }}
  .modal-box pre {{ flex: 1; overflow: auto; background: var(--input-bg); border: 1px solid var(--border); border-radius: 10px; padding: 12px; font-size: 12px; line-height: 1.52; color: var(--text); white-space: pre-wrap; user-select: text; }}
  .modal-actions {{ display: flex; justify-content: space-between; align-items: center; gap: 8px; }}
  .layer-mgr-list {{ display: flex; flex-direction: column; gap: 8px; overflow-y: auto; max-height: 46vh; }}
  .layer-mgr-row {{ display: grid; grid-template-columns: 24px 56px 1fr 1fr auto; gap: 8px; align-items: center; padding: 8px 10px; border-radius: 10px; background: var(--input-bg); border: 1px solid var(--border); }}
  .layer-mgr-row input {{ border: 1px solid var(--border); background: var(--surface-solid); color: var(--text); border-radius: 6px; padding: 5px 8px; font-size: 12px; outline: none; width: 100%; }}
  .rel-details {{ border-bottom: 1px solid var(--border); padding: 4px 0 8px; margin-bottom: 6px; }}
  .rel-details label {{ display: grid; gap: 3px; margin: 5px 0; font-size: 11px; }}
  .rel-details input, .rel-details textarea, .rel-details select {{ width: 100%; color: var(--text); background: var(--input-bg); border: 1px solid var(--border); border-radius: 5px; padding: 4px; }}
  .color-dot-btn {{ width: 22px; height: 22px; border-radius: 6px; border: 1.5px solid rgba(0,0,0,0.16); cursor: pointer; flex-shrink: 0; transition: transform 0.12s; }}
  .color-dot-btn:hover {{ transform: scale(1.1); }}

  /* Live SVG Rubber-Band Clue Line while Dragging */
  #link-drag-svg {{
    position: fixed; inset: 0; width: 100vw; height: 100vh;
    pointer-events: none; z-index: 25; display: none;
  }}

  /* Word-Style Morandi Color Picker (Examples + 12 Morandi Swatches + Custom) */
  .morandi-picker {{
    display: flex; flex-direction: column; gap: 7px;
    padding: 8px 10px; border-radius: 10px;
    background: var(--input-bg); border: 1px solid var(--border);
  }}
  .mp-section-lbl {{
    font-size: 10px; font-weight: 700; color: var(--text-muted);
    display: flex; align-items: center; justify-content: space-between;
  }}
  .mp-examples {{ display: flex; flex-wrap: wrap; gap: 5px; }}
  .mp-example-chip {{
    display: inline-flex; align-items: center; gap: 5px;
    padding: 3px 8px; border-radius: 99px;
    font-size: 11px; font-weight: 700; color: var(--text);
    background: var(--surface-solid); border: 1.5px solid var(--border);
    cursor: pointer; transition: all 0.13s ease;
  }}
  .mp-example-chip:hover {{ border-color: var(--border-strong); background: var(--surface-hover); }}
  .mp-example-chip.active {{ border-color: var(--chip-col, var(--accent)); box-shadow: 0 0 0 1.5px var(--chip-col, var(--accent)); }}
  .mp-example-chip .dot {{ width: 9px; height: 9px; border-radius: 50%; flex-shrink: 0; }}
  .mp-swatches {{ display: flex; flex-wrap: wrap; align-items: center; gap: 5px; }}
  .mp-swatch {{
    width: 20px; height: 20px; border-radius: 5px;
    border: 1.5px solid rgba(46, 44, 42, 0.16); cursor: pointer;
    transition: transform 0.12s ease, box-shadow 0.12s ease;
    padding: 0;
  }}
  .mp-swatch:hover {{ transform: scale(1.14); }}
  .mp-swatch.active {{ box-shadow: 0 0 0 2px var(--surface-solid), 0 0 0 3.5px var(--text); transform: scale(1.08); }}
  .mp-custom-wrap {{
    position: relative; width: 22px; height: 22px; border-radius: 5px;
    border: 1.5px dashed var(--border-strong); background: var(--surface-solid);
    display: inline-flex; align-items: center; justify-content: center;
    font-size: 11px; cursor: pointer; overflow: hidden;
  }}
  .mp-custom-wrap input[type="color"] {{
    position: absolute; inset: -4px; width: 32px; height: 32px; opacity: 0; cursor: pointer;
  }}

  /* Floating Word-Style Color Popover (for existing layers/models) */
  #color-popover {{
    position: fixed; z-index: 80; display: none; width: 274px;
    background: var(--surface-solid); border: 1px solid var(--border-strong);
    border-radius: 13px; padding: 10px; box-shadow: 0 18px 46px rgba(46, 44, 42, 0.24);
  }}
  #color-popover.open {{ display: block; }}

  /* On-Line Annotation & Color Popover */
  #link-popover {{
    position: fixed; z-index: 75; display: none; width: 296px;
    background: var(--surface-solid); border: 1px solid var(--border-strong);
    border-radius: 14px; padding: 12px; box-shadow: 0 18px 48px rgba(46, 44, 42, 0.22);
    flex-direction: column; gap: 9px;
  }}
  #link-popover.open {{ display: flex; }}
  .lp-head {{ display: flex; align-items: center; justify-content: space-between; font-size: 12px; font-weight: 800; color: var(--text); }}
  .lp-input {{
    width: 100%; border: 1px solid var(--border-strong); background: var(--input-bg); color: var(--text);
    border-radius: 8px; padding: 6px 9px; font-size: 12px; font-family: inherit; outline: none;
  }}
  .lp-input:focus {{ border-color: var(--accent); }}
  .lp-foot {{ display: flex; align-items: center; justify-content: space-between; gap: 6px; }}
  .layer-add-box {{
    display: flex; flex-direction: column; gap: 8px;
    padding: 10px 12px; border-radius: 11px;
    background: var(--input-bg); border: 1px dashed var(--border-strong);
  }}
  .layer-add-top {{ display: flex; align-items: center; gap: 8px; }}
  .layer-add-top input {{
    flex: 1; border: 1px solid var(--border); background: var(--surface-solid);
    color: var(--text); border-radius: 7px; padding: 6px 9px; font-size: 12px; outline: none;
  }}
  .layer-row-group {{
    display: inline-flex; align-items: center; gap: 3px;
    padding: 2px 4px; border-radius: 99px;
    border: 1px dashed var(--border-strong); background: var(--pill-bg);
  }}
  .layer-chip {{ cursor: grab; user-select: none; position: relative; transition: transform 0.12s, box-shadow 0.12s, border-color 0.12s; }}
  .layer-chip:active {{ cursor: grabbing; }}
  .layer-chip.dragging-chip {{ opacity: 0.45; transform: scale(0.96); }}
  .layer-chip.drop-before {{ box-shadow: -3px 0 0 0 var(--accent); }}
  .layer-chip.drop-after {{ box-shadow: 3px 0 0 0 var(--accent); }}
  .layer-chip.drop-merge {{ box-shadow: 0 0 0 2.5px var(--downstream); background: var(--surface-hover); }}
</style>
</head>
<body data-board-id="{board_id}" data-start-view="3d">
<canvas id="gl-canvas"></canvas>
<svg id="link-drag-svg" aria-hidden="true">
  <defs>
    <marker id="drag-arrow-head" markerWidth="9" markerHeight="7" refX="7" refY="3.5" orient="auto">
      <polygon points="0 0, 9 3.5, 0 7" fill="#6B8199" id="drag-arrow-poly"></polygon>
    </marker>
  </defs>
  <path id="link-drag-path" d="" fill="none" stroke="#6B8199" stroke-width="2.6" stroke-dasharray="6 4" marker-end="url(#drag-arrow-head)"></path>
</svg>
<div id="overlay-stage"></div>

<!-- Top HUD -->
<div class="hud-top">
  <div class="brand-pill" id="brand-pill">
    <div class="brand-kicker">
      <span id="doc-type-badge">3D 空间</span>
      <span>·</span>
      <span id="stats-badge">1 模型 · 0 节点</span>
      <span>·</span>
      <span class="save-dot" id="save-badge">✓ 自动保存</span>
    </div>
    <input class="brand-title-input" id="doc-title" type="text" title="点击自定义项目标题" aria-label="项目标题" placeholder="输入项目标题..." />
  </div>

  <div class="toolbar-cluster" id="toolbar-cluster">
    <div class="bar-group" id="mode-group">
      <button class="tbtn" data-wmode="structure" title="抽象层级 × 行文顺序">🏛 拆解</button>
      <button class="tbtn" data-wmode="schedule" title="紧急度分层 × 时间排期">📅 计划</button>
    </div>

    <div class="bar-group" id="view-group">
      <button class="tbtn active" data-view="iso" title="全局等轴测视角">🌐 全景</button>
      <button class="tbtn" data-view="front" title="正面剖视">➡️ 正视</button>
      <button class="tbtn" data-view="top" title="顶视线索网">🔝 顶视</button>
      <button class="tbtn" data-view="side" title="侧视纵深">🧱 侧视</button>
    </div>

    <div class="bar-group">
      <button class="tbtn" id="btn-link-density" title="切换连线密度：精简主干脉络 / 显示全部连线 / 仅看选中链路">🧭 主干脉络</button>
      <button class="tbtn" id="btn-only-pinned" title="仅高亮已星标的重点任务">⭐ 重点</button>
      <button class="tbtn" id="btn-diag" title="体检孤岛与高危卡点">🔍 体检</button>
      <button class="tbtn" id="btn-pres" title="逐层/逐塔演说模式">▶ 演说</button>
    </div>

    <div class="bar-group">
      <button class="tbtn" id="btn-undo" title="撤销 (Cmd/Ctrl+Z)" disabled>↶</button>
      <button class="tbtn" id="btn-redo" title="重做 (Cmd/Ctrl+Shift+Z)" disabled>↷</button>
      <button class="tbtn" id="btn-manage-models" title="新增或管理并行 3D 模型塔">＋ 并行模型</button>
      <button class="tbtn" id="btn-manage-layers" title="新增或管理层级">＋ 层级</button>
      <button class="tbtn" id="btn-add-node" title="新增节点">＋ 节点</button>
      <button class="tbtn" id="btn-link-mode" title="拉 FBI 线索箭头（支持跨模型连线！）">🔗 线索线</button>
      <button class="tbtn" id="btn-relayout" title="智能重新排布">↕ 重排</button>
      <button class="tbtn" id="btn-theme" title="切换浅色莫兰迪 / 深色蓝图">🌓</button>
      <button class="tbtn" id="btn-reset-save" title="清空本地缓存，恢复初始示例">↺</button>
      <button class="tbtn" id="btn-export" title="导出 HTML / Markdown / Diff / JSON">↓ 导出</button>
    </div>
  </div>
</div>

<!-- Diagnostics Floating Panel -->
<aside id="diag-panel">
  <div class="diag-head">
    <strong style="font-size:13px;" id="diag-title-text">🔍 3D 结构与线索体检</strong>
    <div style="display:flex;align-items:center;gap:6px;">
      <span class="diag-score" id="diag-score">待核对</span>
      <button class="insp-close" id="btn-close-diag">✕</button>
    </div>
  </div>
  <div class="diag-body" id="diag-list"></div>
</aside>

<!-- FBI Live Reasoning Breadcrumb Trail -->
<div id="clue-trail"></div>

<!-- Presentation Walkthrough Bar -->
<div id="pres-bar">
  <button class="tbtn" id="btn-pres-prev">◀ 上一步</button>
  <div class="pres-info">
    <div class="pres-step-badge" id="pres-step-badge">第 1 / 6 步</div>
    <div class="pres-step-title" id="pres-step-title">全局鸟瞰</div>
    <div class="pres-step-sub" id="pres-step-sub">← / → 切换，Space 自动播放</div>
  </div>
  <button class="tbtn" id="btn-pres-play">▶ 自动</button>
  <button class="tbtn" id="btn-pres-next">下一步 ▶</button>
  <button class="insp-close" id="btn-pres-exit">✕</button>
</div>

<!-- Link Mode Banner (Clean Light Morandi Surface + Nameless Color Swatches) -->
<div id="mode-banner" style="flex-wrap:wrap;gap:8px;max-width:min(860px, 94vw);">
  <span id="mode-banner-text">线索连线：按住节点直线拖出直线、弧线拖出曲线（松手写注释）</span>
  <div id="link-banner-presets" style="display:flex;align-items:center;gap:6px;">
    <button type="button" class="mb-swatch" data-lkind="risk" data-lcol="#B8534B" style="background:#B8534B;" aria-label="选择颜色 #B8534B"></button>
    <button type="button" class="mb-swatch active" data-lkind="support" data-lcol="#6B8199" style="background:#6B8199;" aria-label="选择颜色 #6B8199"></button>
    <button type="button" class="mb-swatch" data-lkind="verified" data-lcol="#6F8F83" style="background:#6F8F83;" aria-label="选择颜色 #6F8F83"></button>
    <button type="button" class="mb-btn" id="btn-link-more-colors">
      <span id="link-active-dot" style="width:10px;height:10px;border-radius:50%;background:#6B8199;display:inline-block;"></span>更多颜色 ▾
    </button>
  </div>
  <button type="button" class="mb-btn" id="btn-cancel-mode">退出</button>
</div>

<!-- Inline On-Line Annotation, Shape & Color Editor Popover -->
<div id="link-popover" role="dialog" aria-label="编辑线索线注释与颜色">
  <div class="lp-head">
    <span id="lp-title">✍️ 线上注释与样式</span>
    <button type="button" class="insp-close" id="btn-close-lp">✕</button>
  </div>
  <input type="text" class="lp-input" id="lp-label-input" placeholder="输入线上注释（留空使用默认）..." />
  <div style="display:flex;align-items:center;justify-content:space-between;gap:6px;">
    <span style="font-size:10.5px;font-weight:700;color:var(--text-muted);">线条形态（也可直接拖动 3D 线条弯曲）</span>
    <div style="display:flex;gap:4px;">
      <button type="button" class="tbtn" id="btn-lp-straight" style="padding:2px 8px;font-size:11px;">直线</button>
      <button type="button" class="tbtn" id="btn-lp-curved" style="padding:2px 8px;font-size:11px;">曲线</button>
    </div>
  </div>
  <div id="lp-color-picker"></div>
  <div class="lp-foot">
    <button type="button" class="btn-danger" id="btn-lp-delete" style="padding:5px 9px;font-size:11px;">删除连线</button>
    <button type="button" class="btn-primary" id="btn-lp-save" style="padding:5px 12px;font-size:11px;">确定保存</button>
  </div>
</div>

<!-- Shared Word-Style Morandi Color Popover -->
<div id="color-popover" role="dialog" aria-label="莫兰迪色板选择器"></div>

<!-- Right Live Editor Inspector -->
<aside id="inspector">
  <div class="insp-head">
    <div class="insp-head-edit">
      <span id="insp-heading-prefix">编辑 · M1 /</span>
      <input type="text" id="ed-layer-id" class="insp-layer-id-input" title="点击编辑层级名称（如 L0 或其他）" aria-label="层级名称" />
    </div>
    <div style="display:flex;align-items:center;gap:4px;">
      <button type="button" class="insp-star-btn" id="btn-toggle-pin" title="标重点" aria-label="标重点">☆</button>
      <button type="button" class="insp-close" id="btn-close-insp">✕</button>
    </div>
  </div>
  <div class="insp-body">
    <div class="field">
      <label>节点标题</label>
      <input type="text" id="ed-title" />
    </div>
    <div class="field">
      <label>节点颜色</label>
      <div id="insp-color-picker"></div>
    </div>
    <div class="field">
      <label>说明</label>
      <input type="text" id="ed-summary" />
    </div>
    <div class="grid-2">
      <div class="field">
        <label>所属模型</label>
        <select id="ed-model"></select>
      </div>
      <div class="field">
        <label id="lbl-ed-layer">所属层级</label>
        <select id="ed-layer"></select>
      </div>
    </div>
    <div class="grid-2">
      <div class="field">
        <label>重要权重 <span id="ed-weight-val">4 / 5</span></label>
        <input type="range" id="ed-weight" min="1" max="5" step="1" />
      </div>
      <div class="field">
        <label id="lbl-ed-order">顺序</label>
        <input type="number" id="ed-order" min="1" max="1000" step="1" />
      </div>
    </div>
    <div class="grid-2">
      <div class="field">
        <label>状态标签</label>
        <input type="text" id="ed-status" />
      </div>
      <div class="field">
        <label id="lbl-ed-metric">截止</label>
        <input type="text" id="ed-metric" />
      </div>
    </div>
    <div class="field">
      <label>原文出处</label>
      <input type="text" id="ed-source" />
    </div>
    <div class="field">
      <label>证据类型</label>
      <select id="ed-source-kind">
        <option value="unverified">待核对</option>
        <option value="explicit">原文明示</option>
        <option value="inferred">推断</option>
      </select>
    </div>
    <div class="field">
      <label>要点</label>
      <textarea id="ed-points" placeholder="每行一条要点"></textarea>
    </div>

    <div class="rel-section">
      <div class="rel-head">
        <div class="rel-title">上游线索</div>
        <button type="button" class="insp-back-btn" id="btn-insp-back" title="返回上一个查看的节点">返回</button>
      </div>
      <div id="ed-upstream-list"></div>
    </div>
    <div class="rel-section">
      <div class="rel-title">下游影响</div>
      <div id="ed-downstream-list"></div>
    </div>
  </div>
  <div class="insp-foot">
    <button class="btn-danger" id="btn-delete-node">删除节点</button>
    <button class="btn-primary" id="btn-focus-node">居中拉近</button>
  </div>
</aside>

<!-- Bottom Control Dock -->
<div class="hud-bottom">
  <div class="dock-panel">
    <div id="layer-chips" style="display:flex;align-items:center;gap:5px;flex-wrap:wrap;"></div>
    <div class="ctrl-sep">
      <span>炸开</span>
      <input type="range" id="explode-slider" min="0.55" max="2.1" step="0.05" value="1.15" />
    </div>
    <div class="ctrl-sep">
      <button class="zoom-btn" id="btn-zoom-out" title="缩小 (-)">－</button>
      <button class="zoom-btn" id="btn-zoom-in" title="放大 (+)">＋</button>
      <button class="tbtn" id="btn-zoom-fit" style="padding:3px 7px;" title="全局适应 (0)">全景</button>
    </div>
  </div>
  <div class="hint-pill">
    <b>点顶部模型塔牌</b> 单独聚焦旋转 · <b>滚轮</b> 快速缩放 · <b>🔗 线索线</b> 支持跨模型拉红/蓝/绿/虚线 · <b>自动保存</b>
  </div>
</div>

<!-- Parallel Models Manager Modal -->
<div id="model-modal" class="modal-backdrop">
  <div class="modal-box" style="width:min(560px, 92vw);">
    <div style="display:flex;justify-content:space-between;align-items:center;">
      <strong style="font-size:15px;">🏛 管理并行 3D 模型（多主线独立可旋转塔楼）</strong>
      <button class="insp-close" id="btn-close-model-modal">✕</button>
    </div>
    <div style="font-size:11.5px;color:var(--text-muted);">
      每新增 1 个并行模型，空间中会并排立起 1 座独立 3D 阶梯模型（支持用 FBI 线索线跨模型联动；点击模型顶牌可单独围绕该塔旋转）。
    </div>
    <div class="layer-mgr-list" id="model-mgr-list"></div>
    <div class="modal-actions">
      <button class="btn-primary" id="btn-add-model-confirm">＋ 新增并行 3D 模型</button>
      <button class="tbtn" id="btn-done-model-modal">完成</button>
    </div>
  </div>
</div>

<!-- Add Layer Modal (Pure Add-Only) -->
<div id="layer-modal" class="modal-backdrop">
  <div class="modal-box" style="width:min(440px, 92vw);">
    <div style="display:flex;justify-content:space-between;align-items:center;">
      <strong style="font-size:15px;">新增 3D 空间层级</strong>
      <button class="insp-close" id="btn-close-layer-modal">✕</button>
    </div>
    <div class="grid-2">
      <div class="field">
        <label>层级代号</label>
        <input type="text" id="new-layer-id" placeholder="留空自动生成（如 L3）" />
      </div>
      <div class="field">
        <label>层级名称</label>
        <input type="text" id="new-layer-name" placeholder="输入层级名称（留空默认）" />
      </div>
    </div>
    <div class="field">
      <label>层级颜色</label>
      <div id="new-layer-color-picker"></div>
    </div>
    <div class="modal-actions">
      <button class="tbtn" id="btn-done-layer-modal">取消</button>
      <button class="btn-primary" id="btn-add-layer-confirm">＋ 确认新增</button>
    </div>
  </div>
</div>

<!-- Single Layer Editor Modal (Opened by clicking a bottom-left layer chip) -->
<div id="layer-edit-modal" class="modal-backdrop">
  <div class="modal-box" style="width:min(440px, 92vw);">
    <div style="display:flex;justify-content:space-between;align-items:center;">
      <strong style="font-size:15px;" id="lem-heading">编辑层级信息</strong>
      <button class="insp-close" id="btn-close-lem">✕</button>
    </div>
    <div class="grid-2">
      <div class="field">
        <label>层级代号</label>
        <input type="text" id="lem-id" placeholder="如 L0" />
      </div>
      <div class="field">
        <label>层级名称</label>
        <input type="text" id="lem-name" placeholder="层级名称" />
      </div>
    </div>
    <div class="field">
      <label>说明</label>
      <input type="text" id="lem-desc" placeholder="可选说明" />
    </div>
    <div class="field">
      <label>层级颜色</label>
      <div id="lem-color-picker"></div>
    </div>
    <div class="modal-actions">
      <div style="display:flex;gap:6px;">
        <button class="tbtn" id="btn-lem-vis">隐藏此层</button>
        <button class="btn-danger" id="btn-lem-delete">删除层级</button>
      </div>
      <button class="btn-primary" id="btn-lem-done">完成</button>
    </div>
  </div>
</div>

<!-- Timeline Axis Manager Modal (Per-Model + Custom Date Generator!) -->
<div id="timeline-modal" class="modal-backdrop">
  <div class="modal-box" style="width:min(540px, 92vw);">
    <div style="display:flex;justify-content:space-between;align-items:center;">
      <strong style="font-size:15px;" id="time-modal-title">📅 自定义横轴日期与阶段</strong>
      <button class="insp-close" id="btn-close-time-modal">✕</button>
    </div>
    <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;padding:9px 11px;border-radius:10px;background:var(--input-bg);border:1px solid var(--border);font-size:11.5px;">
      <span style="font-weight:700;color:var(--text);">快速生成日期：</span>
      <input type="date" id="tm-start-date" style="border:1px solid var(--border);background:var(--surface-solid);color:var(--text);border-radius:6px;padding:3px 7px;font-size:11.5px;" />
      <select id="tm-step-days" style="border:1px solid var(--border);background:var(--surface-solid);color:var(--text);border-radius:6px;padding:3px 7px;font-size:11.5px;">
        <option value="1">每天一格</option>
        <option value="3">每 3 天</option>
        <option value="7" selected>每周（7天）</option>
        <option value="14">每双周（14天）</option>
        <option value="30">每月（30天）</option>
      </select>
      <button class="btn-primary" id="btn-gen-dates" style="padding:4px 10px;font-size:11px;">生成日期轴</button>
    </div>
    <div class="layer-mgr-list" id="timeline-mgr-list"></div>
    <div class="modal-actions">
      <button class="btn-primary" id="btn-add-time-phase">＋ 新增时间阶段</button>
      <button class="tbtn" id="btn-done-time-modal">完成</button>
    </div>
  </div>
</div>

<!-- Export & Diff Modal -->
<div id="export-modal" class="modal-backdrop">
  <div class="modal-box">
    <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
      <strong style="font-size:15px;">导出结构与变更 Diff</strong>
      <div style="display:flex;gap:5px;">
        <button class="tbtn active" id="exp-tab-md">Markdown 大纲 (.md)</button>
        <button class="tbtn" id="exp-tab-diff">结构变更 Diff</button>
        <button class="tbtn" id="exp-tab-json">蓝图 (.json)</button>
      </div>
    </div>
    <pre id="export-preview"></pre>
    <div class="modal-actions">
      <button class="tbtn" id="btn-close-export">关闭</button>
      <div style="display:flex;gap:8px;">
        <button class="tbtn" id="btn-copy-export">📋 复制内容</button>
        <button class="btn-primary" id="btn-download-export">↓ 下载文件</button>
        <button class="tbtn" id="btn-download-html-snapshot">↓ 下载离线 HTML</button>
      </div>
    </div>
  </div>
</div>

<script id="morph-blueprint" type="application/json">{bp_json}</script>
{three_tag}
<script>
(function() {{
  const MORANDI = {morandi_json};
  const MORANDI_SWATCHES = [
    "#B8534B", "#6B8199", "#6F8F83", "#C49A45",
    "#8E7D95", "#B68B6B", "#B07D7E", "#6B8C91",
    "#9A9379", "#A6907C", "#788096", "#847E76",
  ];

  function renderMorandiPicker(container, opts) {{
    if (!container) return;
    const current = (opts.value || "").toUpperCase();
    container.innerHTML = "";
    const wrap = document.createElement("div");
    wrap.className = "morandi-picker";

    if (opts.allowInherit) {{
      const inhRow = document.createElement("div");
      inhRow.className = "mp-examples";
      const inhBtn = document.createElement("button");
      inhBtn.type = "button";
      inhBtn.className = "mp-example-chip" + (!current ? " active" : "");
      inhBtn.innerHTML = `<span class="dot" style="background:linear-gradient(135deg,#6B8199,#B68B6B);"></span>跟随层级`;
      inhBtn.addEventListener("click", ev => {{
        ev.stopPropagation();
        opts.onSelect("", null);
      }});
      inhRow.appendChild(inhBtn);
      wrap.appendChild(inhRow);
    }}

    const swLbl = document.createElement("div");
    swLbl.className = "mp-section-lbl";
    swLbl.textContent = "莫兰迪色板";
    wrap.appendChild(swLbl);

    const swRow = document.createElement("div");
    swRow.className = "mp-swatches";
    MORANDI_SWATCHES.forEach(hex => {{
      const b = document.createElement("button");
      b.type = "button";
      b.className = "mp-swatch" + (current === hex.toUpperCase() ? " active" : "");
      b.style.backgroundColor = hex;
      b.setAttribute("aria-label", hex);
      b.addEventListener("click", ev => {{
        ev.stopPropagation();
        opts.onSelect(hex, null);
      }});
      swRow.appendChild(b);
    }});

    const custWrap = document.createElement("label");
    custWrap.className = "mp-custom-wrap";
    custWrap.title = "自选颜色";
    custWrap.textContent = "+";
    const custInp = document.createElement("input");
    custInp.type = "color";
    custInp.value = current && current.startsWith("#") && current.length === 7 ? current : "#6B8199";
    custInp.addEventListener("input", ev => {{
      ev.stopPropagation();
      opts.onSelect(ev.target.value.toUpperCase(), null);
    }});
    custWrap.appendChild(custInp);
    swRow.appendChild(custWrap);
    wrap.appendChild(swRow);
    container.appendChild(wrap);
  }}

  const colorPopoverEl = document.getElementById("color-popover");
  function closeColorPopover() {{ colorPopoverEl.classList.remove("open"); }}
  function openColorPopover(anchorEl, opts) {{
    renderMorandiPicker(colorPopoverEl, {{
      ...opts,
      onSelect: (hex, kind) => {{
        opts.onSelect(hex, kind);
        closeColorPopover();
      }},
    }});
    const r = anchorEl.getBoundingClientRect();
    const left = Math.max(12, Math.min(window.innerWidth - 290, r.left));
    const top = Math.max(12, Math.min(window.innerHeight - 190, r.bottom + 6));
    colorPopoverEl.style.left = left + "px";
    colorPopoverEl.style.top = top + "px";
    colorPopoverEl.classList.add("open");
  }}
  window.addEventListener("pointerdown", e => {{
    if (colorPopoverEl.classList.contains("open") && !colorPopoverEl.contains(e.target)) closeColorPopover();
  }});

  let activeLinkKind = "support";
  let activeLinkColor = "#6B8199";
  let editingLinkRef = null;
  let newLayerColor = MORANDI[3] || "#8E7D95";
  let linkHitMeshes = [];
  let deckHitMeshes = [];

  function syncLinkBannerColorUI() {{
    document.querySelectorAll("#link-banner-presets .mb-swatch").forEach(btn => {{
      const col = (btn.dataset.lcol || "").toUpperCase();
      btn.classList.toggle("active", col === activeLinkColor.toUpperCase());
    }});
    const dot = document.getElementById("link-active-dot");
    if (dot) dot.style.backgroundColor = activeLinkColor;
    const p = document.getElementById("link-drag-path");
    const poly = document.getElementById("drag-arrow-poly");
    if (p) p.setAttribute("stroke", activeLinkColor);
    if (poly) poly.setAttribute("fill", activeLinkColor);
  }}
  const blueprintElement = document.getElementById("morph-blueprint");
  const INITIAL_BP = JSON.parse(blueprintElement.textContent);
  const DEFAULT_VIEW = document.body.dataset.startView;
  const STORAGE_KEY = "morphui_spatial_" + document.body.dataset.boardId;
  const initialHtml = "<!DOCTYPE html>" + document.documentElement.outerHTML;
  const isEmbedded = window.parent !== window;
  const sourceLabels = {{ explicit: "原文明示", inferred: "推断", unverified: "待核对" }};

  window.addEventListener("message", (event) => {{
    if (!isEmbedded || event.source !== window.parent || event.data?.type !== "morph:snapshot-request") return;
    window.parent.postMessage({{
      type: "morph:snapshot",
      requestId: event.data.requestId,
      blueprint: cloneState(),
      view: "3d",
    }}, event.origin === "null" ? "*" : event.origin);
  }});

  // ================= LOCALSTORAGE AUTO-SAVE =================
  function hashTitle(str) {{
    let h = 2166136261;
    for (let i = 0; i < str.length; i++) {{ h ^= str.charCodeAt(i); h = Math.imul(h, 16777619); }}
    return (h >>> 0).toString(36);
  }}
  const LEGACY_STORAGE_KEY = "morphui_spatial_v4_" + hashTitle(INITIAL_BP.title || "default");

  function loadInitialState() {{
    try {{
      let raw = localStorage.getItem(STORAGE_KEY);
      if (!raw) {{
        const legacy = localStorage.getItem(LEGACY_STORAGE_KEY);
        const old = legacy ? JSON.parse(legacy) : null;
        const originals = new Map(INITIAL_BP.nodes.map(n => [n.id, n.title]));
        const matches = old?.nodes?.filter(n => originals.get(n.id) === n.title).length || 0;
        if (matches >= Math.max(1, Math.min(2, originals.size))) {{
          localStorage.setItem(STORAGE_KEY, legacy);
          localStorage.removeItem(LEGACY_STORAGE_KEY);
          raw = legacy;
        }}
      }}
      if (raw) {{
        const parsed = JSON.parse(raw);
        if (parsed && Array.isArray(parsed.layers) && Array.isArray(parsed.nodes)) {{
          if (!Array.isArray(parsed.models) || !parsed.models.length) parsed.models = JSON.parse(JSON.stringify(INITIAL_BP.models));
          if (!parsed.title || !String(parsed.title).trim() || parsed.title === "测试自定义标题") {{
            parsed.title = INITIAL_BP.title;
          }}
          return parsed;
        }}
      }}
    }} catch (e) {{}}
    return JSON.parse(JSON.stringify(INITIAL_BP));
  }}

  let state = loadInitialState();
  let saveTimer = null;
  function persistState() {{
    const badge = document.getElementById("save-badge");
    if (isEmbedded) {{
      if (badge) badge.textContent = "预览中 · 可导出";
      return;
    }}
    if (badge) badge.textContent = "保存中…";
    clearTimeout(saveTimer);
    saveTimer = setTimeout(() => {{
      try {{
        localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
        if (badge) badge.textContent = "✓ 已自动保存";
      }} catch (e) {{
        if (badge) badge.textContent = "无法本地保存 · 请导出";
      }}
    }}, 220);
  }}

  function applyThemeClass() {{
    document.body.classList.remove("theme-dark", "theme-clueboard");
    if (state.theme === "dark") document.body.classList.add("theme-dark");
  }}
  applyThemeClass();

  let layerVisible = state.layers.map(() => true);
  let explodeFactor = 1.15;
  let focusedModelIdx = -1; // -1 = All parallel models, >=0 = locked onto specific tower!
  let selectedId = null;
  let linkMode = false;
  let linkSourceId = null;
  let diagMode = false;
  let onlyPinned = false;
  let linkDensity = "backbone"; // "backbone" (clean spine) | "all" | "selected"
  let presMode = false;
  let presSteps = [];
  let presIdx = 0;
  let presTimer = null;
  let presHighlightSet = null;
  let exportFormat = "md";
  if (isEmbedded) document.getElementById("save-badge").textContent = "预览中 · 可导出";

  // ================= ON-DEMAND GPU-LIGHT RENDER SCHEDULER =================
  let needsRender = true;
  let rafActive = false;
  function wakeRender() {{
    needsRender = true;
    if (!rafActive) {{
      rafActive = true;
      requestAnimationFrame(animate);
    }}
  }}

  // ================= UNDO / REDO HISTORY =================
  const historyStack = [];
  const redoStack = [];
  let lastEditTimer = null;
  function cloneState() {{ return JSON.parse(JSON.stringify(state)); }}
  function syncUndoRedoButtons() {{
    document.getElementById("btn-undo").disabled = historyStack.length === 0;
    document.getElementById("btn-redo").disabled = redoStack.length === 0;
  }}
  function pushHistory() {{
    historyStack.push(cloneState());
    if (historyStack.length > 40) historyStack.shift();
    redoStack.length = 0;
    syncUndoRedoButtons();
  }}
  function syncLayerVisLength() {{
    while (layerVisible.length < state.layers.length) layerVisible.push(true);
    if (layerVisible.length > state.layers.length) layerVisible = layerVisible.slice(0, state.layers.length);
  }}
  function undo() {{
    if (!historyStack.length) return;
    redoStack.push(cloneState());
    state = historyStack.pop();
    computeModelSlots();
    towerYaw = state.models.map(m => Number(m.yaw) || 0);
    towerDesiredYaw = towerYaw.slice();
    syncLayerVisLength();
    populateSelectors();
    buildLayerChips();
    if (selectedId && !state.nodes.some(n => n.id === selectedId)) {{ selectedId = null; closeInspector(); }}
    else if (selectedId) openInspector(selectedId);
    applyThemeClass();
    syncSceneTheme();
    syncModeUI();
    syncTitleUI();
    syncUndoRedoButtons();
    persistState();
    rebuildAll();
  }}
  function redo() {{
    if (!redoStack.length) return;
    historyStack.push(cloneState());
    state = redoStack.pop();
    computeModelSlots();
    towerYaw = state.models.map(m => Number(m.yaw) || 0);
    towerDesiredYaw = towerYaw.slice();
    syncLayerVisLength();
    populateSelectors();
    buildLayerChips();
    if (selectedId && !state.nodes.some(n => n.id === selectedId)) {{ selectedId = null; closeInspector(); }}
    else if (selectedId) openInspector(selectedId);
    applyThemeClass();
    syncSceneTheme();
    syncModeUI();
    syncTitleUI();
    syncUndoRedoButtons();
    persistState();
    rebuildAll();
  }}

  // ================= MULTI-MODEL PARALLEL TOWER LAYOUT =================
  let computedLayerZ = [];
  let modelCenterX = [];
  let modelCenterZ = [];
  let modelWidth = [];
  let currentColStep = 5.6;
  let activeTimelineModelIdx = 0;

  function getModelTimeline(mi) {{
    const m = state.models[mi];
    if (m && Array.isArray(m.timeline_labels) && m.timeline_labels.length) return m.timeline_labels;
    if (Array.isArray(state.timeline_labels) && state.timeline_labels.length) return state.timeline_labels;
    return ["第1周", "第2周", "第3周", "第4周"];
  }}

  function ensureModelTimeline(mi) {{
    const m = state.models[mi];
    if (!m) return [];
    const mNodes = state.nodes.filter(n => (n.model || 0) === mi);
    const maxOrd = Math.max(3, ...mNodes.map(n => Math.round(n.order || 1)));
    if (!Array.isArray(m.timeline_labels) || !m.timeline_labels.length) {{
      m.timeline_labels = getModelTimeline(mi).slice();
    }}
    while (m.timeline_labels.length < maxOrd) {{
      m.timeline_labels.push(`阶段 ${{m.timeline_labels.length + 1}}`);
    }}
    return m.timeline_labels;
  }}

  function ensureLayerRows() {{
    state.layers.forEach((lyr, li) => {{
      if (typeof lyr.row !== "number" || !Number.isFinite(lyr.row)) lyr.row = li;
      if (typeof lyr.row_order !== "number" || !Number.isFinite(lyr.row_order)) lyr.row_order = 0;
    }});
  }}

  function normalizeLayerRows() {{
    ensureLayerRows();
    const uniqueRows = Array.from(new Set(state.layers.map(l => l.row))).sort((a, b) => a - b);
    const rowMap = new Map(uniqueRows.map((r, idx) => [r, idx]));
    state.layers.forEach(l => {{ l.row = rowMap.get(l.row) || 0; }});
    // Normalize row_order within each row
    for (let r = 0; r < uniqueRows.length; r++) {{
      const inRow = state.layers
        .map((l, idx) => ({{ l, idx }}))
        .filter(x => x.l.row === r)
        .sort((a, b) => (a.l.row_order - b.l.row_order) || (a.idx - b.idx));
      inRow.forEach((x, orderIdx) => {{ x.l.row_order = orderIdx; }});
    }}
  }}
  normalizeLayerRows();

  function getTotalLayerRows() {{
    ensureLayerRows();
    if (!state.layers.length) return 1;
    return Math.max(1, ...state.layers.map(l => l.row + 1));
  }}

  function getOrderedLayerIndices() {{
    ensureLayerRows();
    return state.layers
      .map((l, idx) => ({{ l, idx }}))
      .sort((a, b) => (a.l.row - b.l.row) || (a.l.row_order - b.l.row_order) || (a.idx - b.idx))
      .map(x => x.idx);
  }}

  function getLayerSlotWidth(mi, li) {{
    const lNodes = state.nodes.filter(n => (n.model || 0) === mi && n.layer === li);
    if (!lNodes.length) return 11.0;
    const count = lNodes.length;
    const widths = lNodes.map(n => (count >= 6 ? 2.6 : 3.35) + n.weight * 0.40);
    const gap = count >= 6 ? 0.85 : 1.15;
    return Math.max(11.0, widths.reduce((a, b) => a + b, 0) + gap * Math.max(0, count - 1) + 4.0);
  }}

  function getLayerSlotOffsetX(mi, li) {{
    ensureLayerRows();
    const lyr = state.layers[li];
    if (!lyr) return 0;
    const siblings = state.layers
      .map((l, idx) => ({{ l, idx }}))
      .filter(x => x.l.row === lyr.row)
      .sort((a, b) => (a.l.row_order - b.l.row_order) || (a.idx - b.idx));
    if (siblings.length <= 1) return 0;
    const widths = siblings.map(s => getLayerSlotWidth(mi, s.idx));
    const slotGap = 3.2;
    const totalW = widths.reduce((a, b) => a + b, 0) + slotGap * (siblings.length - 1);
    let cursor = -totalW / 2;
    for (let i = 0; i < siblings.length; i++) {{
      const center = cursor + widths[i] / 2;
      if (siblings[i].idx === li) return Number(center.toFixed(2));
      cursor += widths[i] + slotGap;
    }}
    return 0;
  }}

  function computeDynamicLayerZ() {{
    ensureLayerRows();
    const totalRows = getTotalLayerRows();
    const isSchedule = state.workspace_mode === "schedule";
    const neededHalfDepth = [];
    for (let r = 0; r < totalRows; r++) {{
      let maxInSlot = 1;
      const rowLayers = state.layers.map((l, idx) => idx).filter(idx => state.layers[idx].row === r);
      rowLayers.forEach(li => {{
        for (let mi = 0; mi < state.models.length; mi++) {{
          const lNodes = state.nodes.filter(n => (n.model || 0) === mi && n.layer === li);
          if (!isSchedule) {{
            maxInSlot = Math.max(maxInSlot, Math.ceil(lNodes.length / 4));
          }} else {{
            const counts = {{}};
            lNodes.forEach(n => {{
              const s = Math.max(1, Math.round(n.order || 1));
              counts[s] = (counts[s] || 0) + 1;
              maxInSlot = Math.max(maxInSlot, counts[s]);
            }});
          }}
        }}
      }});
      const zRows = maxInSlot >= 4 ? Math.ceil(maxInSlot / 2) : maxInSlot;
      neededHalfDepth.push(Math.max(2.5, (zRows * 3.0) / 2 + 1.1));
    }}
    const gapZ = 2.4;
    const centers = [];
    let cursorZ = 0;
    for (let r = 0; r < totalRows; r++) {{
      if (r === 0) centers.push(0);
      else {{ cursorZ += neededHalfDepth[r - 1] + neededHalfDepth[r] + gapZ; centers.push(cursorZ); }}
    }}
    const midZ = centers.length ? (centers[0] + centers[centers.length - 1]) / 2 : 0;
    computedLayerZ = centers.map(z => Number((z - midZ).toFixed(2)));
  }}

  function getLayerOffset(mi, layerIdx) {{
    const lyr = state.layers[layerIdx];
    if (!lyr) return {{ x: 0, y: 0, z: 0 }};
    const key = String(mi || 0);
    if (lyr.model_offsets && lyr.model_offsets[key]) {{
      const o = lyr.model_offsets[key];
      return {{ x: Number(o.x) || 0, y: Number(o.y) || 0, z: Number(o.z) || 0 }};
    }}
    if ((mi || 0) === 0) {{
      return {{ x: Number(lyr.offset_x) || 0, y: Number(lyr.offset_y) || 0, z: Number(lyr.offset_z) || 0 }};
    }}
    return {{ x: 0, y: 0, z: 0 }};
  }}

  function setLayerOffset(mi, layerIdx, x, y, z) {{
    const lyr = state.layers[layerIdx];
    if (!lyr) return;
    if (!lyr.model_offsets || typeof lyr.model_offsets !== "object") lyr.model_offsets = {{}};
    lyr.model_offsets[String(mi || 0)] = {{ x, y, z }};
    if ((mi || 0) === 0) {{ lyr.offset_x = x; lyr.offset_y = y; lyr.offset_z = z; }}
  }}

  function layerY(layerIdx, modelIdx) {{
    ensureLayerRows();
    const totalRows = getTotalLayerRows();
    const lyr = state.layers[layerIdx];
    const row = lyr ? lyr.row : layerIdx;
    const baseStep = 6.2 * explodeFactor;
    const off = getLayerOffset(modelIdx || 0, layerIdx);
    return ((totalRows - 1) / 2 - row) * baseStep + off.y;
  }}

  function layerZOffset(layerIdx) {{
    ensureLayerRows();
    const row = state.layers[layerIdx] ? state.layers[layerIdx].row : layerIdx;
    if (!computedLayerZ.length || row >= computedLayerZ.length) computeDynamicLayerZ();
    return computedLayerZ[row] || 0;
  }}

  function computeModelSlots() {{
    const mCount = state.models.length;
    const isSchedule = state.workspace_mode === "schedule";
    modelWidth = [];
    for (let mi = 0; mi < mCount; mi++) {{
      const mNodes = state.nodes.filter(n => (n.model || 0) === mi);
      if (isSchedule) {{
        const orders = mNodes.map(n => Math.max(1, Math.round(n.order || 1)));
        const cols = Math.max(3, mCount === 1 ? Math.max(4, (state.timeline_labels || []).length, ...orders) : Math.max(2, ...orders));
        modelWidth.push(Math.max(14, (cols - 1) * currentColStep + 7));
      }} else {{
        let maxPerLayer = 1;
        for (let li = 0; li < state.layers.length; li++) {{
          maxPerLayer = Math.max(maxPerLayer, mNodes.filter(n => n.layer === li).length);
        }}
        modelWidth.push(Math.max(13, Math.min(34, maxPerLayer * 4.5 + 4)));
      }}
    }}
    const towerGap = 7.5;
    const totalW = modelWidth.reduce((a, b) => a + b, 0) + towerGap * Math.max(0, mCount - 1);
    let cursor = -totalW / 2;
    modelCenterX = [];
    modelCenterZ = [];
    for (let mi = 0; mi < mCount; mi++) {{
      const autoX = Number((cursor + modelWidth[mi] / 2).toFixed(2));
      cursor += modelWidth[mi] + towerGap;
      const m = state.models[mi];
      modelCenterX.push(typeof m.posX === "number" ? m.posX : autoX);
      modelCenterZ.push(typeof m.posZ === "number" ? m.posZ : 0);
    }}
  }}

  function autoLayout(forceAll) {{
    computeDynamicLayerZ();
    computeModelSlots();
    const layerCount = state.layers.length;
    const isSchedule = state.workspace_mode === "schedule";

    for (let mi = 0; mi < state.models.length; mi++) {{
      const baseX = modelCenterX[mi] || 0;
      const mNodes = state.nodes.filter(n => (n.model || 0) === mi);
      const mTimeline = getModelTimeline(mi);

      if (isSchedule || state.models[mi].show_axis) {{
        const orders = mNodes.map(n => Math.max(1, Math.round(n.order || 1)));
        const maxOrder = Math.max(mTimeline.length, ...orders);
        const colStep = state.models.length > 1 ? 5.2 : currentColStep;
        const totalSpan = (maxOrder - 1) * colStep;
        for (let li = 0; li < layerCount; li++) {{
          const lNodes = mNodes.filter(n => n.layer === li).sort((a, b) => (a.order - b.order) || (b.weight - a.weight));
          const zBase = layerZOffset(li);
          const buckets = {{}};
          lNodes.forEach(n => {{ const s = Math.max(1, Math.round(n.order || 1)); (buckets[s] = buckets[s] || []).push(n); }});
          Object.keys(buckets).forEach(k => {{
            const slot = Number(k), grp = buckets[k];
            const slotX = baseX - totalSpan / 2 + (slot - 1) * colStep;
            const useTwo = grp.length >= 4;
            const cols = useTwo ? 2 : 1, rows = Math.ceil(grp.length / cols);
            grp.forEach((n, gi) => {{
              const dx = useTwo ? ((gi % 2 === 0) ? -2.0 : 2.0) : 0;
              const dz = rows > 1 ? (Math.floor(gi / cols) - (rows - 1) / 2) * 3.05 : 0;
              if (forceAll || typeof n.x !== "number" || typeof n.z !== "number") {{
                n.x = Number((slotX + dx).toFixed(2));
                n.z = Number((zBase + dz).toFixed(2));
              }}
            }});
          }});
        }}
      }} else {{
        for (let li = 0; li < layerCount; li++) {{
          const lNodes = mNodes.filter(n => n.layer === li).sort((a, b) => (a.order - b.order) || (b.weight - a.weight));
          const count = lNodes.length;
          if (!count) continue;
          const zBase = layerZOffset(li);
          const slotOffX = getLayerSlotOffsetX(mi, li);
          const widths = lNodes.map(n => (count >= 6 ? 2.6 : 3.35) + n.weight * 0.40);
          const gap = count >= 6 ? 0.85 : 1.15;
          const totalW = widths.reduce((a, b) => a + b, 0) + gap * Math.max(0, count - 1);
          let cursor = baseX + slotOffX - totalW / 2;
          lNodes.forEach((n, idx) => {{
            const cx = cursor + widths[idx] / 2;
            cursor += widths[idx] + gap;
            let dz = 0;
            if (count >= 6) dz = (idx % 2 === 0 ? -2.1 : 2.1);
            else if (count >= 3) dz = (idx % 2 === 0 ? -0.85 : 0.95);
            if (forceAll || typeof n.x !== "number" || typeof n.z !== "number") {{
              n.x = Number(cx.toFixed(2));
              n.z = Number((zBase + dz).toFixed(2));
            }}
          }});
        }}
      }}
    }}
  }}
  autoLayout(false);

  // ================= THREE.JS SCENE (GPU-LIGHT) =================
  const canvas = document.getElementById("gl-canvas");
  let renderer = null;
  function startRenderer() {{
    if (renderer) return true;
    try {{
      renderer = new THREE.WebGLRenderer({{ canvas, antialias: true, alpha: false, powerPreference: "default" }});
      renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.5));
      renderer.setSize(window.innerWidth, window.innerHeight);
      return true;
    }} catch (error) {{
      renderer = null;
      return false;
    }}
  }}
  startRenderer();

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(40, window.innerWidth / window.innerHeight, 0.1, 1000);
  scene.add(new THREE.AmbientLight(0xfaf8f4, 0.92));
  const dirLight = new THREE.DirectionalLight(0xfffcf5, 0.56);
  dirLight.position.set(22, 34, 24);
  scene.add(dirLight);

  function syncSceneTheme() {{
    const isDark = state.theme === "dark";
    const isClue = state.theme === "clueboard";
    const bgHex = isDark ? 0x1c2024 : (isClue ? 0xe8dfd1 : 0xf2efe9);
    scene.background = new THREE.Color(bgHex);
    scene.fog = new THREE.Fog(bgHex, 160, 520);
  }}
  syncSceneTheme();

  const deckGroup = new THREE.Group();
  const anchorGroup = new THREE.Group();
  const linkGroup = new THREE.Group();
  scene.add(deckGroup);
  scene.add(anchorGroup);
  scene.add(linkGroup);

  // Per-model independent Y-rotation state (each tower spins on its own axis!)
  let towerYaw = state.models.map(m => Number(m.yaw || 0));
  let towerDesiredYaw = towerYaw.slice();
  let towerDeckGroups = [];
  let towerAnchorGroups = [];

  function syncTowerYawArrays() {{
    while (towerYaw.length < state.models.length) {{
      const idx = towerYaw.length;
      const y = Number((state.models[idx] && state.models[idx].yaw) || 0);
      towerYaw.push(y);
      towerDesiredYaw.push(y);
    }}
    if (towerYaw.length > state.models.length) {{
      towerYaw = towerYaw.slice(0, state.models.length);
      towerDesiredYaw = towerDesiredYaw.slice(0, state.models.length);
    }}
  }}

  function getNodeWorldPos(n, yOffset) {{
    const mi = n.model || 0;
    const cx = modelCenterX[mi] || 0;
    const cz = modelCenterZ[mi] || 0;
    const yaw = towerYaw[mi] || 0;
    const off = getLayerOffset(mi, n.layer);
    const lx = (n.x || cx) + off.x - cx;
    const lz = (n.z || 0) + off.z;
    const c = Math.cos(yaw), s = Math.sin(yaw);
    return new THREE.Vector3(
      cx + lx * c + lz * s,
      layerY(n.layer, mi) + (yOffset || 0),
      cz - lx * s + lz * c
    );
  }}

  function getTowerLocalToWorld(mi, localX, worldY, localZ) {{
    const cx = modelCenterX[mi] || 0;
    const cz = modelCenterZ[mi] || 0;
    const yaw = towerYaw[mi] || 0;
    const c = Math.cos(yaw), s = Math.sin(yaw);
    return new THREE.Vector3(cx + localX * c + localZ * s, worldY, cz - localX * s + localZ * c);
  }}

  function worldToNodeLocal(mi, worldX, worldZ) {{
    const cx = modelCenterX[mi] || 0;
    const cz = modelCenterZ[mi] || 0;
    const yaw = towerYaw[mi] || 0;
    const dx = worldX - cx;
    const dz = worldZ - cz;
    const c = Math.cos(-yaw), s = Math.sin(-yaw);
    return {{
      x: cx + dx * c + dz * s,
      z: -dx * s + dz * c,
    }};
  }}

  // Shared reusable lightweight geometries (zero per-frame GC!)
  const sharedPinGeo = new THREE.SphereGeometry(0.18, 10, 10);
  const sharedConeSmall = new THREE.ConeGeometry(0.19, 0.54, 10);
  const sharedConeLarge = new THREE.ConeGeometry(0.28, 0.78, 10);
  const UP_VEC = new THREE.Vector3(0, 1, 0);

  function computeTowerLayerBounds(mi, li) {{
    const lNodes = state.nodes.filter(n => (n.model || 0) === mi && n.layer === li);
    const off = getLayerOffset(mi, li);
    const zCenter = layerZOffset(li) + off.z;
    const xCenter = (modelCenterX[mi] || 0) + getLayerSlotOffsetX(mi, li) + off.x;
    if (!lNodes.length) {{
      return {{ cx: xCenter, cz: zCenter, w: 11, d: 4.8, minX: xCenter - 5.5, maxX: xCenter + 5.5, minZ: zCenter - 2.4, maxZ: zCenter + 2.4 }};
    }}
    let minX = Infinity, maxX = -Infinity, minZ = Infinity, maxZ = -Infinity;
    lNodes.forEach(n => {{
      const nx = (n.x || (modelCenterX[mi] || 0)) + off.x;
      const nz = (n.z || layerZOffset(li)) + off.z;
      minX = Math.min(minX, nx - 2.9);
      maxX = Math.max(maxX, nx + 2.9);
      minZ = Math.min(minZ, nz - 2.1);
      maxZ = Math.max(maxZ, nz + 2.1);
    }});
    const cx = (minX + maxX) / 2, cz = (minZ + maxZ) / 2;
    const w = Math.max(9.5, maxX - minX), d = Math.max(4.6, maxZ - minZ);
    return {{ cx, cz, w, d, minX: cx - w / 2, maxX: cx + w / 2, minZ: cz - d / 2, maxZ: cz + d / 2 }};
  }}

  function computeBoundsForScope(modelIdx) {{
    let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity, minZ = Infinity, maxZ = -Infinity;
    let found = false;
    const mIndices = modelIdx >= 0 ? [modelIdx] : state.models.map((_, i) => i);
    mIndices.forEach(mi => {{
      state.layers.forEach((_, li) => {{
        if (!layerVisible[li]) return;
        found = true;
        const b = computeTowerLayerBounds(mi, li);
        const y = layerY(li);
        minX = Math.min(minX, b.minX); maxX = Math.max(maxX, b.maxX);
        minY = Math.min(minY, y - 0.3); maxY = Math.max(maxY, y + 2.2);
        minZ = Math.min(minZ, b.minZ); maxZ = Math.max(maxZ, b.maxZ);
      }});
    }});
    if (!found) return {{ cx: 0, cy: 0, cz: 0, w: 20, h: 12, d: 12, minX: -10, maxX: 10, maxZ: 6, minY: -6 }};
    if (state.workspace_mode === "schedule") {{ maxZ += 3.0; minY -= 1.5; }}
    return {{ cx: (minX + maxX) / 2, cy: (minY + maxY) / 2, cz: (minZ + maxZ) / 2, w: maxX - minX, h: maxY - minY, d: maxZ - minZ, minX, maxX, maxZ, minY }};
  }}

  function getModelCenterVec(modelIdx) {{
    const visNodes = state.nodes.filter(n => layerVisible[n.layer] && (modelIdx < 0 || (n.model || 0) === modelIdx));
    if (!visNodes.length) {{
      const g = computeBoundsForScope(modelIdx);
      return new THREE.Vector3(g.cx, g.cy, g.cz);
    }}
    let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity, minZ = Infinity, maxZ = -Infinity;
    visNodes.forEach(n => {{
      const y = layerY(n.layer) + 0.65 + n.weight * 0.14;
      minX = Math.min(minX, n.x); maxX = Math.max(maxX, n.x);
      minY = Math.min(minY, y); maxY = Math.max(maxY, y);
      minZ = Math.min(minZ, n.z); maxZ = Math.max(maxZ, n.z);
    }});
    return new THREE.Vector3((minX + maxX) / 2, (minY + maxY) / 2, (minZ + maxZ) / 2);
  }}

  function computeFitRadius(viewName, modelIdx) {{
    const g = computeBoundsForScope(modelIdx);
    const spanY = Math.max(10, g.h + 5.5);
    const spanX = (viewName === "side") ? g.d + 6 : g.w + 5.5;
    const spanV = (viewName === "top") ? g.d + 6.5 : spanY;
    const vFovRad = (camera.fov * Math.PI) / 180;
    const aspect = Math.max(0.55, window.innerWidth / Math.max(1, window.innerHeight));
    const hFovRad = 2 * Math.atan(Math.tan(vFovRad / 2) * aspect);
    const distH = (spanX / 2) / Math.tan(hFovRad / 2);
    const distV = (spanV / 2) / Math.tan(vFovRad / 2);
    return Math.max(24, Math.min(280, Math.max(distH, distV) * 1.24));
  }}

  const initCenter = getModelCenterVec(-1);
  const initFit = computeFitRadius("iso", -1);
  const camState = {{
    target: initCenter.clone(),
    desiredTarget: initCenter.clone(),
    radius: initFit,
    desiredRadius: initFit,
    theta: 0.28,
    desiredTheta: 0.28,
    phi: 1.06,
    desiredPhi: 1.06,
  }};

  function setCameraView(viewName, modelIdx) {{
    if (typeof modelIdx === "number") focusedModelIdx = modelIdx;
    document.querySelectorAll("#view-group .tbtn").forEach(b => b.classList.toggle("active", b.dataset.view === viewName));
    camState.desiredTarget.copy(getModelCenterVec(focusedModelIdx));
    const fitR = computeFitRadius(viewName, focusedModelIdx);
    if (viewName === "iso") {{ camState.desiredTheta = 0.28; camState.desiredPhi = 1.06; camState.desiredRadius = fitR; }}
    else if (viewName === "front") {{ camState.desiredTheta = 0.0; camState.desiredPhi = 1.50; camState.desiredRadius = fitR; }}
    else if (viewName === "top") {{ camState.desiredTheta = 0.0; camState.desiredPhi = 0.14; camState.desiredRadius = fitR * 1.05; }}
    else if (viewName === "side") {{ camState.desiredTheta = Math.PI / 2; camState.desiredPhi = 1.38; camState.desiredRadius = fitR; }}
    rebuildOverlayDOM();
    wakeRender();
  }}

  const zoomPlane = new THREE.Plane();
  const zoomDir = new THREE.Vector3();
  const zoomHit = new THREE.Vector3();

  function zoomByFactor(factor, clientX, clientY) {{
    const oldR = camState.desiredRadius;
    const maxR = Math.max(180, computeFitRadius("iso", -1) * 2.6);
    const newR = Math.max(9, Math.min(maxR, oldR * factor));
    const ratio = newR / Math.max(0.001, oldR);
    camState.desiredRadius = newR;

    // Exact 3D Zoom-to-Cursor: keep the 3D point under the mouse locked to the same pixel!
    if (typeof clientX === "number" && typeof clientY === "number" && Math.abs(1 - ratio) > 0.0001) {{
      const ndc = new THREE.Vector2(
        (clientX / window.innerWidth) * 2 - 1,
        -(clientY / window.innerHeight) * 2 + 1
      );
      raycaster.setFromCamera(ndc, camera);
      camera.getWorldDirection(zoomDir);
      zoomPlane.setFromNormalAndCoplanarPoint(zoomDir, camState.desiredTarget);
      if (raycaster.ray.intersectPlane(zoomPlane, zoomHit)) {{
        // Clamp shift slightly so extreme edge scrolls stay stable
        const shift = zoomHit.sub(camState.desiredTarget).multiplyScalar(1 - ratio);
        camState.desiredTarget.add(shift);
      }}
    }}
    wakeRender();
  }}

  // ================= DIAGNOSTICS & LINEAGE =================
  function runDiagnostics() {{
    const maxLayer = Math.max(0, state.layers.length - 1);
    const isSchedule = state.workspace_mode === "schedule";
    const findings = [], diagFlags = Object.create(null);
    state.nodes.forEach(n => {{
      const ins = state.links.filter(l => l.to === n.id);
      const outs = state.links.filter(l => l.from === n.id);
      const riskOuts = outs.filter(l => l.kind === "risk");
      const supportCount = ins.filter(l => l.kind === "support" || l.kind === "verified").length;
      if (ins.length === 0 && outs.length === 0) {{
        diagFlags[n.id] = "orphan";
        findings.push({{ type: "orphan", nodeId: n.id, badge: "🟠 孤岛线索", title: n.title, detail: "未连入任何主干或跨模型线索，建议连线或精简。" }});
      }} else if (!isSchedule && n.layer < maxLayer && n.weight >= 3 && supportCount <= 1) {{
        diagFlags[n.id] = "weak";
        findings.push({{ type: "weak", nodeId: n.id, badge: "🔴 支撑连线较少", title: n.title, detail: `图中连到 ${{supportCount}} 条上游支撑，请回原文核对。` }});
      }} else if (outs.length >= 3 || riskOuts.length >= 2) {{
        diagFlags[n.id] = "hub";
        findings.push({{ type: "hub", nodeId: n.id, badge: "🟣 关键枢纽", title: n.title, detail: `撬动 ${{outs.length}} 个下游节点，属于全局核心杠杆。` }});
      }}
    }});
    const bad = findings.filter(f => f.type === "weak" || f.type === "orphan").length;
    return {{ bad, findings, diagFlags }};
  }}

  function renderDiagnosticsPanel() {{
    const panel = document.getElementById("diag-panel");
    if (!diagMode) {{ panel.classList.remove("open"); return; }}
    panel.style.top = Math.round(document.getElementById("brand-pill").getBoundingClientRect().bottom + 10) + "px";
    const res = runDiagnostics();
    document.getElementById("diag-score").textContent = `${{res.bad}} 处待核对`;
    const listEl = document.getElementById("diag-list");
    listEl.innerHTML = "";
    if (!res.findings.length) {{
      listEl.innerHTML = `<div style="font-size:12px;color:var(--downstream);padding:8px;">当前规则未发现需核对的连线。</div>`;
    }} else {{
      res.findings.forEach(f => {{
        const div = document.createElement("div");
        div.className = "diag-item";
        div.innerHTML = '<div class="dt"><span></span><span></span></div><div class="dd"></div>';
        div.querySelector(".dt").children[0].textContent = f.title;
        div.querySelector(".dt").children[1].textContent = f.badge;
        div.querySelector(".dd").textContent = f.detail;
        div.addEventListener("click", () => focusAndSelect(f.nodeId, true));
        listEl.appendChild(div);
      }});
    }}
    panel.classList.add("open");
  }}

  function getLineage(nodeId) {{
    const upstream = new Set(), downstream = new Set();
    if (!nodeId) return {{ upstream, downstream }};
    state.links.forEach(lk => {{
      if (lk.to === nodeId && lk.from !== nodeId) upstream.add(lk.from);
      if (lk.from === nodeId && lk.to !== nodeId) downstream.add(lk.to);
    }});
    return {{ upstream, downstream }};
  }}

  // ================= FBI LIVE REASONING BREADCRUMB TRAIL =================
  function renderClueTrail() {{
    const bar = document.getElementById("clue-trail");
    if (!selectedId || presMode) {{ bar.classList.remove("open"); return; }}
    const cur = state.nodes.find(n => n.id === selectedId);
    if (!cur) {{ bar.classList.remove("open"); return; }}
    const directUps = state.links.filter(l => l.to === selectedId);
    const directDowns = state.links.filter(l => l.from === selectedId);
    if (!directUps.length && !directDowns.length) {{ bar.classList.remove("open"); return; }}

    bar.innerHTML = `<span style="font-weight:800;color:var(--warn);">🧵 推理脉络</span>`;
    if (directUps.length) {{
      const lk = directUps[0];
      const src = state.nodes.find(n => n.id === lk.from);
      if (src) {{
        const sp = document.createElement("span"); sp.className = "trail-node"; sp.textContent = src.title;
        sp.addEventListener("click", () => focusAndSelect(src.id, false));
        const ar = document.createElement("span"); ar.className = "trail-arrow"; ar.textContent = `—[${{lk.label}}]→`;
        bar.append(sp, ar);
      }}
    }}
    const curEl = document.createElement("span"); curEl.className = "trail-node cur"; curEl.textContent = cur.title;
    bar.appendChild(curEl);
    if (directDowns.length) {{
      const lk = directDowns[0];
      const dst = state.nodes.find(n => n.id === lk.to);
      if (dst) {{
        const ar = document.createElement("span"); ar.className = "trail-arrow"; ar.textContent = `—[${{lk.label}}]→`;
        const sp = document.createElement("span"); sp.className = "trail-node"; sp.textContent = dst.title;
        sp.addEventListener("click", () => focusAndSelect(dst.id, false));
        bar.append(ar, sp);
      }}
    }}
    bar.classList.add("open");
  }}

  // ================= 3D GEOMETRY (MULTI-TOWER + FBI CLUE THREADS + PUSHPINS) =================
  function clearGroup(grp) {{
    while (grp.children.length) {{
      const obj = grp.children[0];
      grp.remove(obj);
      if (obj.isGroup) {{
        clearGroup(obj);
        continue;
      }}
      if (obj.geometry && obj.geometry !== sharedPinGeo && obj.geometry !== sharedConeSmall && obj.geometry !== sharedConeLarge) {{
        obj.geometry.dispose();
      }}
      if (obj.material) {{
        if (Array.isArray(obj.material)) obj.material.forEach(m => m.dispose());
        else obj.material.dispose();
      }}
    }}
  }}

  let deckAnchorsForLabels = [];
  let towerAnchorsForLabels = [];
  let linkMidpointsForLabels = [];
  let timelineTickAnchors = [];

  function clueHex(kind, isDark, isClue) {{
    if (kind === "risk") return isDark ? 0xd47168 : (isClue ? 0xb83b33 : 0xb8534b);
    if (kind === "verified") return isDark ? 0x88ae9e : 0x558270;
    if (kind === "hypothesis") return isDark ? 0xd6b060 : 0xc49a45;
    return isDark ? 0x8aa8c2 : 0x5c7c99; // support (blue)
  }}

  const sharedHitMat = new THREE.MeshBasicMaterial({{ transparent: true, opacity: 0.0, depthWrite: false }});

  function computeBackboneSet(nodeMap) {{
    ensureLayerRows();
    const backbone = new Set();
    // Group candidate links by their deeper-row (child) endpoint to pick 1 primary parent spine per node
    const byChild = new Map();
    state.links.forEach(lk => {{
      const a = nodeMap[lk.from], b = nodeMap[lk.to];
      if (!a || !b) return;
      if (lk.user_annotated) {{ backbone.add(lk); return; }}
      const ra = state.layers[a.layer] ? state.layers[a.layer].row : a.layer;
      const rb = state.layers[b.layer] ? state.layers[b.layer].row : b.layer;
      if (ra === rb) {{
        // Keep L0 top-level narrative flow in backbone
        if (ra === 0) backbone.add(lk);
        return;
      }}
      const child = ra > rb ? a : b;
      const parent = ra > rb ? b : a;
      const rowGap = Math.abs(ra - rb);
      const dx = Math.abs((a.x || 0) - (b.x || 0));
      const score = (rowGap === 1 ? 1000 : (200 - rowGap * 60)) + (parent.weight || 3) * 18 - dx * 2.2 + (lk.kind === "verified" ? 12 : 0);
      const list = byChild.get(child.id) || [];
      list.push({{ lk, score }});
      byChild.set(child.id, list);
    }});
    byChild.forEach(list => {{
      list.sort((x, y) => y.score - x.score);
      if (list.length) backbone.add(list[0].lk);
    }});
    return backbone;
  }}

  function buildArchitecturalCurve(lk, idx, a, b, p1, p2, baseMid, crossModel) {{
    const cmode = lk.curve_mode || "auto";
    if (cmode === "straight") {{
      return new THREE.LineCurve3(p1, p2);
    }}
    if (cmode === "curved") {{
      const bx = Number(lk.bend_x) || 0, by = Number(lk.bend_y) || 0, bz = Number(lk.bend_z) || 0;
      const hasBend = Math.hypot(bx, by, bz) > 0.05;
      const mid = baseMid.clone();
      if (hasBend) {{ mid.x += bx; mid.y += by; mid.z += bz; }}
      else {{ mid.y += crossModel ? 2.2 : 1.5; mid.z += crossModel ? 1.8 : 1.1; }}
      return new THREE.CatmullRomCurve3([p1, mid, p2]);
    }}
    if (crossModel) {{
      const c1 = new THREE.Vector3(p1.x, p1.y + 2.4, p1.z + 1.6);
      const c2 = new THREE.Vector3(p2.x, p2.y + 2.4, p2.z + 1.6);
      return new THREE.CubicBezierCurve3(p1, c1, c2, p2);
    }}
    const ra = state.layers[a.layer] ? state.layers[a.layer].row : a.layer;
    const rb = state.layers[b.layer] ? state.layers[b.layer].row : b.layer;
    const rowGap = Math.abs(ra - rb);
    if (rowGap === 0) {{
      // Same-layer clean low arch parallel to deck
      const liftY = 1.15;
      const zLane = (idx % 2 === 0 ? 0.55 : -0.55);
      const c1 = new THREE.Vector3(p1.x + (p2.x - p1.x) * 0.30, p1.y + liftY, p1.z + zLane);
      const c2 = new THREE.Vector3(p1.x + (p2.x - p1.x) * 0.70, p2.y + liftY, p2.z + zLane);
      return new THREE.CubicBezierCurve3(p1, c1, c2, p2);
    }}
    if (rowGap === 1) {{
      // Adjacent-layer architectural S-curve with smooth hub convergence (Edge Bundling!)
      const dy = p2.y - p1.y;
      const c1 = new THREE.Vector3(
        p1.x + (p2.x - p1.x) * 0.16,
        p1.y + dy * 0.48,
        p1.z + (p2.z - p1.z) * 0.20
      );
      const c2 = new THREE.Vector3(
        p2.x - (p2.x - p1.x) * 0.08,
        p1.y + dy * 0.72,
        p2.z - (p2.z - p1.z) * 0.12
      );
      return new THREE.CubicBezierCurve3(p1, c1, c2, p2);
    }}
    // Skip-layer long jump (e.g. L3 -> L0): gracefully route around the outer side so it never slices through middle decks!
    const mi = a.model || 0;
    const cxModel = modelCenterX[mi] || 0;
    const sideSign = ((p1.x + p2.x) * 0.5 - cxModel) >= 0 ? 1 : -1;
    const outerOffset = sideSign * (4.2 + rowGap * 1.1);
    const dy = p2.y - p1.y;
    const c1 = new THREE.Vector3(p1.x + outerOffset * 0.75, p1.y + dy * 0.32, p1.z + 1.4);
    const c2 = new THREE.Vector3(p2.x + outerOffset * 0.65, p1.y + dy * 0.70, p2.z + 1.4);
    return new THREE.CubicBezierCurve3(p1, c1, c2, p2);
  }}

  function rebuildLinksOnly() {{
    clearGroup(linkGroup);
    linkMidpointsForLabels = [];
    linkHitMeshes = [];

    const isDark = state.theme === "dark";
    const isClue = state.theme === "clueboard";
    const lineage = getLineage(selectedId);
    const nodeMap = {{}};
    state.nodes.forEach(n => {{ nodeMap[n.id] = n; }});
    const backboneSet = computeBackboneSet(nodeMap);

    state.links.forEach((lk, idx) => {{
      const a = nodeMap[lk.from], b = nodeMap[lk.to];
      if (!a || !b || !layerVisible[a.layer] || !layerVisible[b.layer]) return;

      const p1 = getNodeWorldPos(a, 0.34);
      const p2 = getNodeWorldPos(b, 0.34);
      const baseMid = new THREE.Vector3().addVectors(p1, p2).multiplyScalar(0.5);
      const crossModel = (a.model || 0) !== (b.model || 0);
      const cmode = lk.curve_mode || "auto";
      const curve = buildArchitecturalCurve(lk, idx, a, b, p1, p2, baseMid, crossModel);

      const isDirectUp = selectedId && lk.to === selectedId;
      const isDirectDown = selectedId && lk.from === selectedId;
      const isPresLink = presHighlightSet && presHighlightSet.has(lk.from) && presHighlightSet.has(lk.to);
      const isPinnedLink = onlyPinned && (a.pinned || b.pinned);
      const isHighlighted = isPresLink || isPinnedLink || isDirectUp || isDirectDown;
      const isBackbone = backboneSet.has(lk);
      const isDim = (presHighlightSet && !isPresLink) || (!presHighlightSet && onlyPinned && !isPinnedLink) || (!presHighlightSet && !onlyPinned && selectedId && !isHighlighted);

      // Progressive Disclosure: in "selected" mode hide non-highlighted; in "backbone" mode whisper secondary cross-links!
      if (linkDensity === "selected" && !isHighlighted && !lk.user_annotated) return;
      const isWhisper = !isHighlighted && !isDim && linkDensity === "backbone" && !isBackbone && !crossModel;

      const customHex = (lk.color && /^#[0-9a-fA-F]{{6}}$/.test(lk.color)) ? parseInt(lk.color.slice(1), 16) : null;
      const colHex = customHex !== null ? customHex : clueHex(lk.kind, isDark, isClue);
      const opacity = isDim ? 0.08 : (isHighlighted ? 0.96 : (isWhisper ? 0.10 : (isBackbone || crossModel ? 0.84 : 0.42)));

      if (lk.kind === "hypothesis") {{
        const pts = curve.getPoints(28);
        const dLine = new THREE.Line(
          new THREE.BufferGeometry().setFromPoints(pts),
          new THREE.LineDashedMaterial({{ color: colHex, dashSize: 0.65, gapSize: 0.35, transparent: true, opacity }})
        );
        dLine.computeLineDistances();
        linkGroup.add(dLine);
      }} else {{
        const tubeR = isHighlighted ? 0.080 : (isWhisper ? 0.018 : (isBackbone || crossModel ? 0.056 : 0.030));
        linkGroup.add(new THREE.Mesh(
          new THREE.TubeGeometry(curve, cmode === "straight" ? 4 : 24, tubeR, 6, false),
          new THREE.MeshBasicMaterial({{ color: colHex, transparent: true, opacity }})
        ));
      }}

      // Invisible wider hit-tube so EVERY visible 3D line can be clicked to annotate or dragged to bend!
      const hitTube = new THREE.Mesh(
        new THREE.TubeGeometry(curve, cmode === "straight" ? 4 : 14, 0.26, 5, false),
        sharedHitMat
      );
      hitTube.userData = {{ linkRef: lk, baseMid: baseMid.clone() }};
      linkGroup.add(hitTube);
      linkHitMeshes.push(hitTube);

      if (!isWhisper) {{
        const arrowT = crossModel ? 0.56 : 0.58;
        const cone = new THREE.Mesh(
          isHighlighted || crossModel ? sharedConeLarge : sharedConeSmall,
          new THREE.MeshBasicMaterial({{ color: colHex, transparent: true, opacity: isDim ? 0.10 : 0.96 }})
        );
        cone.position.copy(curve.getPoint(arrowT));
        cone.quaternion.setFromUnitVectors(UP_VEC, curve.getTangent(arrowT).normalize());
        linkGroup.add(cone);
      }}

      if ((isHighlighted || crossModel || lk.user_annotated || (isBackbone && !isDim)) && lk.label) {{
        linkMidpointsForLabels.push({{
          pos: curve.getPoint(0.46),
          label: lk.label,
          color: "#" + new THREE.Color(colHex).getHexString(),
          linkRef: lk,
        }});
      }}
    }});
  }}

  function rebuild3DGeometry() {{
    computeModelSlots();
    syncTowerYawArrays();
    clearGroup(deckGroup);
    clearGroup(anchorGroup);
    clearGroup(linkGroup);
    towerDeckGroups = [];
    towerAnchorGroups = [];
    deckAnchorsForLabels = [];
    deckHitMeshes = [];
    towerAnchorsForLabels = [];
    linkMidpointsForLabels = [];
    timelineTickAnchors = [];

    const isDark = state.theme === "dark";
    const isClue = state.theme === "clueboard";
    const isSchedule = state.workspace_mode === "schedule";
    const lineage = getLineage(selectedId);
    const diagInfo = diagMode ? runDiagnostics() : {{ diagFlags: {{}} }};

    state.models.forEach((mod, mi) => {{
      const cxModel = modelCenterX[mi] || 0;
      const czModel = modelCenterZ[mi] || 0;
      const tDeck = new THREE.Group();
      tDeck.position.set(cxModel, 0, czModel);
      tDeck.rotation.y = towerYaw[mi] || 0;
      deckGroup.add(tDeck);
      towerDeckGroups.push(tDeck);

      const tAnchor = new THREE.Group();
      tAnchor.position.set(cxModel, 0, czModel);
      tAnchor.rotation.y = towerYaw[mi] || 0;
      anchorGroup.add(tAnchor);
      towerAnchorGroups.push(tAnchor);

      const topY = layerY(0, mi);
      const topB = computeTowerLayerBounds(mi, 0);
      towerAnchorsForLabels.push({{
        modelIdx: mi,
        model: mod,
        localX: 0,
        worldY: topY + 2.85,
        localZ: topB.minZ - 0.35,
      }});

      let bottomMaxZ = 4.0;
      let bottomMinY = layerY(state.layers.length - 1, mi);
      state.layers.forEach((lyr, li) => {{
        if (!layerVisible[li]) return;
        const y = layerY(li, mi);
        const b = computeTowerLayerBounds(mi, li);
        bottomMaxZ = Math.max(bottomMaxZ, b.maxZ);
        bottomMinY = Math.min(bottomMinY, y);
        const col = new THREE.Color(state.models.length > 1 ? mod.color : (lyr.color || MORANDI[li % MORANDI.length]));

        const slabGeo = new THREE.BoxGeometry(b.w, 0.14, b.d);
        const slab = new THREE.Mesh(
          slabGeo,
          new THREE.MeshLambertMaterial({{
            color: isDark ? 0x2a3037 : (isClue ? 0xf7f1e5 : 0xfaf8f4),
            transparent: true,
            opacity: isDark ? 0.45 : 0.68,
            depthWrite: false,
          }})
        );
        slab.position.set(b.cx - cxModel, y - 0.09, b.cz);
        slab.userData = {{ layerIdx: li, modelIdx: mi }};
        tDeck.add(slab);
        deckHitMeshes.push(slab);

        const frame = new THREE.LineSegments(
          new THREE.EdgesGeometry(slabGeo),
          new THREE.LineBasicMaterial({{ color: col, transparent: true, opacity: isDark ? 0.72 : 0.62 }})
        );
        frame.position.copy(slab.position);
        tDeck.add(frame);

        const gridColor = isDark ? 0x3b424a : (isClue ? 0xd2c4af : 0xd6cfc5);
        const step = 2.6;
        const pts = [];
        for (let x = b.minX - cxModel; x <= b.maxX - cxModel + 0.01; x += step) pts.push(new THREE.Vector3(x, y - 0.01, b.minZ), new THREE.Vector3(x, y - 0.01, b.maxZ));
        for (let z = b.minZ; z <= b.maxZ + 0.01; z += step) pts.push(new THREE.Vector3(b.minX - cxModel, y - 0.01, z), new THREE.Vector3(b.maxX - cxModel, y - 0.01, z));
        tDeck.add(new THREE.LineSegments(
          new THREE.BufferGeometry().setFromPoints(pts),
          new THREE.LineBasicMaterial({{ color: gridColor, transparent: true, opacity: isDark ? 0.25 : 0.40 }})
        ));

        if (mi === 0) {{
          deckAnchorsForLabels.push({{
            layerIdx: li,
            layer: lyr,
            modelIdx: 0,
            localX: b.minX - cxModel + 0.35,
            worldY: y + 0.08,
            localZ: b.maxZ + 0.55,
          }});
        }}
      }});

      // Per-Tower Independent Schedule Axis (decoupled from layer drag; freely addable, movable & stretchable!)
      if (isSchedule || mod.show_axis) {{
        const mTimeline = getModelTimeline(mi);
        const mNodes = state.nodes.filter(n => (n.model || 0) === mi);
        const maxOrder = Math.max(mTimeline.length, ...mNodes.map(n => Math.round(n.order || 1)));
        const axScale = Math.max(0.45, Math.min(3.5, Number(mod.axis_scale) || 1.0));
        const axOffX = Number(mod.axis_off_x) || 0;
        const axOffY = Number(mod.axis_off_y) || 0;
        const axOffZ = Number(mod.axis_off_z) || 0;
        const colStep = (state.models.length > 1 ? 5.2 : currentColStep) * axScale;
        const totalSpan = Math.max(8 * axScale, (maxOrder - 1) * colStep);
        const totalRows = getTotalLayerRows();
        const baseAxisY = -((totalRows - 1) / 2) * 6.2 * explodeFactor - 0.85;
        const baseAxisZ = (computedLayerZ.length ? computedLayerZ[computedLayerZ.length - 1] : 0) + 4.4;
        const axisY = baseAxisY + axOffY;
        const axisZ = baseAxisZ + axOffZ;
        const axisCol = new THREE.Color(state.models.length > 1 ? mod.color : (isDark ? "#8ca3b8" : "#6b8199"));

        tDeck.add(new THREE.Line(
          new THREE.BufferGeometry().setFromPoints([
            new THREE.Vector3(axOffX - totalSpan / 2 - 1.6, axisY, axisZ),
            new THREE.Vector3(axOffX + totalSpan / 2 + 2.0, axisY, axisZ),
          ]),
          new THREE.LineBasicMaterial({{ color: axisCol, transparent: true, opacity: 0.78 }})
        ));
        const tip = new THREE.Mesh(sharedConeLarge, new THREE.MeshBasicMaterial({{ color: axisCol }}));
        tip.position.set(axOffX + totalSpan / 2 + 2.1, axisY, axisZ);
        tip.rotation.z = -Math.PI / 2;
        tDeck.add(tip);

        timelineTickAnchors.push({{ modelIdx: mi, idx: -2, localX: axOffX - totalSpan / 2 - 2.6, worldY: axisY - 0.42, localZ: axisZ + 0.35, label: "✥ 移轴", isMoveAxis: true }});
        for (let i = 1; i <= maxOrder; i++) {{
          const tx = axOffX - totalSpan / 2 + (i - 1) * colStep;
          const lbl = mTimeline[i - 1] || `阶段 ${{i}}`;
          tDeck.add(new THREE.Line(
            new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(tx, axisY - 0.22, axisZ), new THREE.Vector3(tx, axisY + 0.22, axisZ)]),
            new THREE.LineBasicMaterial({{ color: axisCol }})
          ));
          timelineTickAnchors.push({{ modelIdx: mi, idx: i - 1, localX: tx, worldY: axisY - 0.42, localZ: axisZ + 0.35, label: lbl, isAdd: false }});
        }}
        timelineTickAnchors.push({{ modelIdx: mi, idx: -1, localX: axOffX + totalSpan / 2 + 3.0, worldY: axisY - 0.42, localZ: axisZ + 0.35, label: "＋ 日期", isAdd: true }});
        timelineTickAnchors.push({{ modelIdx: mi, idx: -3, localX: axOffX + totalSpan / 2 + 5.6, worldY: axisY - 0.42, localZ: axisZ + 0.35, label: "↔ 拉长", isStretchAxis: true }});
      }}
    }});

    // 2. 3D Node Plinths & FBI Pushpin Heads (attached inside each tower's rotatable group!)
    state.nodes.forEach(n => {{
      if (!layerVisible[n.layer]) return;
      const mi = n.model || 0;
      const cxModel = modelCenterX[mi] || 0;
      const targetGrp = towerAnchorGroups[mi] || anchorGroup;
      const lyr = state.layers[n.layer] || {{ color: MORANDI[0] }};
      const baseCol = new THREE.Color(n.color || lyr.color || MORANDI[n.layer % MORANDI.length]);
      const y = layerY(n.layer, mi);

      const isSel = n.id === selectedId;
      const isUp = lineage.upstream.has(n.id);
      const isDown = lineage.downstream.has(n.id);
      const isPinned = Boolean(n.pinned);
      const inPres = presHighlightSet ? presHighlightSet.has(n.id) : false;
      const isDim = presHighlightSet ? !inPres : (onlyPinned ? (!isPinned && !isSel) : (selectedId && !isSel && !isUp && !isDown));
      const dFlag = diagInfo.diagFlags[n.id];

      const padW = 1.0 + n.weight * 0.28 + (isPinned ? 0.22 : 0);
      const padD = 0.65 + n.weight * 0.13 + (isPinned ? 0.10 : 0);
      const padH = 0.15 + n.weight * 0.04 + (isPinned ? 0.07 : 0);

      let accentCol = baseCol;
      if (dFlag === "weak") accentCol = new THREE.Color(0xb8534b);
      else if (dFlag === "orphan") accentCol = new THREE.Color(0xc49a45);
      else if (dFlag === "hub") accentCol = new THREE.Color(0x856f8f);
      else if (isPinned) accentCol = new THREE.Color(0xc49a45);
      else if (isSel) accentCol = new THREE.Color(0x6b8199);

      const pad = new THREE.Mesh(
        new THREE.BoxGeometry(padW, padH, padD),
        new THREE.MeshLambertMaterial({{ color: accentCol, transparent: true, opacity: isDim ? 0.16 : 0.88 }})
      );
      const offNode = getLayerOffset(mi, n.layer);
      const offXNode = offNode.x;
      const offZNode = offNode.z;
      pad.position.set(n.x + offXNode - cxModel, y + padH / 2, n.z + offZNode);
      targetGrp.add(pad);

      const pinColor = isPinned ? 0xc49a45 : (isClue ? 0xb83b33 : accentCol);
      const pin = new THREE.Mesh(
        sharedPinGeo,
        new THREE.MeshBasicMaterial({{ color: pinColor, transparent: true, opacity: isDim ? 0.2 : 0.96 }})
      );
      pin.position.set(n.x + offXNode - cxModel, y + padH + 0.18, n.z + offZNode);
      targetGrp.add(pin);

      if (isPinned || dFlag) {{
        const ringGeo = new THREE.RingGeometry(padW * 0.58, padW * 0.78, 28);
        ringGeo.rotateX(-Math.PI / 2);
        const ringColor = isPinned ? new THREE.Color(0xc49a45) : accentCol;
        const ring = new THREE.Mesh(
          ringGeo,
          new THREE.MeshBasicMaterial({{ color: ringColor, side: THREE.DoubleSide, transparent: true, opacity: 0.78 }})
        );
        ring.position.set(n.x + offXNode - cxModel, y + 0.04, n.z + offZNode);
        targetGrp.add(ring);
      }}
    }});

    // 3. Links (computed in live world coordinates so cross-tower clue arrows follow every tower spin!)
    rebuildLinksOnly();
    wakeRender();
  }}

  // ================= HTML OVERLAY CARDS & LABELS =================
  const overlayStage = document.getElementById("overlay-stage");
  const cardEls = new Map();
  const layerTagEls = new Map();
  const towerTagEls = new Map();
  let linkTagEls = [];
  let timeTickEls = [];

  function statusClass(s) {{
    const t = String(s || "");
    if (/风险|阻塞|痛点|梗阻|紧急|逾期|卡点/.test(t)) return "risk";
    if (/核心|定锚|北极星|主干|最高|进行中/.test(t)) return "core";
    if (/验证|完成|确立|达标|已交付/.test(t)) return "done";
    return "";
  }}

  function rebuildOverlayDOM() {{
    overlayStage.innerHTML = "";
    cardEls.clear();
    layerTagEls.clear();
    towerTagEls.clear();
    linkTagEls = [];
    timeTickEls = [];

    const isSchedule = state.workspace_mode === "schedule";
    const lineage = getLineage(selectedId);
    const diagInfo = diagMode ? runDiagnostics() : {{ diagFlags: {{}} }};

    // Parallel Model Tower Headers + Independent Per-Tower 360° Spin Handle!
    towerAnchorsForLabels.forEach(item => {{
      if (state.models.length <= 1) return; // keep single-model header minimal
      const mi = item.modelIdx;
      const el = document.createElement("div");
      el.className = "tower-plate-tag" + (focusedModelIdx === mi ? " focused" : "");

      const focusBtn = document.createElement("button");
      focusBtn.type = "button";
      focusBtn.className = "tower-focus-btn";
      focusBtn.innerHTML = '<span class="dot"></span><span></span>';
      focusBtn.firstElementChild.style.backgroundColor = item.model.color;
      focusBtn.lastElementChild.textContent = `${{item.model.id}} · ${{item.model.name}}`;
      focusBtn.title = focusedModelIdx === mi ? "点击返回全部并行模型全景" : "点击聚焦该模型塔";
      focusBtn.addEventListener("click", () => {{
        if (focusedModelIdx === mi) setCameraView("iso", -1);
        else setCameraView("iso", mi);
      }});

      const spinHandle = document.createElement("button");
      spinHandle.type = "button";
      spinHandle.className = "tower-spin-handle";
      const deg = ((Math.round((towerDesiredYaw[mi] || 0) * 180 / Math.PI) % 360) + 360) % 360;
      spinHandle.textContent = deg ? `⟳ ${{deg}}°` : "⟳ 旋转";
      spinHandle.title = "左右拖动即可单独 360° 旋转此模型（其他模型保持不动）；双击归零";

      let spinDownX = 0, spinStartYaw = 0, isSpinning = false;
      spinHandle.addEventListener("pointerdown", e => {{
        e.stopPropagation();
        spinDownX = e.clientX;
        spinStartYaw = towerDesiredYaw[mi] || 0;
        isSpinning = true;
        spinHandle.classList.add("spinning");
        spinHandle.setPointerCapture(e.pointerId);
        const onMove = ev => {{
          if (!isSpinning) return;
          const dx = ev.clientX - spinDownX;
          towerDesiredYaw[mi] = spinStartYaw + dx * 0.012;
          state.models[mi].yaw = Number(towerDesiredYaw[mi].toFixed(3));
          const curDeg = ((Math.round((towerDesiredYaw[mi] || 0) * 180 / Math.PI) % 360) + 360) % 360;
          spinHandle.textContent = curDeg ? `⟳ ${{curDeg}}°` : "⟳ 旋转";
          wakeRender();
        }};
        const onUp = () => {{
          isSpinning = false;
          spinHandle.classList.remove("spinning");
          spinHandle.removeEventListener("pointermove", onMove);
          spinHandle.removeEventListener("pointerup", onUp);
          persistState();
        }};
        spinHandle.addEventListener("pointermove", onMove);
        spinHandle.addEventListener("pointerup", onUp);
      }});
      spinHandle.addEventListener("dblclick", e => {{
        e.stopPropagation();
        towerDesiredYaw[mi] = 0;
        state.models[mi].yaw = 0;
        spinHandle.textContent = "⟳ 旋转";
        persistState();
        wakeRender();
      }});

      const moveHandle = document.createElement("button");
      moveHandle.type = "button";
      moveHandle.className = "tower-move-handle";
      moveHandle.textContent = "✥ 移动";
      moveHandle.title = "按住自由拖动整座 3D 模型塔在空间中任意部署位置";
      moveHandle.addEventListener("pointerdown", e => {{
        if (e.button !== 0) return;
        e.stopPropagation();
        e.preventDefault();
        pushHistory();
        const startX = e.clientX, startY = e.clientY;
        const startPosX = modelCenterX[mi] || 0;
        const startPosZ = modelCenterZ[mi] || 0;
        const anchorW = new THREE.Vector3(startPosX, layerY(0, mi), startPosZ);
        const distToTower = Math.max(8, camera.position.distanceTo(anchorW));
        const unitsPerPx = (2 * distToTower * Math.tan((camera.fov * Math.PI) / 360)) / Math.max(1, window.innerHeight);
        const camForward = new THREE.Vector3();
        camera.getWorldDirection(camForward);
        const camRight = camForward.clone().cross(camera.up).normalize();
        const camFwdXZ = new THREE.Vector3(camForward.x, 0, camForward.z);
        if (camFwdXZ.lengthSq() > 1e-4) camFwdXZ.normalize();
        else camFwdXZ.set(0, 0, -1);

        const startNodeCoords = state.nodes
          .filter(n => (n.model || 0) === mi)
          .map(n => ({{ n, dx: (typeof n.x === "number" ? n.x : startPosX) - startPosX }}));
        moveHandle.classList.add("moving");
        moveHandle.setPointerCapture(e.pointerId);

        const onMove = ev => {{
          const dxPx = ev.clientX - startX;
          const dyPx = ev.clientY - startY;
          const worldDx = (camRight.x * dxPx + camFwdXZ.x * (-dyPx)) * unitsPerPx;
          const worldDz = (camRight.z * dxPx + camFwdXZ.z * (-dyPx)) * unitsPerPx;
          const nextX = Number(Math.max(-220, Math.min(220, startPosX + worldDx)).toFixed(2));
          const nextZ = Number(Math.max(-220, Math.min(220, startPosZ + worldDz)).toFixed(2));
          modelCenterX[mi] = nextX;
          modelCenterZ[mi] = nextZ;
          state.models[mi].posX = nextX;
          state.models[mi].posZ = nextZ;
          startNodeCoords.forEach(item => {{ item.n.x = Number((nextX + item.dx).toFixed(2)); }});
          if (towerDeckGroups[mi]) towerDeckGroups[mi].position.set(nextX, 0, nextZ);
          if (towerAnchorGroups[mi]) towerAnchorGroups[mi].position.set(nextX, 0, nextZ);
          rebuildLinksOnly();
          linkTagEls.forEach((lt, idx) => {{ if (linkMidpointsForLabels[idx]) lt.pos = linkMidpointsForLabels[idx].pos; }});
          wakeRender();
        }};
        const onUp = () => {{
          moveHandle.classList.remove("moving");
          moveHandle.removeEventListener("pointermove", onMove);
          moveHandle.removeEventListener("pointerup", onUp);
          moveHandle.removeEventListener("pointercancel", onUp);
          persistState();
          rebuildAll();
        }};
        moveHandle.addEventListener("pointermove", onMove);
        moveHandle.addEventListener("pointerup", onUp);
        moveHandle.addEventListener("pointercancel", onUp);
      }});

      const axisToggleBtn = document.createElement("button");
      axisToggleBtn.type = "button";
      axisToggleBtn.className = "tower-move-handle" + (item.model.show_axis ? " moving" : "");
      axisToggleBtn.textContent = item.model.show_axis ? "📅 计划线" : "📅 +计划线";
      axisToggleBtn.title = item.model.show_axis ? "点击隐藏当前模型的底部计划线" : "为当前模型添加一条可自由移动与拉长的 3D 计划线";
      axisToggleBtn.addEventListener("pointerdown", e => e.stopPropagation());
      axisToggleBtn.addEventListener("click", e => {{
        e.stopPropagation();
        pushHistory();
        const mod = state.models[mi];
        mod.show_axis = !mod.show_axis;
        if (mod.show_axis && (!Array.isArray(mod.timeline_labels) || !mod.timeline_labels.length)) {{
          mod.timeline_labels = ["阶段 1", "阶段 2", "阶段 3", "阶段 4"];
        }}
        persistState();
        rebuildAll();
      }});

      el.append(focusBtn, moveHandle, spinHandle, axisToggleBtn);
      if (Math.abs(towerDesiredYaw[mi] || 0) > 0.02) {{
        const rst = document.createElement("button");
        rst.type = "button";
        rst.className = "tower-spin-reset";
        rst.textContent = "↺";
        rst.title = "角度归零";
        rst.addEventListener("click", e => {{
          e.stopPropagation();
          towerDesiredYaw[mi] = 0;
          state.models[mi].yaw = 0;
          persistState();
          rebuildOverlayDOM();
          wakeRender();
        }});
        el.appendChild(rst);
      }}

      overlayStage.appendChild(el);
      towerTagEls.set(mi, el);
    }});

    // Layer Plate Tags
    state.layers.forEach((lyr, li) => {{
      if (!layerVisible[li]) return;
      const el = document.createElement("div");
      el.className = "layer-plate-tag";
      el.innerHTML = '<span class="dot"></span><span></span>';
      el.firstElementChild.style.backgroundColor = lyr.color;
      el.lastElementChild.textContent = `${{lyr.id}} · ${{lyr.name}}`;
      el.addEventListener("click", () => {{
        camState.desiredTarget.set(getModelCenterVec(focusedModelIdx).x, layerY(li), layerZOffset(li));
        camState.desiredRadius = Math.min(camState.desiredRadius, 32);
        wakeRender();
      }});
      overlayStage.appendChild(el);
      layerTagEls.set(li, el);
    }});

    // Timeline Ticks + Free Move Axis + Stretch Axis Handles!
    timelineTickAnchors.forEach(item => {{
      const el = document.createElement("button");
      el.type = "button";
      const mi = item.modelIdx || 0;
      if (item.isMoveAxis) {{
        el.className = "time-tick-tag move-axis-tick";
        el.textContent = item.label;
        el.title = "按住自由拖动这条计划线在 3D 空间任意位置";
        el.addEventListener("pointerdown", e => {{
          e.stopPropagation();
          const mod = state.models[mi];
          if (!mod) return;
          const anchorW = getTowerLocalToWorld(mi, item.localX, item.worldY, item.localZ);
          const startHit = screenToCameraPlane(e.clientX, e.clientY, anchorW);
          if (!startHit) return;
          pushHistory();
          const sOx = Number(mod.axis_off_x) || 0;
          const sOy = Number(mod.axis_off_y) || 0;
          const sOz = Number(mod.axis_off_z) || 0;
          el.setPointerCapture(e.pointerId);
          const onMove = ev => {{
            const curHit = screenToCameraPlane(ev.clientX, ev.clientY, anchorW);
            if (!curHit) return;
            const wdx = curHit.x - startHit.x, wdy = curHit.y - startHit.y, wdz = curHit.z - startHit.z;
            const yaw = towerYaw[mi] || 0;
            const c = Math.cos(-yaw), s = Math.sin(-yaw);
            const ldx = wdx * c + wdz * s;
            const ldz = -wdx * s + wdz * c;
            mod.axis_off_x = Number(Math.max(-90, Math.min(90, sOx + ldx)).toFixed(2));
            mod.axis_off_y = Number(Math.max(-45, Math.min(45, sOy + wdy)).toFixed(2));
            mod.axis_off_z = Number(Math.max(-90, Math.min(90, sOz + ldz)).toFixed(2));
            rebuild3DGeometry();
            timeTickEls.forEach((te, ti) => {{ if (timelineTickAnchors[ti]) te.item = timelineTickAnchors[ti]; }});
            wakeRender();
          }};
          const onUp = () => {{
            el.removeEventListener("pointermove", onMove);
            el.removeEventListener("pointerup", onUp);
            persistState(); rebuildAll();
          }};
          el.addEventListener("pointermove", onMove);
          el.addEventListener("pointerup", onUp);
        }});
      }} else if (item.isStretchAxis) {{
        el.className = "time-tick-tag stretch-axis-tick";
        el.textContent = item.label;
        el.title = "按住左右拖动，自由拉长或缩短这条计划线";
        el.addEventListener("pointerdown", e => {{
          e.stopPropagation();
          const mod = state.models[mi];
          if (!mod) return;
          pushHistory();
          const startX = e.clientX;
          const startScale = Math.max(0.45, Math.min(3.5, Number(mod.axis_scale) || 1.0));
          el.setPointerCapture(e.pointerId);
          const onMove = ev => {{
            const dx = ev.clientX - startX;
            mod.axis_scale = Number(Math.max(0.45, Math.min(3.5, startScale + dx * 0.0055)).toFixed(2));
            rebuild3DGeometry();
            timeTickEls.forEach((te, ti) => {{ if (timelineTickAnchors[ti]) te.item = timelineTickAnchors[ti]; }});
            wakeRender();
          }};
          const onUp = () => {{
            el.removeEventListener("pointermove", onMove);
            el.removeEventListener("pointerup", onUp);
            persistState(); rebuildAll();
          }};
          el.addEventListener("pointermove", onMove);
          el.addEventListener("pointerup", onUp);
        }});
      }} else {{
        el.className = "time-tick-tag" + (item.isAdd ? " add-tick" : "");
        el.textContent = item.isAdd ? item.label : `${{item.label}} ✎`;
        el.title = item.isAdd ? "为当前模型新增一个日期/阶段" : "点击自定义日期或修改阶段名称";
        el.addEventListener("click", e => {{
          e.stopPropagation();
          activeTimelineModelIdx = mi;
          if (item.isAdd) addTimelinePhase(activeTimelineModelIdx);
          else openTimelineManager(activeTimelineModelIdx, item.idx);
        }});
      }}
      overlayStage.appendChild(el);
      timeTickEls.push({{ el, item }});
    }});

    // Link Labels (clickable to edit on-line annotation & Morandi color!)
    linkMidpointsForLabels.forEach(item => {{
      const el = document.createElement("div");
      el.className = "link-label-tag";
      el.style.borderColor = item.color;
      el.style.color = item.color;
      el.textContent = item.label;
      el.title = "点击编辑线上注释或更换莫兰迪颜色";
      el.addEventListener("pointerdown", ev => ev.stopPropagation());
      el.addEventListener("click", ev => {{
        ev.stopPropagation();
        if (item.linkRef) openLinkPopover(item.linkRef, ev.clientX, ev.clientY);
      }});
      overlayStage.appendChild(el);
      linkTagEls.push({{ el, pos: item.pos, linkRef: item.linkRef }});
    }});

    // Spatial Node Cards
    state.nodes.forEach(n => {{
      if (!layerVisible[n.layer]) return;
      const lyr = state.layers[n.layer] || {{ color: MORANDI[0], id: "L0" }};
      const el = document.createElement("div");
      el.className = `node-card w-${{n.weight}}`;
      el.dataset.nodeId = n.id;
      el.style.setProperty("--node-color", n.color || lyr.color || MORANDI[0]);

      const isSel = n.id === selectedId;
      const isUp = lineage.upstream.has(n.id);
      const isDown = lineage.downstream.has(n.id);
      const isPinned = Boolean(n.pinned);
      const inPres = presHighlightSet ? presHighlightSet.has(n.id) : false;
      const dFlag = diagInfo.diagFlags[n.id];

      if (inPres) el.classList.add("pres-focus");
      if (isPinned) el.classList.add("pinned");
      if (isSel) el.classList.add("selected");
      else if (isUp) el.classList.add("rel-upstream");
      else if (isDown) el.classList.add("rel-downstream");
      if (presHighlightSet && !inPres) el.classList.add("dimmed");
      else if (!presHighlightSet && onlyPinned && !isPinned && !isSel) el.classList.add("dimmed");
      else if (!presHighlightSet && !onlyPinned && selectedId && !isSel && !isUp && !isDown) el.classList.add("dimmed");
      if (linkMode && linkSourceId === n.id) el.classList.add("link-source");
      if (dFlag) el.classList.add(`diag-${{dFlag}}`);

      const inCount = state.links.filter(l => l.to === n.id).length;
      const outCount = state.links.filter(l => l.from === n.id).length;
      const dotsHtml = [1, 2, 3, 4, 5].map(i => `<span class="${{i <= n.weight ? 'on' : ''}}"></span>`).join("");

      let diagBadgeHtml = "";
      if (dFlag === "weak") diagBadgeHtml = `<div class="card-diag-pill weak">🔴 支撑连线较少</div>`;
      else if (dFlag === "orphan") diagBadgeHtml = `<div class="card-diag-pill orphan">🟠 孤岛线索</div>`;
      else if (dFlag === "hub") diagBadgeHtml = `<div class="card-diag-pill hub">🟣 关键枢纽</div>`;

      const slotIdx = Math.max(0, Math.round(n.order || 1) - 1);
      const mTl = getModelTimeline(n.model || 0);
      const ordLabel = (isSchedule || (state.models[n.model || 0] && state.models[n.model || 0].show_axis))
        ? `${{lyr.id}} · ${{mTl[slotIdx] || ('T' + (slotIdx + 1))}}`
        : `${{lyr.id}} · #${{String(Math.round(n.order)).padStart(2, '0')}}`;
      const badgeVal = n.metric || n.due || "";

      el.innerHTML = `
        <div class="card-pin"></div>
        <div class="card-top">
          <span class="card-ord"></span>
          <div style="display:flex;align-items:center;gap:3px;">
            <span class="card-status ${{statusClass(n.status)}}"></span>
            <button type="button" class="card-star-btn ${{isPinned ? 'on' : ''}}" title="星标重点高亮">${{isPinned ? '★' : '☆'}}</button>
          </div>
        </div>
        <div class="card-title"></div>
        <div class="card-summary"></div>
        ${{badgeVal ? `<div class="card-metric"></div>` : ""}}
        ${{n.source_ref ? `<div class="card-source">📄 <span></span></div>` : ""}}
        ${{diagBadgeHtml}}
        <div class="card-foot">
          <div class="card-weight-dots">${{dotsHtml}}</div>
          <div class="card-link-count">${{inCount ? '←' + inCount : ''}} ${{outCount ? '→' + outCount : ''}}</div>
        </div>
      `;
      el.querySelector(".card-ord").textContent = ordLabel;
      el.querySelector(".card-status").textContent = n.status || "节点";
      el.querySelector(".card-title").textContent = n.title;
      el.querySelector(".card-summary").textContent = n.summary;
      if (badgeVal) el.querySelector(".card-metric").textContent = badgeVal;
      if (n.source_ref) el.querySelector(".card-source span").textContent = n.source_ref;

      const starBtn = el.querySelector(".card-star-btn");
      starBtn.addEventListener("pointerdown", ev => ev.stopPropagation());
      starBtn.addEventListener("click", ev => {{
        ev.stopPropagation();
        pushHistory(); n.pinned = !n.pinned;
        if (selectedId === n.id) syncInspectorPinButton(n);
        persistState(); rebuildAll();
      }});

      attachCardDragAndClick(el, n);
      overlayStage.appendChild(el);
      cardEls.set(n.id, el);
    }});

    updateHUDStats();
    renderDiagnosticsPanel();
    renderClueTrail();
    wakeRender();
  }}

  // ================= DIRECT 3D CARD DRAGGING =================
  const raycaster = new THREE.Raycaster();
  const dragPlane = new THREE.Plane(new THREE.Vector3(0, 1, 0), 0);
  const hitPoint = new THREE.Vector3();

  function screenToFloor(clientX, clientY, planeY) {{
    const ndc = new THREE.Vector2((clientX / window.innerWidth) * 2 - 1, -(clientY / window.innerHeight) * 2 + 1);
    raycaster.setFromCamera(ndc, camera);
    dragPlane.constant = -planeY;
    return raycaster.ray.intersectPlane(dragPlane, hitPoint) ? hitPoint.clone() : null;
  }}

  const linkDragSvg = document.getElementById("link-drag-svg");
  const linkDragPath = document.getElementById("link-drag-path");
  const linkPopoverEl = document.getElementById("link-popover");
  const lpLabelInput = document.getElementById("lp-label-input");
  const lpColorPickerEl = document.getElementById("lp-color-picker");

  function closeLinkPopover() {{
    linkPopoverEl.classList.remove("open");
    editingLinkRef = null;
  }}

  function syncLinkShapeButtons(lk) {{
    const isStraight = lk && lk.curve_mode === "straight";
    document.getElementById("btn-lp-straight").classList.toggle("active", isStraight);
    document.getElementById("btn-lp-curved").classList.toggle("active", !isStraight);
  }}

  function openLinkPopover(lk, screenX, screenY) {{
    if (!lk) return;
    editingLinkRef = lk;
    lpLabelInput.value = lk.label || "";
    syncLinkShapeButtons(lk);
    const curCol = lk.color || (lk.kind === "risk" ? "#B8534B" : (lk.kind === "verified" ? "#6F8F83" : (lk.kind === "hypothesis" ? "#C49A45" : "#6B8199")));
    const renderLpPicker = (activeHex) => {{
      renderMorandiPicker(lpColorPickerEl, {{
        value: activeHex,
        onSelect: hex => {{
          pushHistory();
          lk.color = hex;
          if (hex.toUpperCase() === "#B8534B") lk.kind = "risk";
          else if (hex.toUpperCase() === "#6F8F83") lk.kind = "verified";
          else if (hex.toUpperCase() === "#C49A45") lk.kind = "hypothesis";
          else lk.kind = "support";
          lk.user_annotated = true;
          persistState();
          rebuildAll();
          renderLpPicker(hex);
        }},
      }});
    }};
    renderLpPicker(curCol);
    const left = Math.max(16, Math.min(window.innerWidth - 312, (screenX || window.innerWidth / 2) - 148));
    const top = Math.max(76, Math.min(window.innerHeight - 310, (screenY || window.innerHeight / 2) - 36));
    linkPopoverEl.style.left = left + "px";
    linkPopoverEl.style.top = top + "px";
    linkPopoverEl.classList.add("open");
    setTimeout(() => {{ lpLabelInput.focus(); lpLabelInput.select(); }}, 20);
  }}

  document.getElementById("btn-lp-straight").addEventListener("click", () => {{
    if (!editingLinkRef) return;
    pushHistory();
    editingLinkRef.curve_mode = "straight";
    editingLinkRef.bend_x = 0; editingLinkRef.bend_y = 0; editingLinkRef.bend_z = 0;
    syncLinkShapeButtons(editingLinkRef);
    persistState(); rebuildAll();
  }});
  document.getElementById("btn-lp-curved").addEventListener("click", () => {{
    if (!editingLinkRef) return;
    pushHistory();
    editingLinkRef.curve_mode = "curved";
    if (Math.hypot(editingLinkRef.bend_x || 0, editingLinkRef.bend_y || 0, editingLinkRef.bend_z || 0) < 0.1) {{
      editingLinkRef.bend_x = 0; editingLinkRef.bend_y = 1.6; editingLinkRef.bend_z = 1.4;
    }}
    syncLinkShapeButtons(editingLinkRef);
    persistState(); rebuildAll();
  }});

  function saveLinkPopover() {{
    if (!editingLinkRef) return;
    const nextLbl = lpLabelInput.value.trim();
    pushHistory();
    editingLinkRef.label = nextLbl || editingLinkRef.label || "关联";
    editingLinkRef.user_annotated = true;
    persistState();
    rebuildAll();
    closeLinkPopover();
  }}

  document.getElementById("btn-close-lp").addEventListener("click", closeLinkPopover);
  document.getElementById("btn-lp-save").addEventListener("click", saveLinkPopover);
  document.getElementById("btn-lp-delete").addEventListener("click", () => {{
    if (!editingLinkRef) return;
    pushHistory();
    state.links = state.links.filter(item => item !== editingLinkRef);
    closeLinkPopover();
    persistState();
    rebuildAll();
    if (selectedId) renderInspectorLinks(selectedId);
  }});
  lpLabelInput.addEventListener("keydown", e => {{
    e.stopPropagation();
    if (e.key === "Enter") {{ e.preventDefault(); saveLinkPopover(); }}
    else if (e.key === "Escape") closeLinkPopover();
  }});

  function screenToCameraPlane(clientX, clientY, anchorWorldPos) {{
    const ndc = new THREE.Vector2((clientX / window.innerWidth) * 2 - 1, -(clientY / window.innerHeight) * 2 + 1);
    raycaster.setFromCamera(ndc, camera);
    const normal = new THREE.Vector3();
    camera.getWorldDirection(normal);
    const plane = new THREE.Plane().setFromNormalAndCoplanarPoint(normal, anchorWorldPos);
    const hit = new THREE.Vector3();
    return raycaster.ray.intersectPlane(plane, hit) ? hit : null;
  }}

  function analyzeStroke(sx, sy, ex, ey, pts) {{
    const dx = ex - sx, dy = ey - sy;
    const len = Math.hypot(dx, dy);
    if (len < 12 || !pts || pts.length < 3) return {{ isCurved: false, ctrlX: (sx + ex) / 2, ctrlY: (sy + ey) / 2 }};
    const nx = -dy / len, ny = dx / len;
    let maxAbs = 0, bestSigned = 0, apexX = (sx + ex) / 2, apexY = (sy + ey) / 2;
    for (let i = 0; i < pts.length; i++) {{
      const px = pts[i].x - sx, py = pts[i].y - sy;
      const proj = (px * dx + py * dy) / (len * len);
      if (proj < 0.08 || proj > 0.92) continue;
      const dist = px * nx + py * ny;
      if (Math.abs(dist) > maxAbs) {{
        maxAbs = Math.abs(dist);
        bestSigned = dist;
        apexX = pts[i].x;
        apexY = pts[i].y;
      }}
    }}
    const isCurved = maxAbs >= 26 && (maxAbs / len) >= 0.11;
    const midX = (sx + ex) / 2, midY = (sy + ey) / 2;
    return {{
      isCurved,
      ctrlX: isCurved ? (midX + nx * bestSigned * 1.45) : midX,
      ctrlY: isCurved ? (midY + ny * bestSigned * 1.45) : midY,
      apexX,
      apexY,
    }};
  }}

  function createLinkBetween(srcId, dstId, popX, popY, strokeInfo) {{
    if (!srcId || !dstId || srcId === dstId) return;
    let existing = state.links.find(l => l.from === srcId && l.to === dstId);
    if (!existing) {{
      const isCurved = strokeInfo ? Boolean(strokeInfo.isCurved) : false;
      let bendX = 0, bendY = 0, bendZ = 0;
      if (isCurved && strokeInfo) {{
        const a = state.nodes.find(n => n.id === srcId);
        const b = state.nodes.find(n => n.id === dstId);
        if (a && b) {{
          const baseMid = new THREE.Vector3().addVectors(getNodeWorldPos(a, 0.34), getNodeWorldPos(b, 0.34)).multiplyScalar(0.5);
          const apexWorld = screenToCameraPlane(strokeInfo.apexX, strokeInfo.apexY, baseMid);
          if (apexWorld) {{
            bendX = Number((apexWorld.x - baseMid.x).toFixed(2));
            bendY = Number((apexWorld.y - baseMid.y).toFixed(2));
            bendZ = Number((apexWorld.z - baseMid.z).toFixed(2));
          }}
        }}
      }}
      pushHistory();
      existing = {{
        from: srcId,
        to: dstId,
        label: "关联",
        kind: activeLinkKind,
        color: activeLinkColor,
        curve_mode: isCurved ? "curved" : "straight",
        bend_x: bendX,
        bend_y: bendY,
        bend_z: bendZ,
        user_annotated: true,
        source_ref: "",
        source_quote: "",
        source_kind: "unverified",
      }};
      state.links.push(existing);
      persistState();
    }}
    linkSourceId = null;
    rebuildAll();
    openLinkPopover(existing, popX, popY);
  }}

  function attachCardDragAndClick(el, node) {{
    let downX = 0, downY = 0, moved = false, snap = false, ox = 0, oz = 0;
    el.addEventListener("pointerdown", e => {{
      if (e.button !== 0) return;
      e.stopPropagation();
      downX = e.clientX; downY = e.clientY; moved = false; snap = false;

      // In Clue-Line Mode: drag straight for a straight line, drag in an arc for a curved line!
      if (linkMode) {{
        const startRect = el.getBoundingClientRect();
        const sx = startRect.left + startRect.width / 2;
        const sy = startRect.top + startRect.height / 2;
        const strokePts = [{{ x: sx, y: sy }}];
        let hoveredCard = null;
        let hoveredId = null;
        let lastStroke = {{ isCurved: false, ctrlX: sx, ctrlY: sy, apexX: sx, apexY: sy }};
        syncLinkBannerColorUI();

        const onLinkMove = ev => {{
          if (Math.hypot(ev.clientX - downX, ev.clientY - downY) > 7) moved = true;
          if (!moved) return;
          const prevPt = strokePts[strokePts.length - 1];
          if (Math.hypot(ev.clientX - prevPt.x, ev.clientY - prevPt.y) > 6) {{
            strokePts.push({{ x: ev.clientX, y: ev.clientY }});
          }}
          linkDragSvg.style.display = "block";
          lastStroke = analyzeStroke(sx, sy, ev.clientX, ev.clientY, strokePts);
          if (lastStroke.isCurved) {{
            linkDragPath.setAttribute("d", `M ${{sx}} ${{sy}} Q ${{lastStroke.ctrlX.toFixed(1)}} ${{lastStroke.ctrlY.toFixed(1)}} ${{ev.clientX}} ${{ev.clientY}}`);
          }} else {{
            linkDragPath.setAttribute("d", `M ${{sx}} ${{sy}} L ${{ev.clientX}} ${{ev.clientY}}`);
          }}

          if (hoveredCard) hoveredCard.classList.remove("link-target-hover");
          hoveredCard = null; hoveredId = null;
          const under = document.elementFromPoint(ev.clientX, ev.clientY);
          const card = under && under.closest ? under.closest(".node-card") : null;
          if (card && card.dataset.nodeId && card.dataset.nodeId !== node.id) {{
            hoveredCard = card;
            hoveredId = card.dataset.nodeId;
            hoveredCard.classList.add("link-target-hover");
          }}
        }};
        const onLinkUp = ev => {{
          window.removeEventListener("pointermove", onLinkMove);
          window.removeEventListener("pointerup", onLinkUp);
          linkDragSvg.style.display = "none";
          if (hoveredCard) hoveredCard.classList.remove("link-target-hover");
          if (moved && hoveredId) {{
            createLinkBetween(node.id, hoveredId, (sx + ev.clientX) / 2, (sy + ev.clientY) / 2, lastStroke);
          }} else if (!moved) {{
            handleNodeClick(node.id, ev.clientX, ev.clientY);
          }}
        }};
        window.addEventListener("pointermove", onLinkMove);
        window.addEventListener("pointerup", onLinkUp);
        return;
      }}

      const py = layerY(node.layer) + 0.6;
      const p0 = screenToFloor(e.clientX, e.clientY, py);
      if (p0) {{
        const loc0 = worldToNodeLocal(node.model || 0, p0.x, p0.z);
        ox = node.x - loc0.x;
        oz = node.z - loc0.z;
      }}
      el.setPointerCapture(e.pointerId);

      const onMove = ev => {{
        if (Math.hypot(ev.clientX - downX, ev.clientY - downY) > 5) {{
          if (!snap) {{ pushHistory(); snap = true; }}
          moved = true;
        }}
        if (!moved) return;
        el.classList.add("dragging");
        const pt = screenToFloor(ev.clientX, ev.clientY, py);
        if (pt) {{
          const loc = worldToNodeLocal(node.model || 0, pt.x, pt.z);
          node.x = Number(Math.max(-220, Math.min(220, loc.x + ox)).toFixed(2));
          node.z = Number(Math.max(-220, Math.min(220, loc.z + oz)).toFixed(2));
          rebuild3DGeometry();
        }}
      }};
      const onUp = () => {{
        el.classList.remove("dragging");
        el.removeEventListener("pointermove", onMove);
        el.removeEventListener("pointerup", onUp);
        if (!moved) handleNodeClick(node.id);
        else {{ persistState(); rebuildAll(); }}
      }};
      el.addEventListener("pointermove", onMove);
      el.addEventListener("pointerup", onUp);
    }});
  }}

  function handleNodeClick(id, clickX, clickY) {{
    if (presMode) exitPresentation();
    if (linkMode) {{
      if (!linkSourceId) {{
        linkSourceId = id;
        const src = state.nodes.find(n => n.id === id);
        document.getElementById("mode-banner-text").textContent = `已选起点「${{src ? src.title : id}}」→ 请点终点节点（也可直接按住拖到终点）`;
        rebuildAll();
      }} else if (linkSourceId === id) {{
        linkSourceId = null;
        document.getElementById("mode-banner-text").textContent = "线索连线：按住一个节点拖到另一个节点（或依次点击），松手即可写字注释";
        rebuildAll();
      }} else {{
        createLinkBetween(linkSourceId, id, clickX || window.innerWidth / 2, clickY || window.innerHeight / 2);
      }}
      return;
    }}
    selectedId = id;
    rebuildAll();
    openInspector(id);
  }}

  // ================= CAMERA CONTROLS, 3D LINE CLICK/BEND, 3D DECK DRAG & GLOBAL ZOOM =================
  let isOrbiting = false, isPanning = false, prevX = 0, prevY = 0, camMoved = false;
  let draggingLinkRef = null, draggingLinkBaseMid = null, draggingLinkMoved = false, draggingLinkSnap = false;
  let draggingDeckLayerIdx = -1, draggingDeckModelIdx = 0, deckDragStartY = 0, deckDragStartX = 0, deckDragMoved = false, deckDragSnap = false;
  let deckDragAnchorWorld = null, deckDragStartHit = null, deckStartOffX = 0, deckStartOffY = 0, deckStartOffZ = 0;

  function hitTest3DLink(clientX, clientY) {{
    if (!linkHitMeshes.length) return null;
    const ndc = new THREE.Vector2((clientX / window.innerWidth) * 2 - 1, -(clientY / window.innerHeight) * 2 + 1);
    raycaster.setFromCamera(ndc, camera);
    const hits = raycaster.intersectObjects(linkHitMeshes, false);
    if (!hits.length) return null;
    return hits[0].object.userData || null;
  }}

  function hitTest3DDeck(clientX, clientY) {{
    if (!deckHitMeshes.length) return null;
    const ndc = new THREE.Vector2((clientX / window.innerWidth) * 2 - 1, -(clientY / window.innerHeight) * 2 + 1);
    raycaster.setFromCamera(ndc, camera);
    const hits = raycaster.intersectObjects(deckHitMeshes, false);
    if (!hits.length) return null;
    return hits[0].object.userData || null;
  }}

  canvas.addEventListener("contextmenu", e => e.preventDefault());
  canvas.addEventListener("pointerdown", e => {{
    prevX = e.clientX; prevY = e.clientY; camMoved = false;
    if (e.button === 0 && !e.shiftKey && !linkMode) {{
      const hit = hitTest3DLink(e.clientX, e.clientY);
      if (hit && hit.linkRef) {{
        draggingLinkRef = hit.linkRef;
        draggingLinkBaseMid = hit.baseMid;
        draggingLinkMoved = false;
        draggingLinkSnap = false;
        canvas.setPointerCapture(e.pointerId);
        return;
      }}
      const deckHit = hitTest3DDeck(e.clientX, e.clientY);
      if (deckHit && typeof deckHit.layerIdx === "number") {{
        const li = deckHit.layerIdx;
        const mi = deckHit.modelIdx || 0;
        const lyr = state.layers[li];
        const b = computeTowerLayerBounds(mi, li);
        const anchorW = getTowerLocalToWorld(mi, b.cx - (modelCenterX[mi] || 0), layerY(li, mi), b.cz);
        const hitW = screenToCameraPlane(e.clientX, e.clientY, anchorW);
        if (lyr && hitW) {{
          const curOff = getLayerOffset(mi, li);
          draggingDeckLayerIdx = li;
          draggingDeckModelIdx = mi;
          deckDragStartY = e.clientY;
          deckDragStartX = e.clientX;
          deckDragMoved = false;
          deckDragSnap = false;
          deckDragAnchorWorld = anchorW;
          deckDragStartHit = hitW.clone();
          deckStartOffX = curOff.x;
          deckStartOffY = curOff.y;
          deckStartOffZ = curOff.z;
          canvas.setPointerCapture(e.pointerId);
          return;
        }}
      }}
    }}
    if (e.button === 2 || e.shiftKey) isPanning = true;
    else if (e.button === 0) isOrbiting = true;
    document.body.classList.add("orbiting");
    canvas.setPointerCapture(e.pointerId);
  }});
  canvas.addEventListener("pointermove", e => {{
    if (draggingDeckLayerIdx >= 0) {{
      const dy = e.clientY - deckDragStartY;
      const dx = e.clientX - deckDragStartX;
      if (Math.hypot(dx, dy) > 6) {{
        if (!deckDragSnap) {{ pushHistory(); deckDragSnap = true; }}
        deckDragMoved = true;
      }}
      if (deckDragMoved && deckDragAnchorWorld && deckDragStartHit) {{
        canvas.style.cursor = "move";
        const lyr = state.layers[draggingDeckLayerIdx];
        const curHit = screenToCameraPlane(e.clientX, e.clientY, deckDragAnchorWorld);
        if (lyr && curHit) {{
          const wdx = curHit.x - deckDragStartHit.x;
          const wdy = curHit.y - deckDragStartHit.y;
          const wdz = curHit.z - deckDragStartHit.z;
          const yaw = towerYaw[draggingDeckModelIdx] || 0;
          const c = Math.cos(-yaw), s = Math.sin(-yaw);
          const ldx = wdx * c + wdz * s;
          const ldz = -wdx * s + wdz * c;
          const nextOx = Number(Math.max(-80, Math.min(80, deckStartOffX + ldx)).toFixed(2));
          const nextOy = Number(Math.max(-45, Math.min(45, deckStartOffY + wdy)).toFixed(2));
          const nextOz = Number(Math.max(-80, Math.min(80, deckStartOffZ + ldz)).toFixed(2));
          setLayerOffset(draggingDeckModelIdx, draggingDeckLayerIdx, nextOx, nextOy, nextOz);
          rebuild3DGeometry();
          wakeRender();
        }}
      }}
      return;
    }}
    if (draggingLinkRef) {{
      if (Math.hypot(e.clientX - prevX, e.clientY - prevY) > 6) {{
        if (!draggingLinkSnap) {{ pushHistory(); draggingLinkSnap = true; }}
        draggingLinkMoved = true;
      }}
      if (!draggingLinkMoved) return;
      const wp = screenToCameraPlane(e.clientX, e.clientY, draggingLinkBaseMid);
      if (wp) {{
        const bx = wp.x - draggingLinkBaseMid.x;
        const by = wp.y - draggingLinkBaseMid.y;
        const bz = wp.z - draggingLinkBaseMid.z;
        if (Math.hypot(bx, by, bz) < 0.55) {{
          draggingLinkRef.curve_mode = "straight";
          draggingLinkRef.bend_x = 0; draggingLinkRef.bend_y = 0; draggingLinkRef.bend_z = 0;
        }} else {{
          draggingLinkRef.curve_mode = "curved";
          draggingLinkRef.bend_x = Number(bx.toFixed(2));
          draggingLinkRef.bend_y = Number(by.toFixed(2));
          draggingLinkRef.bend_z = Number(bz.toFixed(2));
        }}
        rebuildLinksOnly();
        wakeRender();
      }}
      return;
    }}
    if (!isOrbiting && !isPanning) {{
      if (!linkMode) {{
        const hit = hitTest3DLink(e.clientX, e.clientY);
        if (hit) canvas.style.cursor = "pointer";
        else {{
          const dh = hitTest3DDeck(e.clientX, e.clientY);
          canvas.style.cursor = dh ? "move" : "grab";
        }}
      }}
      return;
    }}
    const dx = e.clientX - prevX, dy = e.clientY - prevY;
    if (Math.hypot(dx, dy) > 3) camMoved = true;
    prevX = e.clientX; prevY = e.clientY;
    if (isOrbiting) {{
      camState.desiredTheta -= dx * 0.0075;
      camState.desiredPhi = Math.max(0.12, Math.min(Math.PI * 0.49, camState.desiredPhi - dy * 0.0068));
      document.querySelectorAll("#view-group .tbtn").forEach(b => b.classList.remove("active"));
    }} else if (isPanning) {{
      const panSpeed = camState.desiredRadius * 0.0016;
      const right = new THREE.Vector3();
      camera.getWorldDirection(right);
      right.cross(camera.up).normalize();
      camState.desiredTarget.addScaledVector(right, -dx * panSpeed);
      camState.desiredTarget.y += dy * panSpeed;
    }}
    wakeRender();
  }});
  canvas.addEventListener("pointerup", e => {{
    if (draggingDeckLayerIdx >= 0) {{
      const wasDragged = deckDragMoved;
      draggingDeckLayerIdx = -1; deckDragMoved = false; deckDragSnap = false;
      deckDragAnchorWorld = null; deckDragStartHit = null;
      canvas.style.cursor = "grab";
      if (wasDragged) {{
        persistState();
        rebuildAll();
      }} else if (!linkMode && selectedId && !presMode) {{
        selectedId = null; closeInspector(); rebuildAll();
      }}
      return;
    }}
    if (draggingLinkRef) {{
      const targetLk = draggingLinkRef;
      const wasDragged = draggingLinkMoved;
      draggingLinkRef = null; draggingLinkBaseMid = null; draggingLinkMoved = false; draggingLinkSnap = false;
      if (wasDragged) {{ persistState(); rebuildAll(); }}
      else {{ openLinkPopover(targetLk, e.clientX, e.clientY); }}
      return;
    }}
    if (!camMoved && !linkMode && selectedId && !presMode) {{ selectedId = null; closeInspector(); rebuildAll(); }}
    isOrbiting = false; isPanning = false;
    document.body.classList.remove("orbiting");
  }});

  window.addEventListener("wheel", e => {{
    if (e.target && e.target.closest && e.target.closest("#inspector, #diag-panel, .modal-box")) return;
    e.preventDefault();
    let dy = e.deltaY;
    if (e.deltaMode === 1) dy *= 28;
    zoomByFactor(Math.exp(Math.max(-180, Math.min(180, dy)) * (e.ctrlKey ? 0.0095 : 0.0042)), e.clientX, e.clientY);
  }}, {{ passive: false }});

  // ================= PARALLEL MODEL MANAGER (ADD / RENAME / DELETE TOWERS!) =================
  const modelModal = document.getElementById("model-modal");
  function renderModelManager() {{
    const list = document.getElementById("model-mgr-list");
    list.innerHTML = "";
    state.models.forEach((mod, mi) => {{
      const row = document.createElement("div");
      row.className = "layer-mgr-row";
      const nCount = state.nodes.filter(n => (n.model || 0) === mi).length;
      row.innerHTML = `
        <button class="color-dot-btn" style="background:${{mod.color}}" title="循环切换莫兰迪色"></button>
        <input type="text" class="mm-id" value="" placeholder="M1" />
        <input type="text" class="mm-name" value="" placeholder="并行任务模型名称" />
        <input type="text" class="mm-desc" value="" placeholder="简短说明" />
        <button class="btn-danger" style="padding:4px 8px;font-size:11px;">${{nCount ? '删(' + nCount + '点)' : '删除'}}</button>
      `;
      row.querySelector(".mm-id").value = mod.id || "";
      row.querySelector(".mm-name").value = mod.name || "";
      row.querySelector(".mm-desc").value = mod.desc || "";

      row.querySelector(".color-dot-btn").addEventListener("click", ev => {{
        ev.stopPropagation();
        openColorPopover(ev.currentTarget, {{
          value: mod.color,
          onSelect: hex => {{
            if (!hex) return;
            pushHistory();
            mod.color = hex;
            persistState(); populateSelectors(); rebuildAll(); renderModelManager();
          }},
        }});
      }});
      row.querySelector(".mm-id").addEventListener("change", e => {{ pushHistory(); mod.id = e.target.value.trim() || `M${{mi+1}}`; persistState(); populateSelectors(); rebuildAll(); }});
      row.querySelector(".mm-name").addEventListener("change", e => {{ pushHistory(); mod.name = e.target.value.trim() || `并行模型 ${{mi+1}}`; persistState(); populateSelectors(); rebuildAll(); }});
      row.querySelector(".mm-desc").addEventListener("change", e => {{ pushHistory(); mod.desc = e.target.value.trim(); persistState(); }});

      const delBtn = row.querySelector(".btn-danger");
      if (state.models.length <= 1) {{ delBtn.disabled = true; delBtn.style.opacity = "0.35"; }}
      else {{
        delBtn.addEventListener("click", () => {{
          if (nCount > 0 && !window.confirm(`「${{mod.name}}」含 ${{nCount}} 个节点，删除后将归入模型 1，确定删除？`)) return;
          pushHistory();
          state.nodes.forEach(n => {{
            if ((n.model || 0) === mi) n.model = 0;
            else if ((n.model || 0) > mi) n.model -= 1;
          }});
          state.models.splice(mi, 1);
          if (focusedModelIdx >= state.models.length) focusedModelIdx = -1;
          autoLayout(true); setCameraView("iso", -1); persistState(); populateSelectors(); rebuildAll(); renderModelManager();
        }});
      }}
      list.appendChild(row);
    }});
  }}

  document.getElementById("btn-manage-models").addEventListener("click", () => {{ renderModelManager(); modelModal.classList.add("open"); }});
  document.getElementById("btn-close-model-modal").addEventListener("click", () => modelModal.classList.remove("open"));
  document.getElementById("btn-done-model-modal").addEventListener("click", () => modelModal.classList.remove("open"));
  document.getElementById("btn-add-model-confirm").addEventListener("click", () => {{
    if (state.models.length >= 6) {{ window.alert("建议同时并行不超过 6 座 3D 模型塔以保持清晰视角与流畅性能。"); return; }}
    pushHistory();
    const mi = state.models.length;
    const modColor = MORANDI[mi % MORANDI.length];
    state.models.push({{
      id: `M${{mi + 1}}`,
      name: `并行计划 ${{mi + 1}}`,
      desc: "独立并行主线",
      color: modColor,
      timeline_labels: ["3月1日", "3月8日", "3月15日", "3月22日"],
      show_axis: true,
      yaw: 0,
      posX: null,
      posZ: null,
    }});
    // Seed 2 starter nodes (L0 anchor + L1 task) so the new 3D tower immediately stands up cleanly!
    const rootId = `m${{mi+1}}_core_` + Date.now().toString(36).slice(-4);
    const subId = `m${{mi+1}}_t1_` + Date.now().toString(36).slice(-4);
    state.nodes.push(
      {{ id: rootId, title: `并行主线 ${{mi + 1}} 核心目标`, summary: "点击编辑这条并行主线的顶层目标", model: mi, layer: 0, order: 1, weight: 5, status: "核心定锚", metric: "", due: "", pinned: false, source_ref: "", tags: [], points: [] }},
      {{ id: subId, title: `主线 ${{mi + 1}} 首个关键行动`, summary: "可用「🔗 线索线」与其它模型塔建立跨项目关联", model: mi, layer: Math.min(1, state.layers.length - 1), order: 1, weight: 4, status: "进行中", metric: "", due: "", pinned: false, source_ref: "", tags: [], points: [] }}
    );
    state.links.push({{ from: subId, to: rootId, label: "支撑主线", kind: "support" }});
    autoLayout(true);
    setCameraView("iso", -1);
    persistState();
    populateSelectors();
    rebuildAll();
    renderModelManager();
  }});

  // ================= LAYER ADD & SINGLE-LAYER EDITOR =================
  const layerModal = document.getElementById("layer-modal");
  const layerEditModal = document.getElementById("layer-edit-modal");
  let editingLayerIdx = -1;

  function renderNewLayerColorPicker() {{
    renderMorandiPicker(document.getElementById("new-layer-color-picker"), {{
      value: newLayerColor,
      onSelect: hex => {{
        if (!hex) return;
        newLayerColor = hex;
        renderNewLayerColorPicker();
      }},
    }});
  }}
  function renderLayerManager() {{
    newLayerColor = MORANDI[state.layers.length % MORANDI.length];
    const idInp = document.getElementById("new-layer-id");
    const nameInp = document.getElementById("new-layer-name");
    if (idInp) idInp.value = "";
    if (nameInp) nameInp.value = "";
    renderNewLayerColorPicker();
  }}
  function openLayerEditor(li) {{
    const lyr = state.layers[li];
    if (!lyr) return;
    editingLayerIdx = li;
    document.getElementById("lem-heading").textContent = `编辑层级 · ${{lyr.id}}`;
    document.getElementById("lem-id").value = lyr.id || "";
    document.getElementById("lem-name").value = lyr.name || "";
    document.getElementById("lem-desc").value = lyr.desc || "";
    const visBtn = document.getElementById("btn-lem-vis");
    visBtn.textContent = layerVisible[li] ? "隐藏此层" : "显示此层";
    const delBtn = document.getElementById("btn-lem-delete");
    const nCount = state.nodes.filter(n => n.layer === li).length;
    delBtn.textContent = nCount ? `删除(${{nCount}}点)` : "删除层级";
    delBtn.disabled = state.layers.length <= 1;
    delBtn.style.opacity = state.layers.length <= 1 ? "0.35" : "1";
    const renderLemColor = (hex) => {{
      renderMorandiPicker(document.getElementById("lem-color-picker"), {{
        value: hex,
        onSelect: nextHex => {{
          if (!nextHex) return;
          pushHistory();
          lyr.color = nextHex;
          persistState();
          refreshLayerDependents();
          renderLemColor(nextHex);
        }},
      }});
    }};
    renderLemColor(lyr.color || MORANDI[li % MORANDI.length]);
    layerEditModal.classList.add("open");
  }}
  document.getElementById("btn-close-lem").addEventListener("click", () => layerEditModal.classList.remove("open"));
  document.getElementById("btn-lem-done").addEventListener("click", () => layerEditModal.classList.remove("open"));
  document.getElementById("lem-id").addEventListener("change", e => {{
    const lyr = state.layers[editingLayerIdx]; if (!lyr) return;
    pushHistory(); lyr.id = e.target.value.trim() || `L${{editingLayerIdx}}`;
    document.getElementById("lem-heading").textContent = `编辑层级 · ${{lyr.id}}`;
    persistState(); refreshLayerDependents();
  }});
  document.getElementById("lem-name").addEventListener("change", e => {{
    const lyr = state.layers[editingLayerIdx]; if (!lyr) return;
    pushHistory(); lyr.name = e.target.value.trim() || `层级 ${{editingLayerIdx}}`;
    persistState(); refreshLayerDependents();
  }});
  document.getElementById("lem-desc").addEventListener("change", e => {{
    const lyr = state.layers[editingLayerIdx]; if (!lyr) return;
    pushHistory(); lyr.desc = e.target.value.trim();
    persistState();
  }});
  document.getElementById("btn-lem-vis").addEventListener("click", () => {{
    if (editingLayerIdx < 0 || editingLayerIdx >= state.layers.length) return;
    layerVisible[editingLayerIdx] = !layerVisible[editingLayerIdx];
    document.getElementById("btn-lem-vis").textContent = layerVisible[editingLayerIdx] ? "隐藏此层" : "显示此层";
    buildLayerChips(); rebuildAll();
  }});
  document.getElementById("btn-lem-delete").addEventListener("click", () => {{
    if (state.layers.length <= 1 || editingLayerIdx < 0) return;
    const li = editingLayerIdx;
    pushHistory();
    const fb = Math.max(0, li - 1);
    state.nodes.forEach(n => {{ if (n.layer === li) n.layer = fb; else if (n.layer > li) n.layer -= 1; }});
    state.layers.splice(li, 1); layerVisible.splice(li, 1);
    normalizeLayerRows();
    editingLayerIdx = -1;
    layerEditModal.classList.remove("open");
    autoLayout(true); persistState(); refreshLayerDependents();
  }});

  function refreshLayerDependents() {{ normalizeLayerRows(); syncLayerVisLength(); populateSelectors(); buildLayerChips(); camState.desiredTarget.copy(getModelCenterVec(focusedModelIdx)); rebuildAll(); }}
  document.getElementById("btn-manage-layers").addEventListener("click", () => {{ renderLayerManager(); layerModal.classList.add("open"); }});
  document.getElementById("btn-close-layer-modal").addEventListener("click", () => layerModal.classList.remove("open"));
  document.getElementById("btn-done-layer-modal").addEventListener("click", () => layerModal.classList.remove("open"));
  document.getElementById("btn-add-layer-confirm").addEventListener("click", () => {{
    if (state.layers.length >= 12) return;
    pushHistory();
    const idx = state.layers.length, isSch = state.workspace_mode === "schedule";
    const idInp = document.getElementById("new-layer-id");
    const nameInp = document.getElementById("new-layer-name");
    const customId = idInp ? idInp.value.trim() : "";
    const customName = nameInp ? nameInp.value.trim() : "";
    const nextRow = getTotalLayerRows();
    state.layers.push({{
      id: customId || ((isSch ? "P" : "L") + idx),
      name: customName || (isSch ? `扩展层 ${{idx}}` : `扩展层 ${{idx}}`),
      desc: "",
      color: newLayerColor || MORANDI[idx % MORANDI.length],
      row: nextRow,
      row_order: 0,
    }});
    layerVisible.push(true);
    layerModal.classList.remove("open");
    normalizeLayerRows();
    autoLayout(true); setCameraView("iso", focusedModelIdx); persistState(); refreshLayerDependents();
  }});

  const timelineModal = document.getElementById("timeline-modal");
  function renderTimelineManager(mi, focusIdx) {{
    activeTimelineModelIdx = mi;
    const m = state.models[mi] || state.models[0];
    document.getElementById("time-modal-title").textContent = `📅 自定义横轴日期 · ${{m.id}} ${{m.name}}`;
    const labels = ensureModelTimeline(mi);
    const dateInp = document.getElementById("tm-start-date");
    if (dateInp && !dateInp.value) {{
      const today = new Date();
      dateInp.value = today.toISOString().slice(0, 10);
    }}
    const list = document.getElementById("timeline-mgr-list"); list.innerHTML = "";
    labels.forEach((lbl, idx) => {{
      const row = document.createElement("div"); row.className = "layer-mgr-row"; row.style.gridTemplateColumns = "64px 1fr auto";
      row.innerHTML = `<span style="font-size:11.5px;font-weight:700;color:var(--accent);">刻度 #${{idx + 1}}</span><input type="text" class="tm-label" /><button class="btn-danger" style="padding:4px 8px;font-size:11px;">删除</button>`;
      const inp = row.querySelector(".tm-label"); inp.value = lbl;
      inp.addEventListener("change", e => {{
        pushHistory(); labels[idx] = e.target.value.trim() || `阶段 ${{idx+1}}`;
        if (state.models.length === 1) state.timeline_labels = labels.slice();
        persistState(); rebuildAll();
      }});
      const del = row.querySelector(".btn-danger");
      if (labels.length <= 2) {{ del.disabled = true; del.style.opacity = "0.35"; }}
      else del.addEventListener("click", () => {{
        pushHistory(); labels.splice(idx, 1);
        if (state.models.length === 1) state.timeline_labels = labels.slice();
        autoLayout(true); persistState(); rebuildAll(); renderTimelineManager(mi, -1);
      }});
      list.appendChild(row);
      if (idx === focusIdx) setTimeout(() => {{ inp.focus(); inp.select(); }}, 40);
    }});
  }}
  function openTimelineManager(mi, idx) {{ renderTimelineManager(mi, idx); timelineModal.classList.add("open"); }}
  function addTimelinePhase(mi) {{
    pushHistory();
    const labels = ensureModelTimeline(mi);
    labels.push(`阶段 ${{labels.length + 1}}`);
    if (state.models.length === 1) state.timeline_labels = labels.slice();
    autoLayout(true); setCameraView("iso", focusedModelIdx); persistState(); rebuildAll();
    if (timelineModal.classList.contains("open")) renderTimelineManager(mi, labels.length - 1);
  }}
  document.getElementById("btn-gen-dates").addEventListener("click", () => {{
    const startStr = document.getElementById("tm-start-date").value;
    const stepDays = Number(document.getElementById("tm-step-days").value) || 7;
    if (!startStr) return;
    pushHistory();
    const labels = ensureModelTimeline(activeTimelineModelIdx);
    const baseDate = new Date(startStr + "T00:00:00");
    for (let i = 0; i < labels.length; i++) {{
      const d = new Date(baseDate.getTime() + i * stepDays * 86400000);
      labels[i] = `${{d.getMonth() + 1}}月${{d.getDate()}}日`;
    }}
    if (state.models.length === 1) state.timeline_labels = labels.slice();
    persistState(); rebuildAll(); renderTimelineManager(activeTimelineModelIdx, -1);
  }});
  document.getElementById("btn-close-time-modal").addEventListener("click", () => timelineModal.classList.remove("open"));
  document.getElementById("btn-done-time-modal").addEventListener("click", () => timelineModal.classList.remove("open"));
  document.getElementById("btn-add-time-phase").addEventListener("click", () => addTimelinePhase(activeTimelineModelIdx));

  // ================= INSPECTOR =================
  const insp = document.getElementById("inspector");
  const edLayerId = document.getElementById("ed-layer-id");
  const edTitle = document.getElementById("ed-title"), edSummary = document.getElementById("ed-summary"), edModel = document.getElementById("ed-model"), edLayer = document.getElementById("ed-layer"), edStatus = document.getElementById("ed-status"), edWeight = document.getElementById("ed-weight"), edWeightVal = document.getElementById("ed-weight-val"), edOrder = document.getElementById("ed-order"), edMetric = document.getElementById("ed-metric"), edSource = document.getElementById("ed-source"), edSourceKind = document.getElementById("ed-source-kind"), edPoints = document.getElementById("ed-points");

  function populateSelectors() {{
    edLayer.innerHTML = "";
    state.layers.forEach((lyr, i) => {{ const o = document.createElement("option"); o.value = String(i); o.textContent = `${{lyr.id}} · ${{lyr.name}}`; edLayer.appendChild(o); }});
    edModel.innerHTML = "";
    state.models.forEach((m, i) => {{ const o = document.createElement("option"); o.value = String(i); o.textContent = `${{m.id}} · ${{m.name}}`; edModel.appendChild(o); }});
  }}
  populateSelectors();

  function syncInspectorPinButton(n) {{
    const btn = document.getElementById("btn-toggle-pin");
    btn.classList.toggle("star-active", Boolean(n.pinned));
    btn.textContent = n.pinned ? "★" : "☆";
    btn.title = n.pinned ? "取消重点" : "标重点";
  }}
  function syncInspectorBounds() {{
    const tb = document.getElementById("toolbar-cluster");
    if (tb) insp.style.top = Math.max(76, Math.round(tb.getBoundingClientRect().bottom + 10)) + "px";
  }}
  const inspNavStack = [];
  const btnInspBack = document.getElementById("btn-insp-back");
  function syncInspBackButton() {{
    btnInspBack.classList.toggle("show", inspNavStack.length > 0);
  }}
  btnInspBack.addEventListener("click", () => {{
    while (inspNavStack.length > 0) {{
      const prevId = inspNavStack.pop();
      if (state.nodes.some(x => x.id === prevId) && prevId !== selectedId) {{
        syncInspBackButton();
        focusAndSelect(prevId, true, false);
        return;
      }}
    }}
    syncInspBackButton();
  }});

  function openInspector(id) {{
    const n = state.nodes.find(x => x.id === id);
    if (!n) return;
    syncInspectorBounds(); syncInspectorPinButton(n); syncInspBackButton();
    document.getElementById("insp-heading-prefix").textContent = `编辑 · ${{state.models[n.model || 0].id}} /`;
    edLayerId.value = state.layers[n.layer] ? (state.layers[n.layer].id || `L${{n.layer}}`) : `L${{n.layer}}`;
    edTitle.value = n.title || ""; edSummary.value = n.summary || ""; edModel.value = String(n.model || 0); edLayer.value = String(n.layer);
    edStatus.value = n.status || ""; edWeight.value = String(n.weight || 3); edWeightVal.textContent = `${{n.weight}} / 5`;
    edOrder.value = String(Math.round(n.order || 1)); edMetric.value = n.metric || n.due || ""; edSource.value = n.source_ref || "";
    edSourceKind.value = n.source_kind || "unverified";
    edPoints.value = (n.points || []).join("\\n");
    renderMorandiPicker(document.getElementById("insp-color-picker"), {{
      value: n.color || "",
      allowInherit: true,
      onSelect: hex => {{
        pushHistory();
        n.color = hex || "";
        persistState();
        rebuildAll();
        openInspector(n.id);
      }},
    }});
    renderInspectorLinks(id);
    insp.classList.add("open");
  }}
  function closeInspector() {{
    inspNavStack.length = 0;
    syncInspBackButton();
    insp.classList.remove("open");
  }}

  function renderInspectorLinks(id) {{
    const sections = [
      [document.getElementById("ed-upstream-list"), state.links.filter(l => l.to === id), "from", "暂无上游线索"],
      [document.getElementById("ed-downstream-list"), state.links.filter(l => l.from === id), "to", "暂无下游指向"],
    ];
    sections.forEach(([container, links, direction, emptyText]) => {{
      container.replaceChildren();
      if (!links.length) container.textContent = emptyText;
      links.forEach(link => {{
        const other = state.nodes.find(node => node.id === link[direction]);
        const row = document.createElement("div");
        row.className = "rel-item";
        row.innerHTML = '<button type="button" class="tbtn rel-go"></button><span class="rel-tag"></span><button type="button" class="rel-del" aria-label="删除连线">✕</button>';
        row.querySelector(".rel-go").textContent = other?.title || link[direction];
        row.querySelector(".rel-go").addEventListener("click", () => focusAndSelect(link[direction], true, true));
        const tag = row.querySelector(".rel-tag");
        tag.textContent = link.label || "关联";
        row.querySelector(".rel-del").addEventListener("click", () => {{
          pushHistory();
          state.links = state.links.filter(item => item !== link);
          persistState(); rebuildAll(); renderInspectorLinks(id);
        }});
        container.append(row);
      }});
    }});
  }}

  function syncEvidenceKind(item, select) {{
    if (item.source_kind === "explicit" && !(item.source_ref?.trim() && item.source_quote?.trim())) {{
      item.source_kind = "unverified";
      select.value = "unverified";
      select.setCustomValidity("原文明示需要出处和短摘录");
      select.reportValidity();
      select.setCustomValidity("");
    }}
  }}

  function focusAndSelect(id, zoomCloser, pushNav) {{
    const n = state.nodes.find(x => x.id === id);
    if (!n) return;
    if (presMode) exitPresentation();
    if (pushNav && selectedId && selectedId !== id) {{
      inspNavStack.push(selectedId);
      if (inspNavStack.length > 24) inspNavStack.shift();
    }}
    selectedId = id;
    camState.desiredTarget.set(n.x * 0.85, layerY(n.layer) * 0.72, n.z * 0.75);
    if (zoomCloser) camState.desiredRadius = Math.min(camState.desiredRadius, 24);
    rebuildAll(); openInspector(id); wakeRender();
  }}

  function bindEditor(el, eventName, handler, debounced) {{
    el.addEventListener(eventName, () => {{
      const n = state.nodes.find(x => x.id === selectedId);
      if (!n) return;
      if (debounced) {{ if (!lastEditTimer) pushHistory(); clearTimeout(lastEditTimer); lastEditTimer = setTimeout(() => {{ lastEditTimer = null; }}, 900); }}
      else pushHistory();
      handler(n); persistState(); rebuildAll();
    }});
  }}
  bindEditor(edLayerId, "change", n => {{
    const lyr = state.layers[n.layer];
    if (!lyr) return;
    const nextId = edLayerId.value.trim() || `L${{n.layer}}`;
    edLayerId.value = nextId;
    lyr.id = nextId;
    populateSelectors();
    edLayer.value = String(n.layer);
    buildLayerChips();
  }}, false);
  edLayerId.addEventListener("keydown", e => {{
    e.stopPropagation();
    if (e.key === "Enter") {{ e.preventDefault(); edLayerId.blur(); }}
  }});
  bindEditor(edTitle, "input", n => {{ n.title = edTitle.value; }}, true);
  bindEditor(edSummary, "input", n => {{ n.summary = edSummary.value; }}, true);
  bindEditor(edStatus, "input", n => {{ n.status = edStatus.value; }}, true);
  bindEditor(edMetric, "input", n => {{ n.metric = edMetric.value; }}, true);
  bindEditor(edSource, "input", n => {{ n.source_ref = edSource.value; syncEvidenceKind(n, edSourceKind); }}, true);
  bindEditor(edSourceKind, "change", n => {{ n.source_kind = edSourceKind.value; syncEvidenceKind(n, edSourceKind); }}, false);
  bindEditor(edPoints, "input", n => {{ n.points = edPoints.value.split(/\\r?\\n/).map(s => s.trim()).filter(Boolean); }}, true);
  bindEditor(edModel, "change", n => {{ n.model = Number(edModel.value); document.getElementById("insp-heading-prefix").textContent = `编辑 · ${{state.models[n.model || 0].id}} /`; autoLayout(true); }}, false);
  bindEditor(edLayer, "change", n => {{ n.layer = Number(edLayer.value); edLayerId.value = state.layers[n.layer]?.id || `L${{n.layer}}`; autoLayout(true); }}, false);
  bindEditor(edWeight, "input", n => {{ n.weight = Number(edWeight.value); edWeightVal.textContent = `${{n.weight}} / 5`; }}, true);
  bindEditor(edOrder, "change", n => {{ n.order = Math.min(1000, Math.max(1, Number(edOrder.value) || 1)); if (state.workspace_mode === "schedule") autoLayout(true); }}, false);

  document.getElementById("btn-toggle-pin").addEventListener("click", () => {{
    const n = state.nodes.find(x => x.id === selectedId); if (!n) return;
    pushHistory(); n.pinned = !n.pinned; syncInspectorPinButton(n); persistState(); rebuildAll();
  }});
  document.getElementById("btn-close-insp").addEventListener("click", () => {{ selectedId = null; closeInspector(); rebuildAll(); }});
  document.getElementById("btn-focus-node").addEventListener("click", () => {{ if (selectedId) focusAndSelect(selectedId, true); }});
  document.getElementById("btn-delete-node").addEventListener("click", () => {{
    if (!selectedId) return;
    pushHistory();
    state.nodes = state.nodes.filter(n => n.id !== selectedId);
    state.links = state.links.filter(l => l.from !== selectedId && l.to !== selectedId);
    selectedId = null; closeInspector(); persistState(); rebuildAll();
  }});

  // ================= TOOLBAR, MODE, EDITABLE TITLE & PRESENTATION =================
  const docTitleInput = document.getElementById("doc-title");
  function syncTitleUI() {{
    docTitleInput.value = state.title || "";
    document.title = (state.title || "MorphUI Spatial 3D") + " — MorphUI Spatial 3D";
  }}
  syncTitleUI();
  let titleBeforeEdit = state.title || "";
  docTitleInput.addEventListener("focus", () => {{ titleBeforeEdit = state.title || ""; }});
  docTitleInput.addEventListener("keydown", e => {{
    e.stopPropagation();
    if (e.key === "Enter") {{ e.preventDefault(); docTitleInput.blur(); }}
    else if (e.key === "Escape") {{ docTitleInput.value = titleBeforeEdit; docTitleInput.blur(); }}
  }});
  docTitleInput.addEventListener("blur", () => {{
    const nextTitle = docTitleInput.value.trim() || INITIAL_BP.title || "MorphUI Spatial 3D";
    docTitleInput.value = nextTitle;
    if (nextTitle !== titleBeforeEdit) {{
      pushHistory();
      state.title = nextTitle;
      document.title = nextTitle + " — MorphUI Spatial 3D";
      persistState();
    }}
  }});
  function updateHUDStats() {{
    const mStr = state.models.length > 1 ? `${{state.models.length}} 并行模型 · ` : "";
    document.getElementById("stats-badge").textContent = `${{mStr}}${{state.layers.length}} 层 · ${{state.nodes.length}} 节点`;
  }}

  function syncModeUI() {{
    const isSchedule = state.workspace_mode === "schedule";
    document.querySelectorAll("#mode-group .tbtn").forEach(b => b.classList.toggle("active", b.dataset.wmode === state.workspace_mode));
    document.getElementById("doc-type-badge").textContent = state.models.length > 1 ? "🧵 多模型空间" : (isSchedule ? "📅 3D 计划" : (state.doc_type || "🏛 3D 结构"));
  }}
  syncModeUI();

  document.querySelectorAll("#mode-group .tbtn").forEach(btn => {{
    btn.addEventListener("click", () => {{
      if (state.workspace_mode === btn.dataset.wmode) return;
      pushHistory(); state.workspace_mode = btn.dataset.wmode;
      autoLayout(true); syncModeUI(); setCameraView("iso", focusedModelIdx); persistState(); rebuildAll();
    }});
  }});

  function reorderOrMergeLayerChip(srcIdx, dstIdx, mode) {{
    if (srcIdx === dstIdx || srcIdx < 0 || dstIdx < 0) return;
    ensureLayerRows();
    const src = state.layers[srcIdx];
    const dst = state.layers[dstIdx];
    if (!src || !dst) return;
    pushHistory();
    if (mode === "merge") {{
      // Place both layers side-by-side on the EXACT same 3D elevation row!
      src.row = dst.row;
      src.row_order = (dst.row_order || 0) + 1;
    }} else {{
      // Reorder src into its own elevation row before or after dst
      const targetRow = dst.row;
      if (mode === "before") {{
        state.layers.forEach((l, i) => {{ if (i !== srcIdx && l.row >= targetRow) l.row += 1; }});
        src.row = targetRow;
      }} else {{
        state.layers.forEach((l, i) => {{ if (i !== srcIdx && l.row > targetRow) l.row += 1; }});
        src.row = targetRow + 1;
      }}
      src.row_order = 0;
    }}
    normalizeLayerRows();
    autoLayout(true);
    persistState();
    refreshLayerDependents();
  }}

  function buildLayerChips() {{
    normalizeLayerRows();
    const wrap = document.getElementById("layer-chips"); wrap.innerHTML = "";
    const totalRows = getTotalLayerRows();

    const makeChip = (li) => {{
      const lyr = state.layers[li];
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "layer-chip" + (layerVisible[li] ? "" : " off");
      btn.dataset.layerIdx = String(li);
      btn.title = "点击编辑层级信息 · 按住拖动排序或叠放为同一层";
      const swatch = document.createElement("span");
      swatch.className = "sw";
      swatch.style.backgroundColor = lyr.color;
      btn.append(swatch, `${{lyr.id}} ${{lyr.name}}`);

      // Pointer drag-to-sort / drop-center-to-merge, click-to-edit!
      btn.addEventListener("pointerdown", e => {{
        if (e.button !== 0) return;
        e.stopPropagation();
        const startX = e.clientX, startY = e.clientY;
        let dragging = false;
        let targetEl = null, targetIdx = -1, dropMode = "";

        const clearIndicators = () => {{
          wrap.querySelectorAll(".layer-chip").forEach(c => c.classList.remove("drop-before", "drop-after", "drop-merge"));
        }};

        const onMove = ev => {{
          if (!dragging && Math.hypot(ev.clientX - startX, ev.clientY - startY) > 6) {{
            dragging = true;
            btn.classList.add("dragging-chip");
          }}
          if (!dragging) return;
          clearIndicators();
          targetEl = null; targetIdx = -1; dropMode = "";
          const elUnder = document.elementFromPoint(ev.clientX, ev.clientY);
          const chip = elUnder && elUnder.closest ? elUnder.closest(".layer-chip") : null;
          if (chip && chip !== btn && chip.dataset.layerIdx !== undefined) {{
            targetEl = chip;
            targetIdx = Number(chip.dataset.layerIdx);
            const r = chip.getBoundingClientRect();
            const ratio = (ev.clientX - r.left) / Math.max(1, r.width);
            if (ratio < 0.28) {{ dropMode = "before"; chip.classList.add("drop-before"); }}
            else if (ratio > 0.72) {{ dropMode = "after"; chip.classList.add("drop-after"); }}
            else {{ dropMode = "merge"; chip.classList.add("drop-merge"); }}
          }}
        }};

        const onUp = () => {{
          window.removeEventListener("pointermove", onMove);
          window.removeEventListener("pointerup", onUp);
          btn.classList.remove("dragging-chip");
          clearIndicators();
          if (dragging && targetIdx >= 0 && dropMode) {{
            reorderOrMergeLayerChip(li, targetIdx, dropMode);
          }} else if (!dragging) {{
            openLayerEditor(li);
          }}
        }};
        window.addEventListener("pointermove", onMove);
        window.addEventListener("pointerup", onUp);
      }});
      return btn;
    }};

    for (let r = 0; r < totalRows; r++) {{
      const inRow = state.layers
        .map((l, idx) => ({{ l, idx }}))
        .filter(x => x.l.row === r)
        .sort((a, b) => (a.l.row_order - b.l.row_order) || (a.idx - b.idx));
      if (!inRow.length) continue;
      if (inRow.length === 1) {{
        wrap.appendChild(makeChip(inRow[0].idx));
      }} else {{
        const grp = document.createElement("span");
        grp.className = "layer-row-group";
        grp.title = "同一高度层的并列层级（拖出边缘可拆分为独立层）";
        inRow.forEach(item => grp.appendChild(makeChip(item.idx)));
        wrap.appendChild(grp);
      }}
    }}

    const addChip = document.createElement("button"); addChip.className = "layer-chip-add"; addChip.textContent = "＋ 层级";
    addChip.addEventListener("click", () => {{ renderLayerManager(); layerModal.classList.add("open"); }});
    wrap.appendChild(addChip);
  }}
  buildLayerChips();

  document.querySelectorAll("#view-group .tbtn").forEach(btn => {{
    btn.addEventListener("click", () => {{ if (presMode) exitPresentation(); setCameraView(btn.dataset.view, btn.dataset.view === "iso" ? -1 : focusedModelIdx); }});
  }});
  document.getElementById("explode-slider").addEventListener("input", e => {{ explodeFactor = Number(e.target.value); camState.desiredTarget.copy(getModelCenterVec(focusedModelIdx)); rebuild3DGeometry(); }});
  document.getElementById("btn-zoom-in").addEventListener("click", () => zoomByFactor(0.76));
  document.getElementById("btn-zoom-out").addEventListener("click", () => zoomByFactor(1.30));
  document.getElementById("btn-zoom-fit").addEventListener("click", () => setCameraView("iso", -1));
  const btnLinkDensity = document.getElementById("btn-link-density");
  function syncLinkDensityBtn() {{
    if (!btnLinkDensity) return;
    if (linkDensity === "backbone") {{ btnLinkDensity.textContent = "🧭 主干脉络"; btnLinkDensity.classList.add("active"); }}
    else if (linkDensity === "all") {{ btnLinkDensity.textContent = "🧭 全部连线"; btnLinkDensity.classList.remove("active"); }}
    else {{ btnLinkDensity.textContent = "🧭 仅看选中"; btnLinkDensity.classList.add("active"); }}
  }}
  syncLinkDensityBtn();
  btnLinkDensity.addEventListener("click", () => {{
    linkDensity = linkDensity === "backbone" ? "all" : (linkDensity === "all" ? "selected" : "backbone");
    syncLinkDensityBtn();
    rebuildAll();
  }});
  document.getElementById("btn-only-pinned").addEventListener("click", () => {{ onlyPinned = !onlyPinned; document.getElementById("btn-only-pinned").classList.toggle("star-active", onlyPinned); rebuildAll(); }});
  document.getElementById("btn-diag").addEventListener("click", () => {{ diagMode = !diagMode; document.getElementById("btn-diag").classList.toggle("diag-active", diagMode); rebuildAll(); }});
  document.getElementById("btn-close-diag").addEventListener("click", () => {{ diagMode = false; document.getElementById("btn-diag").classList.remove("diag-active"); rebuildAll(); }});

  document.getElementById("btn-theme").addEventListener("click", () => {{
    state.theme = (state.theme === "dark") ? "light" : "dark";
    applyThemeClass(); syncSceneTheme(); persistState(); rebuildAll();
  }});
  document.getElementById("btn-reset-save").addEventListener("click", () => {{
    if (!window.confirm("确定清空本地自动保存并恢复初始示例吗？")) return;
    try {{ localStorage.removeItem(STORAGE_KEY); }} catch (e) {{}}
    pushHistory();
    state = JSON.parse(JSON.stringify(INITIAL_BP));
    towerYaw = state.models.map(() => 0);
    towerDesiredYaw = towerYaw.slice();
    focusedModelIdx = -1; selectedId = null; closeInspector();
    syncLayerVisLength(); applyThemeClass(); syncSceneTheme(); syncModeUI(); syncTitleUI();
    autoLayout(true); populateSelectors(); buildLayerChips(); setCameraView("iso", -1); rebuildAll();
  }});

  document.getElementById("btn-undo").addEventListener("click", undo);
  document.getElementById("btn-redo").addEventListener("click", redo);
  document.getElementById("btn-add-node").addEventListener("click", () => {{
    pushHistory();
    const selNode = selectedId ? state.nodes.find(n => n.id === selectedId) : null;
    const targetMod = focusedModelIdx >= 0 ? focusedModelIdx : (selNode ? (selNode.model || 0) : 0);
    const targetLayer = selNode ? selNode.layer : Math.min(1, state.layers.length - 1);
    const newId = "node_" + Date.now().toString(36).slice(-5);
    state.nodes.push({{
      id: newId, title: "新线索节点", summary: "点击右侧编辑内容、模型塔、层级与线索连线",
      model: targetMod, layer: targetLayer, order: 1, weight: 3, status: "待深化",
      metric: "", due: "", pinned: false, source_ref: "", tags: [], points: [],
    }});
    autoLayout(true); selectedId = newId; persistState(); rebuildAll(); openInspector(newId);
  }});

  function exitLinkMode() {{
    linkMode = false; linkSourceId = null;
    linkDragSvg.style.display = "none";
    document.getElementById("btn-link-mode").classList.remove("warn-active");
    document.getElementById("mode-banner").style.display = "none";
  }}
  document.querySelectorAll("#link-banner-presets .mb-swatch").forEach(btn => {{
    btn.addEventListener("click", () => {{
      activeLinkKind = btn.dataset.lkind || "support";
      activeLinkColor = btn.dataset.lcol || "#6B8199";
      syncLinkBannerColorUI();
    }});
  }});
  document.getElementById("btn-link-more-colors").addEventListener("click", ev => {{
    ev.stopPropagation();
    openColorPopover(ev.currentTarget, {{
      value: activeLinkColor,
      onSelect: hex => {{
        if (!hex) return;
        activeLinkColor = hex;
        if (hex.toUpperCase() === "#B8534B") activeLinkKind = "risk";
        else if (hex.toUpperCase() === "#6F8F83") activeLinkKind = "verified";
        else if (hex.toUpperCase() === "#C49A45") activeLinkKind = "hypothesis";
        else activeLinkKind = "support";
        syncLinkBannerColorUI();
      }},
    }});
  }});
  document.getElementById("btn-link-mode").addEventListener("click", () => {{
    if (linkMode) {{ exitLinkMode(); rebuildAll(); }}
    else {{
      linkMode = true; linkSourceId = null;
      syncLinkBannerColorUI();
      document.getElementById("btn-link-mode").classList.add("warn-active");
      document.getElementById("mode-banner-text").textContent = "线索连线：按住节点直线拖出直线、弧线拖出曲线（松手写注释）";
      document.getElementById("mode-banner").style.display = "flex";
    }}
  }});
  document.getElementById("btn-cancel-mode").addEventListener("click", () => {{ exitLinkMode(); rebuildAll(); }});
  document.getElementById("btn-relayout").addEventListener("click", () => {{
    pushHistory();
    state.models.forEach(m => {{ m.posX = null; m.posZ = null; m.yaw = 0; m.axis_off_x = 0; m.axis_off_y = 0; m.axis_off_z = 0; m.axis_scale = 1.0; }});
    state.layers.forEach(l => {{ l.offset_x = 0; l.offset_y = 0; l.offset_z = 0; l.model_offsets = {{}}; }});
    towerYaw = state.models.map(() => 0);
    towerDesiredYaw = towerYaw.slice();
    autoLayout(true); setCameraView("iso", -1); persistState(); rebuildAll();
  }});

  // Presentation Mode (Cycles across parallel towers if multi-model, or pillars if single-model!)
  function buildPresentationSteps() {{
    const steps = [{{ badge: "全局鸟瞰", title: state.title, sub: `共 ${{state.models.length}} 个模型 · ${{state.nodes.length}} 节点`, highlightIds: null, target: getModelCenterVec(-1), radius: computeFitRadius("iso", -1), theta: 0.28, phi: 1.06 }}];
    if (state.models.length > 1) {{
      state.models.forEach((m, mi) => {{
        const mNodes = state.nodes.filter(n => (n.model || 0) === mi);
        steps.push({{
          badge: `${{m.id}} · 独立并行模型`, title: m.name, sub: `含 ${{mNodes.length}} 个节点（单独聚焦该模型塔）`,
          highlightIds: new Set(mNodes.map(n => n.id)),
          target: getModelCenterVec(mi), radius: computeFitRadius("iso", mi), theta: 0.24, phi: 1.05,
        }});
      }});
    }} else if (state.layers.length >= 2) {{
      state.nodes.filter(n => n.layer === 1).sort((a, b) => a.order - b.order).forEach(p => {{
        const sup = state.links.filter(l => l.to === p.id).map(l => l.from);
        steps.push({{ badge: `${{state.layers[1].id}} · 阶段`, title: p.title, sub: p.summary || "", highlightIds: new Set([p.id, ...sup]), target: new THREE.Vector3(p.x * 0.7, 0, p.z), radius: 29, theta: 0.26, phi: 1.08 }});
      }});
    }}
    steps.push({{ badge: "全局收束", title: "回归全部 3D 模型全景", sub: "可继续自由旋转或拉跨模型线索线", highlightIds: null, target: getModelCenterVec(-1), radius: computeFitRadius("iso", -1), theta: 0.28, phi: 1.06 }});
    return steps;
  }}
  function applyPresentationStep(idx) {{
    if (!presSteps.length) return;
    presIdx = (idx + presSteps.length) % presSteps.length;
    const st = presSteps[presIdx];
    presHighlightSet = st.highlightIds;
    camState.desiredTarget.copy(st.target); camState.desiredRadius = st.radius; camState.desiredTheta = st.theta; camState.desiredPhi = st.phi;
    document.getElementById("pres-step-badge").textContent = `第 ${{presIdx + 1}} / ${{presSteps.length}} 步 · ${{st.badge}}`;
    document.getElementById("pres-step-title").textContent = st.title;
    document.getElementById("pres-step-sub").textContent = st.sub;
    rebuildAll();
  }}
  function stopPresAutoplay() {{ if (presTimer) {{ clearInterval(presTimer); presTimer = null; }} document.getElementById("btn-pres-play").textContent = "▶ 自动"; }}
  function enterPresentation() {{ selectedId = null; closeInspector(); presMode = true; presSteps = buildPresentationSteps(); document.getElementById("btn-pres").classList.add("pres-active"); document.getElementById("pres-bar").classList.add("open"); applyPresentationStep(0); }}
  function exitPresentation() {{ stopPresAutoplay(); presMode = false; presHighlightSet = null; document.getElementById("btn-pres").classList.remove("pres-active"); document.getElementById("pres-bar").classList.remove("open"); rebuildAll(); }}
  document.getElementById("btn-pres").addEventListener("click", () => {{ if (presMode) exitPresentation(); else enterPresentation(); }});
  document.getElementById("btn-pres-prev").addEventListener("click", () => {{ stopPresAutoplay(); applyPresentationStep(presIdx - 1); }});
  document.getElementById("btn-pres-next").addEventListener("click", () => {{ stopPresAutoplay(); applyPresentationStep(presIdx + 1); }});
  document.getElementById("btn-pres-exit").addEventListener("click", exitPresentation);
  document.getElementById("btn-pres-play").addEventListener("click", () => {{ if (presTimer) stopPresAutoplay(); else {{ document.getElementById("btn-pres-play").textContent = "⏸ 暂停"; presTimer = setInterval(() => applyPresentationStep(presIdx + 1), 3600); }} }});

  window.addEventListener("keydown", e => {{
    const tag = (document.activeElement && document.activeElement.tagName) || "";
    if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "z") {{ e.preventDefault(); if (e.shiftKey) redo(); else undo(); return; }}
    if (presMode) {{
      if (e.key === "ArrowRight") {{ stopPresAutoplay(); applyPresentationStep(presIdx + 1); }}
      else if (e.key === "ArrowLeft") {{ stopPresAutoplay(); applyPresentationStep(presIdx - 1); }}
      else if (e.key === "Escape") exitPresentation();
      return;
    }}
    if (e.key === "=" || e.key === "+") zoomByFactor(0.78);
    else if (e.key === "-") zoomByFactor(1.28);
    else if (e.key === "0") setCameraView("iso", -1);
  }});

  // ================= EXPORT & DIFF =================
  function computeDiffLines() {{
    const diff = [];
    const fields = {{
      title: "标题", name: "名称", desc: "描述", summary: "摘要", status: "状态", pinned: "重点",
      model: "所属模型", layer: "层级", order: "顺序", weight: "权重", metric: "指标", due: "截止",
      points: "要点", tags: "标签", color: "颜色", source_ref: "出处", source_quote: "摘录",
      source_kind: "证据类型", label: "关系标签", kind: "关系类型", timeline_labels: "时间刻度",
      workspace_mode: "工作模式", theme: "主题", id: "编号", show_axis: "时间轴",
      yaw: "旋转", posX: "横向位置", posZ: "纵深位置",
    }};
    function changedFields(before, after, keys) {{
      return keys.filter(key => JSON.stringify(before[key] ?? "") !== JSON.stringify(after[key] ?? ""))
        .map(key => fields[key]);
    }}
    function compare(before, after, keyOf, nameOf, label, keys) {{
      const initial = new Map(before.map((item, i) => [keyOf(item, i), item]));
      const current = new Map(after.map((item, i) => [keyOf(item, i), item]));
      current.forEach((item, key) => {{
        if (!initial.has(key)) {{ diff.push("+ 新增" + label + " · " + nameOf(item)); return; }}
        const changed = changedFields(initial.get(key), item, keys);
        if (changed.length) diff.push("~ 更新" + label + " · " + nameOf(item) + "（" + changed.join("、") + "）");
      }});
      initial.forEach((item, key) => {{ if (!current.has(key)) diff.push("- 删除" + label + " · " + nameOf(item)); }});
    }}
    const updatedBoard = changedFields(INITIAL_BP, state, ["title", "workspace_mode", "theme", "timeline_labels"]);
    if (updatedBoard.length) diff.push("~ 更新工作台 · " + updatedBoard.join("、"));
    const evidence = ["source_ref", "source_quote", "source_kind"];
    compare(INITIAL_BP.models, state.models, (_, i) => i, m => m.name, "模型",
      ["id", "name", "desc", "color", "timeline_labels", "show_axis", "yaw", "posX", "posZ"]);
    compare(INITIAL_BP.layers, state.layers, (_, i) => i, l => l.name, "层级", ["id", "name", "desc", "color"]);
    compare(INITIAL_BP.nodes, state.nodes, n => n.id, n => n.title, "节点",
      ["title", "summary", "status", "pinned", "model", "layer", "order", "weight", "metric", "due", "points", "tags", ...evidence]);
    const titles = new Map([...INITIAL_BP.nodes, ...state.nodes].map(node => [node.id, node.title]));
    compare(INITIAL_BP.links, state.links, l => JSON.stringify([l.from, l.to]),
      l => (titles.get(l.from) || l.from) + " → " + (titles.get(l.to) || l.to), "连线", ["label", "kind", ...evidence]);
    return diff;
  }}

  function generateMarkdown() {{
    const plain = value => Array.from(String(value ?? ""), char => {{
      if (char === "&") return "&amp;";
      if (char === "<") return "&lt;";
      if (char === ">") return "&gt;";
      const code = char.charCodeAt(0);
      if (code === 10 || code === 13) return " ";
      if ([42, 91, 92, 93, 95, 96].includes(code)) return String.fromCharCode(92) + char;
      return char;
    }}).join("");
    const lines = ["# " + plain(state.title), ""];
    function addEvidence(item) {{
      if (!(item.source_ref || item.source_quote || item.source_kind === "inferred")) return;
      const tag = sourceLabels[item.source_kind] || "待核对";
      const ref = item.source_ref ? " · " + plain(item.source_ref) : "";
      lines.push("  - " + tag + ref);
      if (item.source_quote) lines.push("  - 原文摘录 · “" + plain(item.source_quote) + "”");
    }}
    state.models.forEach((model, mi) => {{
      if (state.models.length > 1) lines.push("## " + plain(model.id) + " · " + plain(model.name), "");
      state.layers.forEach((layer, li) => {{
        const nodes = state.nodes.filter(n => (n.model || 0) === mi && n.layer === li).sort((a, b) => a.order - b.order);
        if (!nodes.length) return;
        lines.push("### " + plain(layer.id) + " · " + plain(layer.name));
        nodes.forEach(node => {{
          const stage = getModelTimeline(mi)[Math.max(0, Math.round(node.order) - 1)] || "阶段 " + node.order;
          const metadata = [state.workspace_mode === "schedule" ? stage : "", node.status, node.metric, node.due].filter(Boolean);
          lines.push("- " + (node.pinned ? "★ " : "") + "**" + plain(node.title) + "**" +
            (metadata.length ? "（" + metadata.map(plain).join(" · ") + "）" : "") + " " + plain(node.summary));
          (node.points || []).forEach(point => lines.push("  - " + plain(point)));
          addEvidence(node);
        }});
        lines.push("");
      }});
    }});
    if (state.links.length) {{
      const titles = new Map(state.nodes.map(node => [node.id, node.title]));
      lines.push("## 依赖关系", "");
      state.links.forEach(link => {{
        lines.push("- " + plain(titles.get(link.from)) + " → " + plain(titles.get(link.to)) + " · " + plain(link.label));
        addEvidence(link);
      }});
      lines.push("");
    }}
    const diff = computeDiffLines();
    if (diff.length) {{
      lines.push("## 本次修改记录", "");
      diff.forEach(line => lines.push("- " + plain(line)));
    }}
    return lines.join(String.fromCharCode(10));
  }}
  function refreshExportPreview() {{
    document.getElementById("exp-tab-md").classList.toggle("active", exportFormat === "md");
    document.getElementById("exp-tab-diff").classList.toggle("active", exportFormat === "diff");
    document.getElementById("exp-tab-json").classList.toggle("active", exportFormat === "json");
    document.getElementById("export-preview").textContent = exportFormat === "md" ? generateMarkdown() : (exportFormat === "json" ? JSON.stringify(state, null, 2) : (computeDiffLines().join("\\n") || "暂无改动。"));
  }}
  document.getElementById("btn-export").addEventListener("click", () => {{ refreshExportPreview(); document.getElementById("export-modal").classList.add("open"); }});
  document.getElementById("btn-close-export").addEventListener("click", () => document.getElementById("export-modal").classList.remove("open"));
  document.getElementById("exp-tab-md").addEventListener("click", () => {{ exportFormat = "md"; refreshExportPreview(); }});
  document.getElementById("exp-tab-diff").addEventListener("click", () => {{ exportFormat = "diff"; refreshExportPreview(); }});
  document.getElementById("exp-tab-json").addEventListener("click", () => {{ exportFormat = "json"; refreshExportPreview(); }});
  document.getElementById("btn-copy-export").addEventListener("click", async () => {{ try {{ await navigator.clipboard.writeText(document.getElementById("export-preview").textContent); }} catch (e) {{}} }});
  document.getElementById("btn-download-export").addEventListener("click", () => {{
    const blob = new Blob([document.getElementById("export-preview").textContent], {{ type: "text/plain;charset=utf-8" }});
    const url = URL.createObjectURL(blob); const a = document.createElement("a"); a.href = url; a.download = `${{(state.title || "spatial").slice(0, 24)}}.${{exportFormat === "json" ? "json" : "md"}}`; a.click(); URL.revokeObjectURL(url);
  }});

  function buildOfflineHTML(blueprint, view) {{
    const newId = globalThis.crypto?.randomUUID?.() || Date.now().toString(36) + Math.random().toString(36).slice(2);
    const start = '<script id="morph-blueprint" type="application/json">';
    const contentStart = initialHtml.indexOf(start) + start.length;
    const end = initialHtml.indexOf("<" + "/script>", contentStart);
    const safeJson = JSON.stringify(blueprint).replaceAll("<", String.fromCharCode(92) + "u003c");
    return initialHtml.slice(0, contentStart)
      .replace('data-board-id="' + document.body.dataset.boardId + '"', 'data-board-id="' + newId + '"')
      .replace('data-start-view="' + DEFAULT_VIEW + '"', 'data-start-view="' + view + '"')
      + safeJson + initialHtml.slice(end);
  }}

  document.getElementById("btn-download-html-snapshot").addEventListener("click", () => {{
    const html = buildOfflineHTML(cloneState(), "3d");
    const url = URL.createObjectURL(new Blob([html], {{ type: "text/html;charset=utf-8" }}));
    const link = document.createElement("a");
    link.href = url;
    link.download = (state.title || "morphui").slice(0, 40) + ".html";
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 30000);
  }});

  function rebuildAll() {{
    rebuild3DGeometry();
    rebuildOverlayDOM();
  }}

  // ================= IDLE-SLEEP 60FPS RENDER LOOP (0% CPU/GPU WHEN AT REST!) =================
  const projVec = new THREE.Vector3();
  const clock = new THREE.Clock();

  function projectToScreen(worldPos) {{
    projVec.copy(worldPos).project(camera);
    const visible = projVec.z < 1.0 && projVec.z > -1.0;
    return {{
      x: (projVec.x * 0.5 + 0.5) * window.innerWidth,
      y: (-projVec.y * 0.5 + 0.5) * window.innerHeight,
      dist: camera.position.distanceTo(worldPos),
      ndcZ: projVec.z,
      visible
    }};
  }}

  function animate() {{
    if (!renderer) {{ rafActive = false; return; }}
    const dt = Math.min(clock.getDelta(), 0.05);
    const damp = 1 - Math.exp(-13.5 * dt);

    const dTheta = camState.desiredTheta - camState.theta;
    const dPhi = camState.desiredPhi - camState.phi;
    const dRadius = camState.desiredRadius - camState.radius;
    const dTarget = camState.target.distanceTo(camState.desiredTarget);

    camState.theta += dTheta * damp;
    camState.phi += dPhi * damp;
    camState.radius += dRadius * damp;
    camState.target.lerp(camState.desiredTarget, damp);

    // Smooth per-tower independent Y-axis rotation + live cross-tower clue thread follow!
    let anyTowerSpinning = false;
    for (let mi = 0; mi < state.models.length; mi++) {{
      const dy = (towerDesiredYaw[mi] || 0) - (towerYaw[mi] || 0);
      if (Math.abs(dy) > 0.0006) {{
        anyTowerSpinning = true;
        towerYaw[mi] = (towerYaw[mi] || 0) + dy * damp;
        if (towerDeckGroups[mi]) towerDeckGroups[mi].rotation.y = towerYaw[mi];
        if (towerAnchorGroups[mi]) towerAnchorGroups[mi].rotation.y = towerYaw[mi];
      }}
    }}
    if (anyTowerSpinning) {{
      rebuildLinksOnly();
      // Sync live link label positions without recreating DOM
      linkTagEls.forEach((item, idx) => {{
        if (linkMidpointsForLabels[idx]) item.pos = linkMidpointsForLabels[idx].pos;
      }});
    }}

    const sinPhi = Math.sin(camState.phi);
    camera.position.set(
      camState.target.x + camState.radius * sinPhi * Math.sin(camState.theta),
      camState.target.y + camState.radius * Math.cos(camState.phi),
      camState.target.z + camState.radius * sinPhi * Math.cos(camState.theta)
    );
    camera.lookAt(camState.target);
    renderer.render(scene, camera);

    // Project Parallel Tower Header Pills (follow live tower position & spin!)
    towerAnchorsForLabels.forEach(item => {{
      const el = towerTagEls.get(item.modelIdx); if (!el) return;
      const wp = getTowerLocalToWorld(item.modelIdx, item.localX, item.worldY, item.localZ);
      const p = projectToScreen(wp);
      if (!p.visible) {{ el.style.display = "none"; return; }}
      el.style.display = "inline-flex";
      el.style.left = Math.max(100, Math.min(window.innerWidth - 100, p.x)) + "px";
      el.style.top = Math.max(82, Math.min(window.innerHeight - 95, p.y)) + "px";
      el.style.zIndex = "8900";
    }});

    timeTickEls.forEach(entry => {{
      const it = entry.item;
      const wp = getTowerLocalToWorld(it.modelIdx || 0, it.localX, it.worldY, it.localZ);
      const p = projectToScreen(wp);
      if (!p.visible) {{ entry.el.style.display = "none"; return; }}
      entry.el.style.display = "inline-flex";
      entry.el.style.left = Math.max(46, Math.min(window.innerWidth - 46, p.x)) + "px";
      entry.el.style.top = Math.max(84, Math.min(window.innerHeight - 102, p.y)) + "px";
      entry.el.style.zIndex = "30";
    }});

    // Adaptive semantic zoom ratio relative to overview fit radius:
    // Overview (~1.0) = compact cards & hidden line labels;
    // Slight zoom-in (<= 0.86) = line annotations appear FIRST;
    // Moderate zoom-in (<= 0.74) = full card details expand!
    const overviewFit = Math.max(24, computeFitRadius("iso", focusedModelIdx));
    const zoomRatio = camState.radius / overviewFit;
    const showLineLabels = zoomRatio <= 0.80;
    const compactCardsByZoom = zoomRatio > 0.70;

    linkTagEls.forEach(item => {{
      const p = projectToScreen(item.pos);
      const isEditingThis = editingLinkRef && item.linkRef === editingLinkRef;
      if (!p.visible || (!isEditingThis && !showLineLabels && p.dist > 34)) {{
        item.el.style.display = "none";
        return;
      }}
      item.el.style.display = "block";
      item.el.style.left = p.x + "px";
      item.el.style.top = p.y + "px";
      item.el.style.zIndex = "8800";
    }});

    // Exact camera view-space depth sorting (ndcZ: smaller = strictly closer to camera!)
    // Prevents back panels from EVER occluding closer front panels during 360° rotation!
    const depthSorted = [];

    deckAnchorsForLabels.forEach(item => {{
      const el = layerTagEls.get(item.layerIdx); if (!el) return;
      const wp = getTowerLocalToWorld(item.modelIdx || 0, item.localX, item.worldY, item.localZ);
      const p = projectToScreen(wp);
      if (!p.visible) {{ el.style.display = "none"; return; }}
      el.style.display = "flex";
      el.style.left = Math.max(14, Math.min(window.innerWidth - 210, p.x)) + "px";
      el.style.top = Math.max(85, Math.min(window.innerHeight - 85, p.y)) + "px";
      depthSorted.push({{ el, ndcZ: p.ndcZ, dist: p.dist, dragging: false }});
    }});

    state.nodes.forEach(n => {{
      const el = cardEls.get(n.id); if (!el) return;
      const worldPos = getNodeWorldPos(n, 0.65 + n.weight * 0.14);
      const p = projectToScreen(worldPos);
      if (!p.visible) {{ el.style.display = "none"; return; }}
      el.style.display = "block";
      el.classList.toggle("zoom-compact", compactCardsByZoom && p.dist > 28);
      const scale = Math.max(0.56, Math.min(1.06, 30 / Math.max(15, p.dist)));
      el.style.transform = `translate3d(${{p.x.toFixed(1)}}px, ${{p.y.toFixed(1)}}px, 0) translate(-50%, -56%) scale(${{scale.toFixed(3)}})`;
      depthSorted.push({{ el, ndcZ: p.ndcZ, dist: p.dist, dragging: el.classList.contains("dragging") }});
    }});

    // Sort farthest (largest ndcZ) -> closest (smallest ndcZ), assign strictly unique monotonic z-index
    depthSorted.sort((a, b) => (b.ndcZ - a.ndcZ) || (b.dist - a.dist));
    for (let i = 0; i < depthSorted.length; i++) {{
      const item = depthSorted[i];
      if (!item.dragging) {{
        item.el.style.zIndex = String(100 + i * 2);
      }}
    }}

    // Idle-sleep check: stop RAF completely when camera & all towers have settled (0% GPU/CPU at rest!)
    const settled = Math.abs(dTheta) < 0.0005 && Math.abs(dPhi) < 0.0005 && Math.abs(dRadius) < 0.01 && dTarget < 0.01 && !anyTowerSpinning;
    if (settled && !isOrbiting && !isPanning && !needsRender) {{
      rafActive = false;
      return;
    }}
    needsRender = false;
    requestAnimationFrame(animate);
  }}
  rebuildAll();

  window.addEventListener("resize", () => {{
    camera.aspect = window.innerWidth / window.innerHeight;
    camera.updateProjectionMatrix();
    renderer?.setSize(window.innerWidth, window.innerHeight);
    syncInspectorBounds();
    wakeRender();
  }});
}})();
</script>
</body>
</html>"""


def main():
    parser = argparse.ArgumentParser(description="Compile Spatial Blueprint JSON into a v4 Multi-Model 3D Workbench HTML")
    parser.add_argument("--blueprint", required=True, help="Path to blueprint JSON file")
    parser.add_argument("--output", required=True, help="Path to output standalone HTML file")
    parser.add_argument("--view", choices=("3d", "2d"), default="3d", help="Starting view")
    args = parser.parse_args()
    try:
        with open(args.blueprint, "r", encoding="utf-8") as f:
            bp = json.load(f)
        out_html = render_spatial_3d(bp, default_view=args.view)
    except (OSError, ValueError) as exc:
        parser.exit(2, f"蓝图编译失败：{exc}\n")
    os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
    with open(args.output, "w", encoding="utf-8") as f:
        f.write(out_html)
    print(f"Rendered v4 Multi-Model 3D Workbench -> {args.output} ({len(out_html):,} bytes)")


if __name__ == "__main__":
    main()
