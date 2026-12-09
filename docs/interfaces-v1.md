# StepFlow V1 接口与 JSON 约定

状态：**基础版冻结**。四个模块可以依照本文件并行开发。基础版完成前不得由个人直接修改公共字段；确需修改时，四人确认后同时更新模型、示例和本文档。

## 1. 视觉输出：`HandFrame`

代码位置：`models/hand.py`

```python
HandFrame(
    timestamp=...,               # time.monotonic() 秒
    hands=(DetectedHand(...),),  # 0、1或2只手
    frame_width=1280,
    frame_height=720,
    annotated_frame=...,         # 可选调试画面，不参与比较和存储
)
```

每只手的 `landmarks` 必须是长度为 21 的元组，直接采用 MediaPipe 编号：

| 编号 | 关键点 | 编号 | 关键点 |
|---:|---|---:|---|
| 0 | 手腕 | 1–4 | 拇指 CMC、MCP、IP、TIP |
| 5–8 | 食指 MCP、PIP、DIP、TIP | 9–12 | 中指 MCP、PIP、DIP、TIP |
| 13–16 | 无名指 MCP、PIP、DIP、TIP | 17–20 | 小指 MCP、PIP、DIP、TIP |

坐标规则：

- `x`、`y` 使用 MediaPipe 的归一化坐标，通常位于 `0.0～1.0`；
- `z` 保留 MediaPipe 相对深度；
- `handedness` 使用镜像预览校正后、用户视角下的 `left` 或 `right`；
- 成员二通过 `hand.landmark(8)` 获取食指指尖，不使用自定义字符串名称。

## 2. 交互输出：`InteractionEvent`

代码位置：`models/interaction.py`

一条事件表示“一次已经确认、应被执行的命令”。支持的 `action`：

| 事件 | 含义 |
|---|---|
| `ACTIVATE` | 命令模式激活 |
| `NEXT_STEP` | 下一步 |
| `PREVIOUS_STEP` | 上一步 |
| `COMPLETE_STEP` | 完成当前整步 |
| `PAUSE_RESUME` | 暂停或恢复 |
| `START_TIMER` | 启动当前步骤计时 |
| `READ_STEP` | 朗读当前步骤 |
| `POINTER_MOVE` | 移动应用内指针 |
| `POINTER_CLICK` | 点击应用内控件 |
| `ZOOM_IMAGE` | 双手靠近或分开，连续缩放当前步骤图片；`value` 为增量缩放倍数 |
| `CANCEL` | 取消当前交互 |

约定：

- `confidence` 范围为 `0.0～1.0`；
- `timestamp` 使用 `time.monotonic()`；
- `source` 建议使用 `gesture`、`pointer`、`mouse` 或 `demo`；
- `position` 只用于指针类事件，并使用 `0.0～1.0` 的界面归一化坐标；
- 保持、去重、激活和冷却由成员二处理，成员三收到事件后只执行一次。

`InteractionFeedback` 是给界面显示的实时识别状态，不是命令。成员四可用它显示当前手势、置信度、激活进度、冷却时间和指针位置。

## 3. 流程输出：`WorkflowState`

代码位置：`models/workflow.py`

成员三负责根据事件更新状态，成员四只读取状态，不直接修改引擎内部变量。基础版步骤类型：

- `instruction`：文字说明，可附图片；
- `timed`：必须提供正整数 `duration_seconds`；
- `checklist`：必须提供至少一项 `checklist_items`。

基础版中的清单用于操作前核对，不逐项保存勾选状态。用户确认全部项目后，通过点赞或按钮产生一次 `COMPLETE_STEP`，完成整个步骤。逐项手势勾选可以在基础版稳定后作为加分功能。

## 4. Workflow JSON V1

正式 Schema：`resources/workflows/workflow.schema.json`

可运行示例：`resources/workflows/assembly_demo.json`

```json
{
  "id": "tea_demo",
  "name": "泡茶流程",
  "description": "无接触泡茶步骤示例",
  "version": 1,
  "steps": [
    {
      "id": "prepare",
      "title": "准备材料",
      "instruction": "准备茶杯、茶叶和热水。",
      "type": "checklist",
      "checklist_items": ["茶杯", "茶叶", "热水"],
      "image_path": "resources/images/tea/prepare.jpg"
    },
    {
      "id": "brew",
      "title": "等待冲泡",
      "instruction": "等待茶叶充分舒展。",
      "type": "timed",
      "duration_seconds": 30
    }
  ]
}
```

JSON 规则：

1. `id` 和同一流程内的步骤 `id` 必须唯一。
2. `version` 当前只能是 `1`。
3. `type` 只能是 `instruction`、`timed` 或 `checklist`。
4. `image_path` 相对 StepFlow 项目根目录，统一建议使用 `/`，不得使用绝对路径或 `..`。
5. `timed` 步骤必须有大于 0 的整数 `duration_seconds`。
6. `checklist` 步骤必须有非空的 `checklist_items`。
7. `required` 默认为 `true`，且只能填写 JSON 布尔值。
8. 未定义字段会被加载器拒绝，以便尽早发现成员之间的拼写差异。

## 5. 模块边界

```text
vision -> HandFrame
interaction -> InteractionEvent + InteractionFeedback
workflow -> WorkflowState
ui -> 显示状态；鼠标操作也产生 InteractionEvent
```

只有 `app.py` 负责组装具体模块。任何模块都不得直接调用下游界面方法或修改其他模块的内部状态。
