# 成员二：手势交互模块说明

成员二接收成员一输出的 `HandFrame`，输出一次性的 `InteractionEvent` 和供界面显示的 `InteractionFeedback`。入口是 `interaction.interaction_manager.MediaPipeInteractionManager.process()`。

## 已实现功能

- 张开手掌持续 0.6 秒激活连续控制模式；
- 张掌、握拳、点赞和拇指食指捏合识别；
- 左右挥手轨迹识别；
- 食指空中指针和平滑；
- 静态命令保持确认；
- 命令冷却、事件去重、低置信度过滤；
- 手势名称、置信度、激活进度和冷却时间反馈。
- 双手距离变化控制教程图片缩放；
- 摄像头测试数据和事件统计报告。

## 调用方式

```python
from interaction import MediaPipeInteractionManager

manager = MediaPipeInteractionManager()
result = manager.process(hand_frame)

for event in result.events:
    workflow_engine.handle(event)

ui.show_interaction_feedback(result.feedback)
```

必须对每个摄像头帧调用一次同一个 `manager` 实例，不能每帧重新创建，否则轨迹、保持时间和冷却状态会丢失。

## 手势映射

| 手势 | 事件 | 防误触规则 |
|---|---|---|
| 张开手掌 | `ACTIVATE` | 连续保持 0.6 秒 |
| 向右挥手 | `NEXT_STEP` | 掌心轨迹、水平距离、速度、方向一致性 |
| 向左挥手 | `PREVIOUS_STEP` | 掌心轨迹、水平距离、速度、方向一致性 |
| 点赞 | `COMPLETE_STEP` | 激活后连续保持 0.3 秒 |
| 握拳 | `PAUSE_RESUME` | 激活后连续保持 0.3 秒 |
| 食指移动 | `POINTER_MOVE` | 仅在命令模式中输出并平滑 |
| 拇指食指捏合 | `POINTER_CLICK` | 掌宽归一化距离并保持 0.3 秒 |
| 双手靠近或分开 | `ZOOM_IMAGE` | 双掌心距离变化超过阈值，连续输出缩放倍数 |

一次流程命令执行后进入约0.8秒冷却，冷却结束仍保持激活，无须重新张掌。静态手势必须先松开才能再次触发；连续8秒没有执行命令时自动退出控制模式。

## 独立验证

不需要摄像头即可运行：

```powershell
python scripts\demo_interaction.py
python -m unittest discover -s tests -v
```

测试覆盖四种静态手势、左右挥手、抖动拒绝、垂直运动拒绝、激活保持、冷却、低置信度过滤和重复触发抑制。

## 摄像头验证

首次运行先下载 MediaPipe 官方 Hand Landmarker 模型：

```powershell
python scripts\download_hand_model.py
```

然后启动摄像头测试：

```powershell
python scripts\test_gestures_camera.py
```

窗口会绘制21个关键点，并显示当前手势、置信度、激活进度、冷却时间和最近一次命令。先张开手掌保持约0.6秒，看到 `Gate: active` 后再做挥手、点赞、握拳或捏合。按 `R` 重置，按 `Q` 或 `Esc` 退出。

如果默认摄像头不是0号，可以使用：

```powershell
python scripts\test_gestures_camera.py --camera 1
```

双手缩放需要先进入 `active`，然后让两只手同时出现在画面内。两手分开时输出大于1的缩放倍数，两手靠近时输出小于1的缩放倍数。成员四收到 `ZOOM_IMAGE` 后，将当前图片缩放比例乘以事件的 `value` 即可。

需要为实验报告记录一次测试数据时运行：

```powershell
python scripts\test_gestures_camera.py --report data\gesture-report.json
```

退出后会生成 JSON，记录总帧数、检测到手的帧比例、平均手势置信度、各手势出现帧数和各事件触发次数。它用于整理实验数据，不应直接当作准确率；准确率还需要人工标注每次尝试是否识别正确。

## 参数调整

项目默认值位于 `config/settings.py`；算法构造参数位于 `InteractionManagerConfig`。接入真实摄像头后，应使用不同人员、距离和光线采集数据，再调整：

- `pinch_ratio_threshold`：捏合距离相对掌宽的比例；
- `swipe_min_distance`：挥手最小归一化水平距离；
- `activation_hold_seconds`：张掌激活保持时间；
- `static_command_hold_seconds`：点赞、握拳、捏合保持时间；
- `cooldown_seconds`：完成一次命令后的冷却时间。
- `command_window_seconds`：冷却结束后无操作自动退出的等待时间。
