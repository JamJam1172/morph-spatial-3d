# -*- coding: utf-8 -*-
"""
Lightweight SQLite telemetry & VOC feedback store for real growth funnel tracking.
"""
import os
import sqlite3
from datetime import datetime, timezone, timedelta
from typing import Dict, List, Optional

TZ_CN = timezone(timedelta(hours=8))


def _now_iso() -> str:
    return datetime.now(TZ_CN).strftime("%Y-%m-%d %H:%M:%S")


class TelemetryStore:
    def __init__(self, db_path: str):
        self.db_path = db_path
        os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
        self._init_db()

    def _connect(self):
        return sqlite3.connect(self.db_path)

    def _init_db(self):
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    preset_id TEXT DEFAULT '',
                    latency_ms INTEGER DEFAULT 0,
                    repair_count INTEGER DEFAULT 0,
                    success INTEGER DEFAULT 1,
                    prompt_tokens INTEGER DEFAULT 0,
                    completion_tokens INTEGER DEFAULT 0,
                    feedback_score INTEGER DEFAULT 0,
                    feedback_text TEXT DEFAULT '',
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def log_event(
        self,
        session_id: str,
        event_type: str,
        preset_id: str = "",
        latency_ms: int = 0,
        repair_count: int = 0,
        success: bool = True,
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
        feedback_score: int = 0,
        feedback_text: str = "",
    ):
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO events (
                    session_id, event_type, preset_id, latency_ms, repair_count,
                    success, prompt_tokens, completion_tokens, feedback_score,
                    feedback_text, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    session_id or "anon",
                    event_type,
                    preset_id or "",
                    int(latency_ms or 0),
                    int(repair_count or 0),
                    1 if success else 0,
                    int(prompt_tokens or 0),
                    int(completion_tokens or 0),
                    int(feedback_score or 0),
                    (feedback_text or "").strip()[:500],
                    _now_iso(),
                ),
            )
            conn.commit()

    def get_summary(self) -> Dict:
        with self._connect() as conn:
            cur = conn.cursor()

            def _distinct_sessions(ev_types: List[str]) -> int:
                placeholders = ",".join("?" for _ in ev_types)
                row = cur.execute(
                    f"SELECT COUNT(DISTINCT session_id) FROM events WHERE event_type IN ({placeholders})",
                    ev_types,
                ).fetchone()
                return int(row[0] or 0)

            uv_total = _distinct_sessions(["page_view", "preset_click", "generate"])
            uv_activated = _distinct_sessions(["preset_click", "generate"])
            uv_interacted = _distinct_sessions(["sandbox_interact"])
            uv_exported = _distinct_sessions(["export_html", "refine"])

            gen_total = cur.execute("SELECT COUNT(*) FROM events WHERE event_type = 'generate'").fetchone()[0] or 0
            gen_first_pass = cur.execute(
                "SELECT COUNT(*) FROM events WHERE event_type = 'generate' AND success = 1 AND repair_count = 0"
            ).fetchone()[0] or 0
            heal_total = cur.execute("SELECT COUNT(*) FROM events WHERE event_type = 'self_heal'").fetchone()[0] or 0
            heal_success = cur.execute(
                "SELECT COUNT(*) FROM events WHERE event_type = 'self_heal' AND success = 1"
            ).fetchone()[0] or 0

            avg_latency_row = cur.execute(
                "SELECT AVG(latency_ms) FROM events WHERE event_type = 'generate' AND latency_ms > 0"
            ).fetchone()
            avg_latency_ms = round(float(avg_latency_row[0] or 0.0), 1)

            fb_rows = cur.execute(
                "SELECT feedback_score, feedback_text, created_at FROM events WHERE event_type = 'voc_feedback' ORDER BY id DESC LIMIT 15"
            ).fetchall()
            fb_scores = [r[0] for r in fb_rows if r[0] > 0]
            positive_rate = round(100.0 * sum(1 for s in fb_scores if s >= 4) / len(fb_scores), 1) if fb_scores else 0.0

            return {
                "funnel": {
                    "uv_total": uv_total,
                    "uv_activated": uv_activated,
                    "uv_interacted": uv_interacted,
                    "uv_exported_or_refined": uv_exported,
                    "activation_rate_pct": round(100.0 * uv_activated / uv_total, 1) if uv_total else 0.0,
                },
                "reliability": {
                    "live_generations": gen_total,
                    "first_pass_success": gen_first_pass,
                    "first_pass_rate_pct": round(100.0 * gen_first_pass / gen_total, 1) if gen_total else 100.0,
                    "self_heal_attempts": heal_total,
                    "self_heal_recovered": heal_success,
                    "avg_latency_ms": avg_latency_ms,
                },
                "voc": {
                    "feedback_count": len(fb_rows),
                    "positive_rate_pct": positive_rate,
                    "recent_feedback": [
                        {"score": r[0], "text": r[1], "created_at": r[2]} for r in fb_rows
                    ],
                },
            }
