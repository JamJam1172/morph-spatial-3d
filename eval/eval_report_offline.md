# MorphUI Spatial 3D Skill — 15 题自动化评测报告（OFFLINE）

- **评测时间**：2026-12-07 13:18:04
- **评测模式**：`offline`（零 Key 离线编译 + 办公文件全解析 + 门禁质检）
- **总通过率**：**15 / 15 (100.0%)**
- **平均耗时**：`1.0 ms`

## 核心门禁指标覆盖
1. **非对称结构门禁**：验证拒绝机械四宫格，支持 2 层极简到 5+ 层复杂结构。
2. **双模式能力验证**：同时覆盖 `structure`（论文/商业计划/纯定性综述）与 `schedule`（时间轴 × 紧急度并行排期）。
3. **高并行度与无界交互**：验证单层单周 6 个并行任务、全局卡片悬停缩放、横轴时间刻度可编辑、古铜金星标高亮。
4. **全办公格式与超长文档防截断**：验证 `.md`(3万字14章) / `.csv` / `.xlsx`(inlineStr+多Sheet) / `.docx` / `.pptx` 全流程零依赖解析。
5. **安全与离线可靠性**：检查外链标记、Three.js 内联、方向箭头与 HTML 标题转义。本评测没有运行浏览器。

## 逐题评测明细

| ID | 类别 | 目标模式 | 测试场景 | 结果 | 耗时(ms) | 备注/失败项 |
| :--- | :--- | :--- | :--- | :---: | ---: | :--- |
| TC01 | `academic_thesis` | `structure` | 硕士毕业论文·中国城市智能经济格局与驱动因素 | ✅ PASS | 1.6 | 全部门禁通过 |
| TC02 | `work_plan` | `schedule` | 4周AI产品实习冲刺与开源项目工作计划 | ✅ PASS | 1.4 | 全部门禁通过 |
| TC03 | `business_plan` | `structure` | AI空间文档工作台0-1商业计划书与PRD | ✅ PASS | 1.5 | 全部门禁通过 |
| TC04 | `long_doc_chunking` | `structure` | 3万字超长Markdown论文全篇分段抽样（防截断尾段丢失） | ✅ PASS | 0.3 | 全部门禁通过 |
| TC05 | `office_csv` | `structure` | CSV业务指标表自动统计与数值画像 | ✅ PASS | 0.1 | 全部门禁通过 |
| TC06 | `office_xlsx` | `structure` | 多Sheet Excel工作簿（含inlineStr）零依赖解析 | ✅ PASS | 0.7 | 全部门禁通过 |
| TC07 | `office_docx` | `structure` | Word(.docx)商业计划书零依赖XML解析与分章 | ✅ PASS | 0.1 | 全部门禁通过 |
| TC08 | `office_pptx` | `structure` | PPT(.pptx)答辩演示文稿逐页锚点解析 | ✅ PASS | 0.1 | 全部门禁通过 |
| TC09 | `high_parallel_schedule` | `schedule` | 高密度并行任务压力测试（单层单周6个并行任务 + 5层优先级） | ✅ PASS | 1.4 | 全部门禁通过 |
| TC10 | `diagnostics_edge` | `structure` | 结构体检边缘用例（含孤岛节点与薄弱支柱检测） | ✅ PASS | 1.2 | 全部门禁通过 |
| TC11 | `two_layer_minimal` | `structure` | 极简2层决策框架（验证不强制凑3层或4板块） | ✅ PASS | 1.2 | 全部门禁通过 |
| TC12 | `legacy_compat` | `structure` | 旧版systems/planets蓝图向后兼容自动升级 | ✅ PASS | 1.4 | 全部门禁通过 |
| TC13 | `qualitative_policy` | `structure` | 纯定性政策/文献综述（禁止强行公式化或塞滑块） | ✅ PASS | 1.4 | 全部门禁通过 |
| TC14 | `study_roadmap` | `schedule` | 考研/考证冲刺8周学习排期（时间轴扩展测试） | ✅ PASS | 1.3 | 全部门禁通过 |
| TC15 | `security_sandbox` | `structure` | 安全防注入与零外部CDN离线门禁测试 | ✅ PASS | 1.4 | 全部门禁通过 |
