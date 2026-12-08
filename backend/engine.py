# -*- coding: utf-8 -*-
"""
Zero-dependency OpenAI-compatible 3D Spatial Structure Workbench Engine (Route B):
  Step 1: Asymmetric Content-Driven Spatial Blueprint JSON modeling (LLM)
  Step 2: Deterministic Zero-Error 3D Architectural Workbench Compilation (render_spatial_3d)
  Step 3: Conversational Blueprint Refinement (refine_blueprint -> instant recompile)
"""
import json
import os
import re
import ssl
import time
import urllib.error
import urllib.request
from typing import Dict, Optional, Tuple

from backend.prompts import REFINE_BLUEPRINT_PROMPT, SPATIAL_3D_BLUEPRINT_PROMPT
from backend.sandbox_injector import strip_markdown_fences
from skill.scripts.blueprint import validate_blueprint
from skill.scripts.render_morph import render_spatial_3d


def load_dotenv(env_path: str):
    if not os.path.exists(env_path):
        return
    with open(env_path, "r", encoding="utf-8") as f:
        for line in f:
            s = line.strip()
            if not s or s.startswith("#") or "=" not in s:
                continue
            k, v = s.split("=", 1)
            k = k.strip()
            v = v.strip().strip('"').strip("'")
            if k and k not in os.environ:
                os.environ[k] = v


