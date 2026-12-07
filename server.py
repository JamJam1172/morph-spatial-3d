#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MorphUI Spatial Studio — Zero-dependency multi-threaded web server (Route B).
Run locally: python3 server.py
Open: http://127.0.0.1:8000
Direct full-screen demos:
  - http://127.0.0.1:8000/demo/thesis-3d
  - http://127.0.0.1:8000/demo/product-bp-3d
"""
import base64
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

from backend.engine import MorphUIEngine
from backend.presets import PRESETS
from backend.telemetry import TelemetryStore
from skill.scripts.parse_input import parse_file_bytes
from skill.scripts.render_morph import render_spatial_3d

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
FRONTEND_INDEX = os.path.join(BASE_DIR, "frontend", "index.html")
DB_PATH = os.path.join(BASE_DIR, "data", "morph_analytics.db")
MAX_REQUEST_BYTES = 20 * 1024 * 1024

engine = MorphUIEngine(env_path=os.path.join(BASE_DIR, ".env"))
telemetry = TelemetryStore(DB_PATH)


class MorphHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        return  # Keep console clean

    def _send_html(self, html_str: str, status: int = 200, *, isolate: bool = False):
        data = html_str.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        if isolate:
            self.send_header("Content-Security-Policy", "sandbox allow-scripts; default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data: blob:")
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _send_json(self, payload, status=200):
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _read_json(self):
        length = int(self.headers.get("Content-Length", "0") or "0")
        if length <= 0:
            return {}
        if length > MAX_REQUEST_BYTES:
            raise OverflowError("请求超过 20 MiB")
        raw = self.rfile.read(length).decode("utf-8")
        body = json.loads(raw)
        if not isinstance(body, dict):
            raise ValueError("JSON 请求必须是对象")
        return body

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path in ("/", "/index.html"):
            with open(FRONTEND_INDEX, "r", encoding="utf-8") as f:
                self._send_html(f.read())
            return

        # Direct full-screen 3D demos served directly from compiled presets
        demo_map = {
            "/demo/parallel-3d": "parallel_clueboard_3d",
            "/demo/thesis-3d": "thesis_spatial_3d",
            "/demo/workplan-3d": "workplan_spatial_3d",
            "/demo/product-bp-3d": "product_bp_spatial_3d",
        }
        if parsed.path in demo_map:
            pid = demo_map[parsed.path]
            preset = next((p for p in PRESETS if p["id"] == pid), PRESETS[0])
            self._send_html(preset["html"])
            return

        if parsed.path == "/demo/sister-thesis-3d":
            st_file = os.path.join(BASE_DIR, "skill", "examples", "sister_thesis_6ch.html")
            if os.path.exists(st_file):
                with open(st_file, "r", encoding="utf-8") as f:
                    self._send_html(f.read())
                return

        if parsed.path == "/demo/sba-bp-3d":
            sba_file = os.path.join(BASE_DIR, "skill", "examples", "sba_bp_3d.html")
            if os.path.exists(sba_file):
                with open(sba_file, "r", encoding="utf-8") as f:
                    self._send_html(f.read())
                return

        if parsed.path.startswith("/demo/ab/"):
            fname = os.path.basename(parsed.path)
            ab_file = os.path.join(BASE_DIR, "eval", "ab_outputs", fname)
            if fname.endswith(".html") and os.path.exists(ab_file):
                with open(ab_file, "r", encoding="utf-8") as f:
                    self._send_html(f.read(), isolate=True)
                return

        if parsed.path.startswith("/demo/compare/"):
            fname = os.path.basename(parsed.path)
            cmp_file = os.path.join(BASE_DIR, "eval", "compare_outputs", fname)
            if fname.endswith(".html") and os.path.exists(cmp_file):
                with open(cmp_file, "r", encoding="utf-8") as f:
                    self._send_html(f.read())
                return

        if parsed.path == "/api/presets":
            self._send_json({
                "llm_configured": engine.is_configured(),
                "model": engine.model,
                "presets": PRESETS,
            })
            return

        if parsed.path == "/api/analytics":
            self._send_json(telemetry.get_summary())
            return

        self._send_json({"error": "Not Found"}, status=404)

    def do_POST(self):
        parsed = urlparse(self.path)
        try:
            body = self._read_json()
        except OverflowError as exc:
            self._send_json({"error": str(exc)}, status=413)
            return
        except (UnicodeError, ValueError):
            self._send_json({"error": "无效的 JSON 请求"}, status=400)
            return

        session_id = str(body.get("session_id") or "anon")

        if parsed.path == "/api/track":
            telemetry.log_event(
                session_id=session_id,
                event_type=str(body.get("event_type") or "unknown"),
                preset_id=str(body.get("preset_id") or ""),
            )
            self._send_json({"ok": True})
            return

        if parsed.path == "/api/feedback":
            telemetry.log_event(
                session_id=session_id,
                event_type="voc_feedback",
                feedback_score=int(body.get("score") or 0),
                feedback_text=str(body.get("text") or ""),
            )
            self._send_json({"ok": True})
            return

        if parsed.path == "/api/parse_file":
            filename = str(body.get("filename") or "upload.txt")
            b64 = str(body.get("content_base64") or "")
            try:
                raw = base64.b64decode(b64, validate=True)
                res = parse_file_bytes(filename, raw, include_chunks=True)
                telemetry.log_event(session_id=session_id, event_type="file_upload", preset_id=res.get("kind", ""))
                if res["status"] != "ok":
                    self._send_json({**res, "error": res.get("message", "文件没有可读取内容")}, status=422)
                else:
                    if not res.get("truncated"):
                        res.pop("chunks", None)
                    self._send_json(res)
            except (ValueError, TypeError) as e:
                self._send_json({"error": f"文件解析失败: {e}"}, status=400)
            return

        if parsed.path == "/api/render_blueprint":
            try:
                html = render_spatial_3d(body.get("blueprint"), default_view=body.get("view", "3d"))
                self._send_json({"html": html})
            except ValueError as e:
                self._send_json({"error": str(e)}, status=422)
            return

        if parsed.path == "/api/generate":
            user_text = str(body.get("prompt") or "").strip()
            if not user_text:
                self._send_json({"error": "请上传办公文档或输入要拆解的论文/项目/商业计划内容"}, status=400)
                return
            try:
                res = engine.generate_app(user_text, mode="spatial3d")
                telemetry.log_event(
                    session_id=session_id,
                    event_type="generate",
                    preset_id="spatial3d",
                    latency_ms=res["latency_ms"],
                    success=True,
                    prompt_tokens=res["prompt_tokens"],
                    completion_tokens=res["completion_tokens"],
                )
                self._send_json(res)
            except Exception as e:
                telemetry.log_event(session_id=session_id, event_type="generate", preset_id="spatial3d", success=False)
                self._send_json({"error": str(e)}, status=500)
            return

        if parsed.path == "/api/refine":
            current_html = str(body.get("html") or "")
            instruction = str(body.get("instruction") or "").strip()
            blueprint = body.get("blueprint")
            if not instruction:
                self._send_json({"error": "请输入微调指令"}, status=400)
                return
            try:
                res = engine.refine_app(current_html, instruction, blueprint, view=body.get("view", "3d"))
                telemetry.log_event(
                    session_id=session_id,
                    event_type="refine",
                    latency_ms=res["latency_ms"],
                    success=True,
                    prompt_tokens=res["prompt_tokens"],
                    completion_tokens=res["completion_tokens"],
                )
                self._send_json(res)
            except Exception as e:
                self._send_json({"error": str(e)}, status=500)
            return

        self._send_json({"error": "Not Found"}, status=404)


def run():
    port = int(os.environ.get("PORT", "8000"))
    ThreadingHTTPServer.allow_reuse_address = True
    host = os.environ.get("MORPH_HOST", "127.0.0.1")
    server = ThreadingHTTPServer((host, port), MorphHandler)
    print(f"🚀 MorphUI 3D Spatial Structure Workbench listening on {host}:{port}")
    print(f"   Full-screen Parallel Demo : http://127.0.0.1:{port}/demo/parallel-3d")
    print(f"   Full-screen Thesis Demo   : http://127.0.0.1:{port}/demo/thesis-3d")
    print(f"   Full-screen WorkPlan Demo : http://127.0.0.1:{port}/demo/workplan-3d")
    print(f"   Full-screen BP/PRD Demo   : http://127.0.0.1:{port}/demo/product-bp-3d")
    print(f"   LLM API configured      : {engine.is_configured()} (model: {engine.model})")
    server.serve_forever()


if __name__ == "__main__":
    run()
