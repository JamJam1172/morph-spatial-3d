# 喂给 Codex / Claude Code 的「幻界 MorphUI」分步开发指令

> **项目目录**：`/Users/jamjam/Desktop/gemini/morph-ui-agent`  
> **使用建议**：先阅读同目录的 `01_PRD_幻界MorphUI_v1.0.md`，确认无误后按顺序分 3 轮发给 Codex / Claude Code（或直接让我在当前对话里帮你写完并跑通测试）。

---

## 第 1 轮指令：搭建后端 Generative UI 引擎（蓝图拆解 + UI 生成 + 自动修复 + SQLite 埋点）

```text
请先阅读当前目录下的 `01_PRD_幻界MorphUI_v1.0.md`，严格按照 PRD 规范，用 Python + FastAPI 实现「幻界 MorphUI」的后端核心引擎。

### 工程与安全规范：
1. **模型调用与密钥安全**：
   - 使用 OpenAI 兼容格式调用大模型（默认读取环境变量 `LLM_API_KEY`、`LLM_BASE_URL`、`LLM_MODEL`，默认 `LLM_BASE_URL=https://api.moonshot.cn/v1`，默认 `LLM_MODEL=kimi-k3.1-pro`）。
   - **严禁硬编码任何 API Key**，提供 `.env.example` 模板。
2. **目录与模块设计**：
   - `backend/prompts.py`：集中管理 4 套高质量 System Prompt：
     1) `BLUEPRINT_PROMPT`：将用户自然语言拆解为强约束 JSON 蓝图（inputs/kpis/formulas/chart_type/edge_cases）；
     2) `UI_GENERATOR_PROMPT`：基于蓝图 + 固化的 Apple/Notion 极简 Design System Token（零外链 CDN、纯原生 HTML/CSS/JS + 轻量 SVG 动态对比图）输出单文件可交互 HTML；
     3) `REPAIR_PROMPT`：接收报错 HTML 与精确运行时错误堆栈，进行最小化修复；
     4) `REFINE_PROMPT`：基于当前蓝图与 HTML，响应用户的一句话微调需求。
   - `backend/sandbox_injector.py`：安全清洗与脚本注入器——自动剥离 markdown 代码围栏、校验基本 HTML 结构完整性，并向 `<head>` 注入轻量 `window.onerror` / `unhandledrejection` 监听脚本（通过 `window.parent.postMessage` 上报错误给父页面，同时记录用户拖拽滑块事件用于互动埋点）。
   - `backend/engine.py`：串联 `generate_blueprint` → `generate_html` → `inject_sandbox_bridge`，以及 `repair_html`、`refine_html`；记录每次调用的 `latency_ms` 与 `token_usage`。
   - `backend/presets.py`：内置 PRD 中定义的 4 个高质量一键示例（Offer 真实时薪对比、大促满减最优凑单、租房押金违约算账、AI 产品商业化 ROI 测算），包含预设输入文本与缓存好的默认蓝图/HTML（确保即使未填 API Key 时也能秒开体验示例！）。
   - `backend/telemetry.py`：轻量 SQLite 埋点模块（`data/morph_analytics.db`），记录 `session_id, event_type (page_view / preset_click / generate / self_heal / refine / export_html / voc_feedback), latency_ms, repair_count, success, feedback_score, feedback_text, created_at`，并提供 `/api/analytics` 汇总查询。
   - `backend/main.py`：FastAPI 主入口，暴露 `/api/presets`、`/api/generate`、`/api/repair`、`/api/refine`、`/api/feedback`、`/api/analytics`，并挂载静态前端页面。
3. **单元测试**：
   - 编写 `tests/test_sandbox_and_telemetry.py`，测试：HTML 代码围栏剥离、错误监听脚本注入、蓝图 JSON 校验、SQLite 漏斗统计，并直接运行验证全部通过。
```

---

## 第 2 轮指令：搭建高颜值左右分栏工作台 + Self-Healing 沙箱桥 + Docker 部署

```text
后端引擎与单元测试已通过。请基于 `backend/` 在 `frontend/` 下搭建极简高级感单页 Web 工作台（纯原生 HTML + CSS + Vanilla JS，零构建依赖，可直接由 FastAPI 静态托管）。

### 核心交互与视觉要求：
1. **视觉风格**：现代 SaaS / Linear 极简风格（白底浅灰背景 `#F8FAFC`，深海蓝 `#163A63` + 科技蓝 `#2563EB` 点缀，移动端自动切换上下布局）。
2. **左侧控制面板（35%）**：
   - 顶部展示 4 个「一键体验示例」卡片按钮（点击直接填入文本并秒出/实时生成交互模拟器）；
   - 自然语言输入文本框 + 「✨ 生成互动界面」按钮；
   - 清晰的 3 阶段状态进度指示器（`1. 拆解变量蓝图 → 2. 生成交互界面 → 3. 沙箱校验`）；
   - 生成成功后显示「💬 一句话局部微调」输入框（如“加一个公积金滑块”）。
3. **右侧实时渲染沙箱（65%）**：
   - 顶部工具条：`🧠 查看变量与公式蓝图` 弹窗按钮、`🛡️ 沙箱状态徽章`（显示首次渲染成功 / 自动修复次数 / 生成耗时）、`⬇️ 导出单页 HTML` 下载按钮、`📊 运营漏斗看板` 入口；
   - 核心区域：`<iframe sandbox="allow-scripts" srcdoc="...">` 实时渲染生成的交互小软件；
   - **Self-Healing 自动修复监听**：父页面监听 `window.addEventListener("message", ...)`，一旦收到沙箱上报的 `MORPH_ERROR`，自动提示“检测到运行异常，正在自动修复…”并调用 `/api/repair` 重新渲染（最多自动尝试 2 次）；
   - 底部轻量 VOC 反馈栏：`👍 很好用 / 👎 有问题` + 选填吐槽框，点击立刻写入埋点。
4. **独立 `/analytics` 弹窗/视图**：展示真实访问 UV、生成总数、首次无报错率、Self-Healing 修复挽回率、导出采纳率与用户吐槽列表。
5. **提供 `Dockerfile` 与 `requirements.txt`**，确保本地 `uvicorn` 一键启动且可直接部署到魔搭创空间。
```

---

## 第 3 轮指令（Day 4 评测）：编写 `eval/run_morph_eval.py` 双基线量化评测脚本

```text
请编写 `eval/run_morph_eval.py` 与 `eval/test_cases_20.json`（包含 20 个不同领域的复杂规则试算场景），用于受控对比：
- `v0（裸模型单 Prompt 基线）`：直接让模型输出单页 HTML；
- `v1（幻界 MorphUI 两阶段蓝图 + Design System + Self-Healing）`。
脚本调用无头浏览器（或 Node/Playwright 语法与运行时检查）自动检测生成 HTML 是否存在语法/运行时错误、是否包含交互滑块与实时更新逻辑，并输出对比报告（CSV + Markdown）：
1. 首次无报错渲染成功率（v0 vs v1）；
2. Self-Healing 修复后最终可用率；
3. 生成耗时与单次 Token 成本；
4. 典型失败 Case 归因清单。
```
