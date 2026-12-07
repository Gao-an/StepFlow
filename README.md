# StepFlow

**当双手正在做饭、组装或手工操作时，用手势查看步骤、控制计时和完成流程。**

StepFlow 是一个基于 Python、MediaPipe 和 OpenCV 的桌面应用。用户可以先创建一套分步骤的操作流程，为每一步填写说明、图片、清单或计时要求；实际操作时，无须触碰键盘和鼠标，只需面对摄像头做出手势，就能切换步骤、开始计时、朗读说明或暂停流程。

## 它解决什么问题

很多操作需要一边看说明、一边动手：

- 做饭时手上可能有水、面粉或油；
- 拼装模型时双手正在固定零件；
- 做手工或绘画时不方便反复碰鼠标；
- 运动热身时人与电脑有一定距离。

普通教程需要不断点击屏幕。StepFlow 把摄像头变成无接触输入设备，让用户在保持操作连续性的同时完成步骤切换、计时和确认。

## 一个具体例子

假设用户正在按照 StepFlow 组装桌面模型：

```text
1. 打开“桌面模型组装”流程
2. 画面显示：准备底座、支架、连接件和工具
3. 用户张开手掌并保持，进入命令模式
4. 用户向右挥手，进入“安装支架”步骤
5. 用户竖起大拇指，确认当前步骤完成
6. 下一步要求固定连接位置30秒，用户启动计时
7. 用户握拳，暂时停止流程交互
8. 程序关闭后再次打开，继续上次未完成的步骤
```

## 基础版计划实现的功能

### 流程创建

- 新建、修改和删除流程；
- 添加文字说明、图片、清单和计时步骤；
- 调整步骤顺序；
- 保存流程并在下次继续使用；
- 提供做饭、手工或组装等示例流程。

### 无接触操作

| 交互 | 计划用途 |
|---|---|
| 张开手掌并保持 | 激活命令模式，防止正常操作时误触 |
| 向右挥手 | 下一步 |
| 向左挥手 | 上一步 |
| 竖起大拇指 | 完成当前步骤 |
| 握拳并保持 | 暂停或恢复流程 |
| 食指移动 | 控制应用内空中指针 |
| 食指与拇指捏合 | 点击应用内大按钮 |

### 流程运行

- 显示当前步骤、总进度和图片；
- 启动、暂停和显示步骤计时；
- 朗读当前步骤；
- 显示手势识别状态、保持进度和冷却状态；
- 自动保存当前步骤；
- 程序异常关闭后恢复进度；
- 使用 SQLite 保存流程和执行记录。

## MediaPipe 在项目中的作用

MediaPipe Hands 为每只手输出 21 个关键点。StepFlow 在这些关键点之上完成：

- 左右手判断；
- 手指伸展与弯曲分析；
- 张开手掌、握拳、点赞等静态手势；
- 左右挥手的连续轨迹识别；
- 食指位置到应用光标的映射；
- 食指与拇指距离形成的捏合点击；
- 多帧平滑、保持时间、命令窗口和冷却；
- 后续的双手操作和个性化手势。

```text
摄像头画面
  -> MediaPipe手部关键点
  -> HandFrame
  -> 静态/动态手势与空中指针
  -> InteractionEvent
  -> WorkflowEngine
  -> WorkflowState
  -> 界面、语音和SQLite
```

## 当前完成度

当前仓库是可并行开发的**架构版本**，已经完成：

- 统一数据模型和模块接口；
- 工作流 JSON 加载；
- 流程状态机和计时器框架；
- SQLite 存储框架；
- 模拟交互事件和控制台界面；
- 一个桌面模型组装示例流程；
- 分工2基于 `HandFrame` 的张开手掌、握拳、点赞和捏合识别；
- 分工2的左右挥手轨迹识别、命令激活、保持、冷却、去重和冲突处理；
- 分工2的空中指针映射、平滑与捏合点击；
- 分工2独立演示、参数配置、模拟数据和28项自动化测试。

目前还没有完成：

