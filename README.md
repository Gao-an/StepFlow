# StepFlow

基于 MediaPipe 的多模态无接触流程指导系统。用户可以创建包含文字、图片、清单和计时的操作流程，并通过手势、空中指针和后续的头部动作在不接触设备的情况下执行流程。

当前版本是团队协作架构。它已经提供统一数据模型、模块接口、流程状态机、计时器、SQLite存储、模拟交互事件和示例流程；真实 MediaPipe 识别和 PySide6 界面将在这些接口上并行开发。

## 快速查看模拟流程

模拟流程不需要摄像头或第三方依赖：

```powershell
cd D:\StepFlow
python main.py
```

也可以运行：

```powershell
python scripts\demo_workflow.py
```

程序读取 `resources/workflows/assembly_demo.json`，使用模拟交互事件驱动流程，并将可恢复状态写入 `data/stepflow.db`。

## 正式开发环境

建议使用 Python 3.10 或 3.11：

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## 数据流

```text
摄像头
  -> HandFrame
  -> 静态/动态手势与空中指针
  -> InteractionEvent
  -> WorkflowEngine
  -> WorkflowState
  -> UI、语音与SQLite
```

## 模块边界

| 模块 | 输入 | 输出 | 主要职责 |
|---|---|---|---|
| `vision/` | 摄像头画面 | `HandFrame` | MediaPipe手部关键点、平滑、校准 |
| `interaction/` | `HandFrame` | `InteractionEvent` | 静态手势、挥手、激活、冷却、空中指针 |
| `workflow/` | `InteractionEvent` | `WorkflowState` | 步骤、计时、暂停、完成和状态机 |
| `services/` | 领域数据 | 持久化或语音输出 | SQLite、语音、历史记录 |
| `ui/` | `WorkflowState` | 用户操作 | 编辑器、运行界面、摄像头预览和反馈 |

必须遵守：

- `vision` 不导入 `ui`；
- `interaction` 不直接修改界面；
- `workflow` 不依赖 MediaPipe；
- `ui` 不自行计算手势；
- 具体实现只在 `app.py` 中组装。

## 四人分工建议

1. **视觉识别**：`vision/`，实现 MediaPipe Hands、关键点命名、左右手、平滑和校准。
2. **手势交互**：`interaction/`，实现静态手势、动态挥手、激活、冷却、空中指针和捏合。
3. **流程与数据**：`workflow/`、`services/storage.py`，实现编辑、计时、保存、恢复和导入导出。
4. **界面与整合**：`ui/`、`services/speech.py`、`app.py`，实现 PySide6 界面、语音、视觉反馈和打包。

## 统一接口

- `models/hand.py`：视觉模块输出；
- `models/interaction.py`：所有无接触操作的统一事件；
- `models/workflow.py`：流程定义和当前运行状态。

可以使用 `MockHandDetector`、`DemoInteractionSource` 和示例 JSON 独立开发，不需要等待其他模块完成。

## 基础版范围

- 流程创建和编辑；
- 文字、图片、清单和计时步骤；
- 张开手掌激活；
- 左右挥手；
- 点赞完成；
- 握拳暂停；
- 食指空中指针；
- 捏合点击；
- 朗读当前步骤；
- SQLite保存和中断恢复；
- 三个示例流程。

面部动作、双手缩放、自定义手势训练和复杂流程分支应在基础版稳定后再增加。
