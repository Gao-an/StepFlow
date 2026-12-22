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
| 张开手掌并保持 | 激活连续控制模式，防止正常操作时误触 |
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

仓库已经具备可运行的核心链路：

- 统一数据模型和模块接口；
- 工作流 JSON 加载与示例流程；
- 流程状态机、计时器、暂停恢复和进度持久化；
- SQLite 流程、状态和操作历史存储；
- MediaPipe Hands 检测封装，支持 tasks/legacy 后端；
- 静态手势、动态挥手、双手缩放、空中指针、激活门、保持时间、冷却和去重；
- OpenCV 实时运行界面，可显示摄像头、关键点、当前步骤、清单、计时和手势状态；
- 界面底部大按钮、鼠标点击和键盘备用操作，保证无摄像头时也能完整演示；
- 交互式流程创建命令，可生成并校验普通、计时和清单步骤 JSON；
- 控制台模拟入口、摄像头手势调试脚本和 91 个自动化测试。

当前仍未完成的部分：

- PySide6 原生桌面界面和可视化拖拽流程编辑器；
- 流程的图形化修改、删除、拖拽排序和图片上传（当前可通过 JSON 或命令行新建）；
- 安装包/可执行文件打包与更多真实摄像头阈值校准；
- 默认启用的离线语音包（当前可通过 `--voice` 调用本机 `pyttsx3`）。

## 快速运行

### 1. 安装依赖

推荐使用 Python 3.11；如果本机只有较新的 Python，也可以先使用键盘模式验证业务流程。

```powershell
cd C:\Users\Admin（无密码）\Documents\StepFlow
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Windows 下也可以直接双击：

- `安装依赖并运行.bat`：自动创建虚拟环境、安装依赖并启动；
- `运行StepFlow.bat`：依赖已经安装后直接启动。

### 2. 启动图形演示

```powershell
python run_stepflow.py
```

常用参数：

```powershell
# 无摄像头/模型下载失败时，使用键盘完整演示
python run_stepflow.py --no-camera --fresh

# 选择“煮泡面”示例流程
python run_stepflow.py --workflow cook_instant_noodles

# 启用本机语音朗读
python run_stepflow.py --voice

# 只检查流程加载和进度恢复，不打开窗口
python run_stepflow.py --check

# 列出全部示例流程
python run_stepflow.py --list
```

图形界面快捷键：

| 按键 | 操作 |
|---|---|
| `→` 或 `D` | 下一步 |
| `←` 或 `A` | 上一步 |
| `Enter` / `空格` / `E` | 完成当前步骤 |
| `T` | 启动计时 |
| `P` | 暂停或继续 |
| `C` | 朗读当前步骤 |
| `R` | 重新开始当前流程 |
| `Q` / `Esc` | 退出 |

有摄像头时，手势事件、鼠标按钮和键盘事件都会进入同一个 `LiveController`，再调用既有 `WorkflowEngine`，不会形成两套业务规则。

### 3. 创建自己的流程

不想手写 JSON 时，可以运行交互式创建工具：

```powershell
python scripts\create_workflow.py
```

也可以双击 `新建流程.bat`。按提示填写流程 id、名称、步骤类型、说明、计时秒数或清单项后，会自动保存到 `resources/workflows/` 并使用正式加载器校验。

运行新流程：

```powershell
python run_stepflow.py --workflow 你的流程id --fresh
```

### 4. 保留的控制台入口

原控制台模拟演示仍然可用：

```powershell
python main.py
python scripts\demo_workflow.py
python scripts\demo_interaction.py
```

实时摄像头算法调试：

```powershell
python scripts\download_hand_model.py
python scripts\test_gestures_camera.py
```

运行全部自动化测试：

```powershell
python -m unittest discover -s tests -v
```

`main.py` 会读取 `resources/workflows/assembly_demo.json`，依次模拟激活、下一步、完成、暂停和恢复，并把状态保存到 `data/stepflow.db`。图形模式默认恢复上次进度；如需从第一步开始，添加 `--fresh`。

## 开发环境

建议统一使用 Python 3.11：

```powershell
cd C:\Users\Admin（无密码）\Documents\StepFlow
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

主要依赖：

- `mediapipe`：手部关键点检测；
- `opencv-contrib-python`：摄像头采集、画面绘制和图形运行窗口；
- `Pillow`：中文文字绘制；
- `pyttsx3`：本地文字转语音。

`PySide6` 仅在继续开发后续原生界面/可视化编辑器时需要，已单独放在 `requirements-designer.txt`，当前演示模式默认不安装。

## 项目结构

```text
StepFlow/
├─ main.py                 # 控制台模拟入口
├─ run_stepflow.py         # 图形演示入口
├─ app.py                  # 控制台模式的模块组装
├─ 运行StepFlow.bat         # Windows 一键启动
├─ 安装依赖并运行.bat       # Windows 依赖安装与启动
├─ 新建流程.bat             # 交互式生成流程 JSON
├─ config/                 # 全局参数
├─ models/                 # 跨模块数据接口
├─ vision/                 # 摄像头、MediaPipe、平滑和校准
├─ interaction/            # 手势、空中指针、激活和冷却
├─ workflow/               # 流程状态机、计时器、JSON加载与构建
├─ services/               # SQLite、语音和历史记录
├─ ui/                     # OpenCV运行界面、控制器和组件
├─ resources/              # 示例流程、图片和声音
├─ scripts/                # 独立调试脚本
└─ docs/                   # 团队协作与设计文档
```

## 模块接口

| 模块 | 输入 | 输出 | 主要职责 |
|---|---|---|---|
| `vision/` | 摄像头画面 | `HandFrame` | MediaPipe手部关键点、左右手、平滑和校准 |
| `interaction/` | `HandFrame` | `InteractionEvent` | 静态手势、挥手、激活、冷却、空中指针和捏合 |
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
