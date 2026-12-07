# 分工2：姿态匹配与无接触交互说明及测试记录

## 1. 交付范围

本模块只依赖冻结的 `HandFrame`，输出 `InteractionEvent` 和 `InteractionFeedback`，不导入或调用 UI，也不直接修改工作流状态。

- `interaction/static_gestures.py`：张开手掌、握拳、点赞、捏合。
- `interaction/dynamic_gestures.py`：向左挥手、向右挥手。
- `interaction/activation.py`：稳定张掌保持激活、命令窗口、冷却和激活锁存。
- `interaction/air_pointer.py`：食指坐标映射、工作区域、平滑和边界限制。
- `interaction/interaction_manager.py`：手势冲突处理、事件去重、统一事件与实时反馈。
- `interaction/config.py`：分工2的独立参数配置。
- `interaction/synthetic.py`：不依赖摄像头的人工 `HandFrame` 数据。
- `scripts/demo_interaction.py`：独立演示与参数调试。
- `scripts/test_interaction.py`：单元测试和真实工作流接口联调。

公共 `models/` 和其他成员模块均未修改。

## 2. 手势规则与事件映射

| 手势 | 判断规则摘要 | 输出 |
|---|---|---|
| 张开手掌 | 食指、中指、无名指、小指均伸直；张掌激活还要求掌心位置稳定 | 保持达到阈值时输出一次 `ACTIVATE` |
| 握拳 | 四指均弯曲，且不满足捏合冲突条件 | 激活后输出一次 `PAUSE_RESUME` |
| 点赞 | 四指弯曲、拇指伸直且拇指向上 | 激活后输出一次 `COMPLETE_STEP` |
| 捏合 | 拇指尖与食指尖距离除以手掌尺度不超过阈值，且其余手指至少两根伸直 | 输出一次 `POINTER_CLICK`，松开前不重复 |
| 向右挥手 | 掌心短轨迹向右，满足位移、时长、速度、方向、直线效率和一致性要求 | 激活后输出一次 `NEXT_STEP` |
| 向左挥手 | 与向右规则相同，方向相反 | 激活后输出一次 `PREVIOUS_STEP` |
| 食指移动 | 食指尖映射到 `0～1` 的界面坐标，经过指数平滑 | 按最小位移阈值输出 `POINTER_MOVE` |

捏合要求其余至少两根手指伸直，用于避免把“拇指和食指接近的握拳”误判为点击。张掌激活比较掌心与激活起点的距离，移动中的张掌可以参与挥手，但不会作为稳定保持继续计时。

## 3. 默认阈值

所有距离均基于 MediaPipe 归一化坐标；静态捏合使用手掌尺度进一步归一化。

| 参数 | 默认值 | 含义 |
|---|---:|---|
| `min_hand_confidence` | 0.55 | 低于该检测置信度的手不参与识别 |
| `min_command_confidence` | 0.45 | 命令事件的最低识别置信度 |
| `finger_extended_angle_degrees` | 140° | 手指伸直的最小关节角 |
| `finger_curled_angle_degrees` | 105° | 手指弯曲的最大关节角 |
| `thumb_extended_ratio` | 0.95 | 拇指伸直的相对距离阈值 |
| `pinch_max_ratio` | 0.38 | 捏合距离/手掌尺度的最大值 |
| `activation_hold_seconds` | 0.60 s | 稳定张掌激活所需保持时间 |
| `activation_position_tolerance` | 0.05 | 激活期间掌心允许偏移 |
| `command_window_seconds` | 3.00 s | 每次激活后的命令有效期 |
| `command_cooldown_seconds` | 1.25 s | 命令触发后的冷却时间 |
| `pinch_click_cooldown_seconds` | 0.35 s | 两次捏合点击的最短间隔 |
| `pointer_smoothing` | 0.35 | 当前坐标在指数平滑中的权重 |
| `pointer_min_delta` | 0.003 | 指针事件的最小坐标变化 |
| `swipe_min_distance` | 0.18 | 挥手最小水平净位移 |
| `swipe_min_duration` | 0.06 s | 挥手最短时长 |
| `swipe_max_duration` | 1.20 s | 挥手最长时长 |
| `swipe_min_speed` | 0.18/s | 挥手最低水平速度 |
| `swipe_min_direction_ratio` | 1.40 | 水平位移相对垂直位移的最小比例 |
| `swipe_min_efficiency` | 0.65 | 净位移/轨迹长度的最小比例 |
| `swipe_min_direction_consistency` | 0.65 | 与最终方向一致的有效轨迹步比例 |

## 4. 独立演示与参数调试

在项目根目录运行：

```powershell
.\.venv\Scripts\python.exe scripts\demo_interaction.py
```

按人工时间戳实时回放：

```powershell
.\.venv\Scripts\python.exe scripts\demo_interaction.py --realtime
```

调试关键参数示例：

```powershell
.\.venv\Scripts\python.exe scripts\demo_interaction.py --activation-hold 0.8 --cooldown 1.0 --swipe-min-distance 0.22 --pointer-smoothing 0.4
```

演示逐帧显示当前手势、置信度、激活进度、冷却剩余时间、指针位置和输出事件。

## 5. 视觉与界面成员的联调方式

成员一输出 `HandFrame` 后，成员四可在组装层逐帧调用：

```python
manager = MediaPipeInteractionManager()
events = manager.process_frame(hand_frame)
feedback = manager.feedback
```

`events` 可直接逐条传给 `WorkflowEngine.handle(event)`；`feedback` 只用于界面显示，不是工作流命令。分工2不替代成员四修改 `app.py` 或 UI。

## 6. 自动化测试记录

测试日期：2026-12-07。运行环境：项目 `.venv`，Python 3.14.7；仅使用标准库 `unittest`，无需安装额外测试依赖。

```powershell
.\.venv\Scripts\python.exe scripts\test_interaction.py
```

结果：**28 项测试全部通过**。覆盖：

- 四种静态手势及左右手镜像数据；
- 左右挥手在 0.25～1.00 秒不同速度下的识别；
- 静止、位移不足、垂直移动、往返轨迹的误触拒绝；
- 张掌保持、移动张掌不激活、激活去重、命令窗口和冷却；
- 持续点赞、握拳、捏合不逐帧重复触发，捏合松开后可再次点击；
- 无手重置、低置信度过滤、双手时选择高置信度手；
- 指针平滑、边界限制、工作区域映射；
- 产生的真实 `InteractionEvent` 直接送入现有 `WorkflowEngine`，下一步状态正确。

同时完成：

- `interaction/`、演示脚本和测试脚本语法编译检查通过；
- 原有 `main.py` 回归运行正常，退出代码为 0。

## 7. 验收结论与限制

| 分工2验收标准 | 结果 |
|---|---|
| 持续手势不逐帧重复触发 | 通过自动化测试 |
| 未激活时挥手不改变步骤 | 通过自动化测试及工作流联调 |
| 手势触发后进入合理冷却 | 通过自动化测试 |
| 左右挥手兼容不同速度，静止不误判 | 通过人工轨迹测试 |
| 输出可直接送入工作流且不依赖 UI | 通过真实 `WorkflowEngine` 联调 |

当前验收使用人工构造的标准化 `HandFrame`，能够独立验证算法、状态机和接口。真实摄像头下不同人员、距离、光线和背景的识别成功率，需要在成员一的 MediaPipe 视觉模块完成后进行实机测试；本记录不把模拟测试结果冒充实机识别率。