class MorphUIEngine:
    def __init__(self, env_path: Optional[str] = None):
        if env_path:
            load_dotenv(env_path)
        self.api_key = os.environ.get("LLM_API_KEY", "").strip()
        self.base_url = os.environ.get("LLM_BASE_URL", "https://api.moonshot.cn/v1").rstrip("/")
        self.model = os.environ.get("LLM_MODEL", "kimi-k3.1-pro").strip()
        self.timeout = int(os.environ.get("LLM_TIMEOUT", "90"))

    def is_configured(self) -> bool:
        return bool(self.api_key and self.api_key != "your_api_key_here")

    def _parse_json_lenient(self, raw_text: str) -> Dict:
        cleaned = strip_markdown_fences(raw_text)
        try:
            return json.loads(cleaned)
        except json.JSONDecodeError:
            repaired = re.sub(r",\s*([}\]])", r"\1", cleaned)
            start = repaired.find("{")
            end = repaired.rfind("}")
            if start != -1 and end > start:
                repaired = repaired[start:end + 1]
            return json.loads(repaired)

    def _chat(self, system_prompt: str, user_prompt: str, temperature: float = 0.3, max_tokens: int = 2400, json_mode: bool = False) -> Tuple[str, Dict]:
        if not self.is_configured():
            raise RuntimeError("未检测到 LLM_API_KEY。请复制 .env.example 为 .env 并填入 API Key（内置论文与商业计划 3D 示范无需 Key 即可直接体验与编辑）。")

        url = f"{self.base_url}/chat/completions"
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": True,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        if "kimi" in self.model.lower():
            payload["temperature"] = 1
            payload["max_tokens"] = max(max_tokens, 12000)

        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=data,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            },
            method="POST",
        )
        ctx = ssl.create_default_context()

        t0 = time.time()
        chunks = []
        usage = {}
        try:
            with urllib.request.urlopen(req, timeout=self.timeout, context=ctx) as resp:
                for raw_line in resp:
                    line = raw_line.decode("utf-8", errors="ignore").strip()
                    if not line or not line.startswith("data:"):
                        continue
                    data_str = line[5:].strip()
                    if data_str == "[DONE]":
                        break
                    try:
                        evt = json.loads(data_str)
                    except Exception:
                        continue
                    if isinstance(evt.get("usage"), dict):
                        usage = evt["usage"]
                    choices = evt.get("choices") or []
                    if choices:
                        delta = choices[0].get("delta") or {}
                        c = delta.get("content")
                        if c:
                            chunks.append(c)
                        if isinstance(choices[0].get("usage"), dict):
                            usage = choices[0]["usage"]
        except urllib.error.HTTPError as e:
            err_body = e.read().decode("utf-8", errors="ignore")[:300]
            raise RuntimeError(f"模型 API 请求失败 (HTTP {e.code}): {err_body}")
        except Exception as e:
            raise RuntimeError(f"模型 API 连接异常: {e}")

        elapsed_ms = int((time.time() - t0) * 1000)
        content = "".join(chunks).strip()
        meta = {
            "latency_ms": elapsed_ms,
            "prompt_tokens": int(usage.get("prompt_tokens", 0)),
            "completion_tokens": int(usage.get("completion_tokens", 0)),
        }
        return content, meta

    def generate_app(self, user_text: str, mode: str = "spatial3d") -> Dict:
        """Analyze document/text into an asymmetric 3D Spatial Blueprint JSON and compile deterministically."""
        t0 = time.time()
        bp_raw, bp_meta = self._chat(
            SPATIAL_3D_BLUEPRINT_PROMPT,
            f"请深入阅读以下文档/需求，严格按真实逻辑层级、行文顺序与重要权重拆解为非对称 3D 空间结构蓝图 JSON：\n\n{user_text}",
            temperature=0.3,
            max_tokens=2400,
            json_mode=True,
        )
        try:
            blueprint = self._parse_json_lenient(bp_raw)
        except json.JSONDecodeError as e:
            raise RuntimeError(f"模型返回的空间结构 JSON 解析失败，请重试：{e}")

        # Coerce common LLM synonym values for link.kind before strict schema validation
        valid_kinds = {"support", "risk", "verified", "hypothesis"}
        kind_aliases = {
            "risk": "risk", "warning": "risk", "blocker": "risk", "conflict": "risk", "constraint": "risk",
            "verified": "verified", "confirmed": "verified", "proven": "verified", "done": "verified",
            "hypothesis": "hypothesis", "guess": "hypothesis", "unverified": "hypothesis", "speculative": "hypothesis",
        }
        for lk in blueprint.get("links") or []:
            if isinstance(lk, dict):
                k = str(lk.get("kind") or "support").strip().lower()
                lk["kind"] = k if k in valid_kinds else kind_aliases.get(k, "support")

        validate_blueprint(blueprint)
        source = " ".join(user_text.split())
        for item in blueprint.get("nodes", []) + blueprint.get("links", []):
            quote = item.get("source_quote")
            if quote and " ".join(quote.split()) not in source:
                item["source_quote"] = ""
                if item.get("source_kind") == "explicit":
                    item["source_kind"] = "unverified"
        compiled_html = render_spatial_3d(blueprint)
        total_ms = int((time.time() - t0) * 1000)
        return {
            "mode": "spatial3d",
            "blueprint": blueprint,
            "html": compiled_html,
            "blocked_cdns": [],
            "valid_structure": True,
            "latency_ms": total_ms,
            "prompt_tokens": bp_meta["prompt_tokens"],
            "completion_tokens": bp_meta["completion_tokens"],
        }

    def refine_app(self, current_html: str, instruction: str, blueprint: Optional[Dict] = None, *, view: str = "3d") -> Dict:
        """Refine the structured Spatial Blueprint via natural language and recompile cleanly."""
        t0 = time.time()
        validate_blueprint(blueprint)
        bp_str = json.dumps(blueprint, ensure_ascii=False, indent=2)
        prompt = (
            f"【当前 3D 空间结构蓝图 JSON】\n{bp_str}\n\n"
            f"【用户的调整指令】\n{instruction}\n\n"
            f"请直接输出更新后的完整纯 JSON 蓝图。"
        )
        refined_raw, meta = self._chat(REFINE_BLUEPRINT_PROMPT, prompt, temperature=0.3, max_tokens=2400)
        refined_clean = strip_markdown_fences(refined_raw)
        try:
            new_bp = json.loads(refined_clean)
        except json.JSONDecodeError as e:
            raise RuntimeError(f"微调后的蓝图 JSON 解析失败：{e}")

        compiled_html = render_spatial_3d(new_bp, default_view=view)
        return {
            "mode": "spatial3d",
            "blueprint": new_bp,
            "html": compiled_html,
            "blocked_cdns": [],
            "latency_ms": int((time.time() - t0) * 1000),
            "prompt_tokens": meta["prompt_tokens"],
            "completion_tokens": meta["completion_tokens"],
        }