- 真实 MediaPipe Hands 检测；
- 手势模块与真实摄像头的联调及实机识别率验收；
- PySide6 图形界面与流程编辑器；
- 正式语音和程序打包。

因此当前运行 `main.py` 看到的是控制台模拟流程，不会打开摄像头。分工2目前通过人工构造的标准化 `HandFrame` 独立验收，不将模拟测试结果视为真实摄像头识别率。

## 快速运行当前架构

```powershell
cd D:\StepFlow
python main.py
```

也可以运行：

```powershell
python scripts\demo_workflow.py
```

分工2可以脱离摄像头独立演示和测试：

```powershell
python scripts\demo_interaction.py --realtime
python scripts\test_interaction.py
```

分工2的手势规则、默认阈值和验收记录见 **[分工2交互说明及测试记录](docs/interaction-testing.md)**。

程序会读取 `resources/workflows/assembly_demo.json`，依次模拟激活、下一步、完成、暂停和恢复，并把当前状态保存到 `data/stepflow.db`。

## 开发环境

建议统一使用 Python 3.11：

```powershell
cd D:\StepFlow
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

主要依赖：

- `mediapipe`：手部关键点检测；
- `opencv-python`：摄像头和画面处理；
- `PySide6`：桌面图形界面；
- `pyttsx3`：本地文字转语音。

## 项目结构

```text
StepFlow/
├─ main.py                 # 程序入口
├─ app.py                  # 组装具体模块
├─ config/                 # 全局参数
├─ models/                 # 跨模块数据接口
├─ vision/                 # 摄像头、MediaPipe、平滑和校准
├─ interaction/            # 手势、空中指针、激活和冷却
├─ workflow/               # 流程状态机、计时器和JSON加载
├─ services/               # SQLite、语音和历史记录
├─ ui/                     # 运行界面和流程编辑器
├─ resources/              # 示例流程、图片和声音
├─ scripts/                # 独立调试脚本
└─ docs/                   # 团队协作与设计文档
```

## 模块接口

| 模块 | 输入 | 输出 | 主要职责 |
|---|---|---|---|
| `vision/` | 摄像头画面 | `HandFrame` | MediaPipe手部关键点、左右手、平滑和校准 |
| `interaction/` | `HandFrame` | `InteractionEvent` + `InteractionFeedback` | 静态手势、挥手、激活、冷却、空中指针和捏合 |
| `workflow/` | `InteractionEvent` | `WorkflowState` | 步骤、计时、暂停、完成和流程状态 |
| `services/` | 领域数据 | 持久化或语音输出 | SQLite、语音和历史记录 |
| `ui/` | `WorkflowState` | 用户操作 | 编辑器、运行界面、摄像头预览和反馈 |

必须遵守：

- `vision` 不导入 `ui`；
- `interaction` 不直接修改界面；
- `workflow` 不依赖 MediaPipe；
- `ui` 不自行计算手势；
- 具体实现只在 `app.py` 中组装。

公共接口位于：

- `models/hand.py`：视觉模块输出；
- `models/interaction.py`：无接触操作的统一事件；
- `models/workflow.py`：流程定义和运行状态。

接口字段、21 个关键点编号和 Workflow JSON 格式已经冻结为 V1，详见：

**[V1 接口与 JSON 约定](docs/interfaces-v1.md)**

## 四人协作

四名成员分别负责视觉识别、手势交互、流程与数据、界面与整合。详细任务、交付接口、验收标准和整合顺序见：

**[四人分工与协作计划](docs/team-roles.md)**

建议分支：

```text
feature/vision
feature/interaction
feature/workflow
feature/ui
```

`main` 分支应始终保持可以运行。公共 `models/` 接口如需调整，必须先由全组确认。

## 后续加分功能

基础版稳定后再考虑：

- 双手缩放步骤图片；
- 手指数选择预设计时时间；
- 用户自定义手势；
- 点头和摇头备用控制；
- 多用户配置和多计时器；
- 复杂流程分支；
- 手势准确率和误触率统计。
