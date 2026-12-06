# MorphUI Spatial

把论文、PRD、商业计划书或多阶段项目整理成可编辑的离线工作台。可以沿着箭头看证据如何支撑结论、任务延期会影响哪里，再把修改后的工作台分享出去。

| 模式 | 布局 | 适用任务 |
| --- | --- | --- |
| 结构拆解 | 抽象层级 × 原文顺序 | 论文答辩、PRD 评审、方案推演 |
| 工作计划 | 优先级 × 时间阶段 | 里程碑、并行任务及前置依赖 |

两种模式都支持 2D 列表和 3D 空间视图。它们使用同一份蓝图。列表可搜索标题、摘要或出处，3D 可切换正视、顶视和侧视。选中节点可查看上下游，证据和连线可在检查面板内编辑。3D 需要 WebGL，工作台会在初始化失败时打开 2D 列表。

![论文结构示例](docs/assets/demo_thesis_3d.png)

## 使用 Agent Skill

在项目根目录生成可安装包：

```bash
python3 skill/scripts/package_skill.py --output morph-spatial-3d.zip
```

解压后，将 `morph-spatial-3d/` 放入 Agent 客户端的 Skills 目录。手动复制时，把 `skill/` 复制并命名为 `morph-spatial-3d/`。从安装后的技能目录执行以下示例命令：

```bash
python3 scripts/render_morph.py --blueprint examples/thesis_spatial_3d.json --output thesis.html
python3 scripts/render_morph.py --blueprint examples/workplan_spatial_3d.json --output plan.html --view 2d
```

也可以把文件交给 Agent，请它「用 MorphUI 整理这份 PRD，标注每条核心依赖的出处并导出离线工作台」。[Skill 用法](skill/SKILL.md) · [蓝图字段](skill/references/blueprint.md)

解析支持 PDF、DOCX、PPTX、XLSX、CSV、TSV、Markdown、文本及 JSON。编译和多数格式解析只用 Python 标准库。文本型 PDF 需要 PyMuPDF、pypdf 或 `pdftotext`，扫描件需先 OCR。长文的输入预览使用抽样。运行解析命令时，使用 `--chunks-dir` 可另存所有已提取、带出处的文本分块。表格解析提供文本及汇总，复杂图形、嵌入图片和公式重算需在源文件中核对。

## 使用本地工作台

```bash
python3 server.py
```

打开 [本地工作台](http://127.0.0.1:8000/)。内置示例可以直接编辑和导出。[论文](http://127.0.0.1:8000/demo/thesis-3d) · [工作计划](http://127.0.0.1:8000/demo/workplan-3d) · [商业计划](http://127.0.0.1:8000/demo/product-bp-3d) · [并行工作流](http://127.0.0.1:8000/demo/parallel-3d)

用网页生成自己的工作台时，将 `.env.example` 复制为 `.env`，配置 OpenAI 兼容模型。点击生成时，输入框里的内容会发到配置的模型服务。长文预览可在本地查看全文分块、选取补充证据后再生成。Skill 也可由 Agent 读取原文、制作蓝图，随后只用本地编译器生成 HTML。

编辑后点「导出 → 下载离线 HTML」，分享包含当前改动的文件。也可以导出 Markdown（含出处与连线）、Diff 或 JSON。网页服务默认监听 `127.0.0.1`。

静态演示可从 [docs/index.html](docs/index.html) 或 GitHub Pages 打开。

## 测试与评测

```bash
python3 -m unittest discover -s tests -v
python3 eval/run_skill_eval.py --mode offline
python3 eval/run_skill_eval.py --mode compare --output-dir /path/to/view-comparison
# 配置模型后，按需运行
python3 eval/run_skill_eval.py --mode live
```

离线评测覆盖编译和合成输入，静态检查只确认产物结构。对照模式从同一蓝图输出两份 HTML、原文、任务和记录模板，可用来比较找证据、判断依赖和编辑交付的耗时、正确率与求助次数。[离线评测](eval/eval_report_offline.md) · [任务协议](eval/compare_protocol.md) · [历史模型对照](eval/eval_report_ab.md)

[MIT License](LICENSE)
