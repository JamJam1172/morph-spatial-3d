# -*- coding: utf-8 -*-
"""
Security sanitizer, Self-Healing error bridge, and automated Layout Overflow Auditor
for sandboxed iframe rendering (supports both Interactive UI & Chinese Infographic Poster modes).
"""
import re
from typing import Dict, List, Tuple

BRIDGE_SCRIPT = """
<script>
(function() {
  if (window.__MORPH_BRIDGE_INSTALLED__) return;
  window.__MORPH_BRIDGE_INSTALLED__ = true;
  window.onerror = function(message, source, lineno, colno, error) {
    try {
      window.parent.postMessage({
        type: "MORPH_ERROR",
        message: String(message || "Runtime Error"),
        line: lineno || 0,
        col: colno || 0,
        stack: error && error.stack ? String(error.stack).slice(0, 600) : ""
      }, "*");
    } catch (e) {}
    return false;
  };
  window.addEventListener("unhandledrejection", function(event) {
    try {
      window.parent.postMessage({
        type: "MORPH_ERROR",
        message: "UnhandledRejection: " + String(event.reason || "Unknown"),
        line: 0,
        col: 0,
        stack: ""
      }, "*");
    } catch (e) {}
  });
  var interacted = false;
  window.addEventListener("input", function() {
    if (!interacted) {
      interacted = true;
      try { window.parent.postMessage({ type: "MORPH_INTERACTION" }, "*"); } catch (e) {}
    }
  }, true);
  window.addEventListener("DOMContentLoaded", function() {
    setTimeout(function() {
      try {
        var docEl = document.documentElement;
        var poster = document.getElementById("poster-canvas");
        var target = poster || docEl;
        var overflowX = target.scrollWidth > (target.clientWidth + 4);
        var bodyLen = (document.body && document.body.innerText) ? document.body.innerText.trim().length : 0;
        window.parent.postMessage({
          type: "MORPH_LAYOUT_AUDIT",
          overflowX: overflowX,
          scrollWidth: target.scrollWidth,
          clientWidth: target.clientWidth,
          bodyLen: bodyLen,
          isPoster: Boolean(poster)
        }, "*");
      } catch (e) {}
    }, 120);
  });
})();
</script>
"""


def strip_markdown_fences(raw_text: str) -> str:
    """Remove ```html ... ``` or ```json ... ``` markdown fences safely."""
    text = (raw_text or "").strip()
    fence_match = re.search(r"```(?:html|json|HTML|JSON)?\s*\n([\s\S]*?)\n```", text)
    if fence_match:
        return fence_match.group(1).strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if len(lines) >= 2 and lines[-1].strip().startswith("```"):
            return "\n".join(lines[1:-1]).strip()
    return text


def strip_external_cdns(html: str) -> Tuple[str, List[str]]:
    """Block external <script src="http..."> and <link href="http..."> to guarantee zero-CDN offline stability."""
    removed = []

    def _repl_script(m):
        removed.append(m.group(0)[:100])
        return "<!-- blocked external script -->"

    def _repl_link(m):
        removed.append(m.group(0)[:100])
        return "<!-- blocked external stylesheet -->"

    cleaned = re.sub(r'<script[^>]+src=["\']https?://[^"\']+["\'][^>]*>\s*</script>', _repl_script, html, flags=re.I)
    cleaned = re.sub(r'<link[^>]+href=["\']https?://[^"\']+["\'][^>]*>', _repl_link, cleaned, flags=re.I)
    return cleaned, removed


def inject_sandbox_bridge(raw_html: str) -> Dict:
    """
    Clean raw LLM HTML output, strip external CDNs, and inject the Self-Healing & Layout Audit bridge.
    """
    html = strip_markdown_fences(raw_html)
    html, blocked_cdns = strip_external_cdns(html)

    lower = html.lower()
    valid_structure = ("<html" in lower or "<body" in lower or "<div" in lower)

    if "<head>" in lower:
        idx = lower.find("<head>") + len("<head>")
        html = html[:idx] + "\n" + BRIDGE_SCRIPT + "\n" + html[idx:]
    elif "<html" in lower:
        m = re.search(r"<html[^>]*>", html, flags=re.I)
        if m:
            idx = m.end()
            html = html[:idx] + "\n<head>" + BRIDGE_SCRIPT + "</head>\n" + html[idx:]
        else:
            html = BRIDGE_SCRIPT + "\n" + html
    else:
        html = f"<!DOCTYPE html><html lang='zh-CN'><head><meta charset='UTF-8'>{BRIDGE_SCRIPT}</head><body>{html}</body></html>"

    return {
        "html": html,
        "blocked_cdns": blocked_cdns,
        "valid_structure": valid_structure,
    }
