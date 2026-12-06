# MorphUI 蓝图

用 [JSON Schema](blueprint.schema.json) 辅助生成字段。编译器另行检查节点 ID 唯一、层级下标和连线端点。

| 字段 | 用法 |
|---|---|
| `title`、`subtitle`、`doc_type` | 工作台标题、主线和文档类型 |
| `workspace_mode` | `structure` 表示结构拆解，`schedule` 表示工作计划 |
| `timeline_labels` | 依时间排序的阶段名。计划模式的 `order: 1` 对应第一阶段 |
| `layers` | 有序层级数组。结构模式可按命题、主干、证据分层，计划模式可按优先级分层 |
| `nodes` | 节点包含唯一 `id`、`title`、`summary`、从 0 开始的 `layer`、从 1 开始的 `order`、1 到 5 的整数 `weight` |
| `links` | 有向边包含 `from`、`to`、关系 `label` 和 `kind`。起点提供支撑或构成前置，终点接受影响。仅记录有依据的关系 |
| `models` | 可选。多个独立工作流可分别成组，节点的 `model` 为从 0 开始的模型下标 |

## 证据字段

节点和连线都可填写 `source_ref`、`source_quote` 和 `source_kind`。出处使用解析结果中的页码、章节、工作表或幻灯片编号。关键证据摘录短而完整，保留数值限定条件。

- `explicit` 表示原文明示，需填写可核对的出处和短摘录。
- `inferred` 表示依据原文推断，可附推断所用的原文片段。
- `unverified` 表示缺少可核对依据。旧蓝图只有出处时也按待核对显示。

`metric` 用于有原文支持的指标，`due` 用于截止时间。并列任务可以共享同一个 `order`。不确定的因果可标为 `hypothesis`，清晰的前置或论证关系可用 `support`。
