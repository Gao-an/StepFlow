# 分工 1 技术报告：手部视觉识别（MediaPipe + 21 关键点）

> 本文档对应课程大作业 StepFlow 的**分工 1（视觉识别与 MediaPipe）**，说明交付内容、技术方案、关键实现、测试结果与后续工作，可直接作为答辩讲稿与报告素材。

## 1. 任务范围与验收对照

分工文档中分工 1 的职责：摄像头采集、MediaPipe 关键点检测、21 点坐标转换、平滑、标定、调试窗口，产出 0~1 归一化坐标的 `HandFrame`，供分工 2 的手势层使用。

| 验收项 | 实现位置 | 状态 |
| --- | --- | --- |
| 普通室内光线下连续识别一只手 | `vision/hand_detector.py` `MediaPipeHandDetector` + `vision/tracker.py` | 已实现 |
| 手离开画面返回不崩溃 | `vision/tracker.py` `TrackingUpdate` 状态机（`tracking/lost/waiting/stopped`） | 已实现，单元测试覆盖 |
| 左右手判定正确 | `vision/mediapipe_bridge.py` `flip_handedness` / `mirrored_input` | 已实现，单元测试覆盖 |
| 镜像预览与真实方向一致 | `vision/camera.py`（相机侧 `cv2.flip`）+ 标签翻转 | 已实现 |
| 未装 MediaPipe 也能使用 HandFrame | `vision/mediapipe_bridge.py` 不 import mediapipe；`MockHandDetector` | 已实现 |
| 可调试 | `scripts/vision_debug.py`（真实摄像头 / 无摄像头合成演示） | 已实现 |

## 2. 技术选型

- **MediaPipe Hands / Hand Landmarker**：Google 的轻量手部关键点模型，22 个自由度的手部拓扑，CPU 上可实时（本机 Python 3.15 对应 `mediapipe 1.3.0`，wheel 为 `py3-none-win_amd64`）。21 个关键点的归一化坐标与截图预览天然对齐。
- **OpenCV（opencv-python）**：只用于取帧、镜像、绘制与显示；通过 `Camera` 抽象隔离，测试里可以替换成假相机。
- **双后端策略**：`mediapipe.tasks.python.vision.HandLandmarker`（新版，需 `hand_landmarker.task` 模型文件，自动下载并缓存到 `resources/models/`）优先；若 wheel 中不存在 tasks 接口则回退 `mediapipe.solutions.hands`（旧版图），两条路径都转换成同一种 `HandFrame`，上层无感知。

## 3. 系统架构与数据流

```
OpenCVCamera.read() ──(BGR 帧, 已镜像)──┐
                                       ▼
                         MediaPipeHandDetector.detect(frame)
                                       │  原始 21 点 + handedness + score
                                       ▼
                         mediapipe_bridge.from_mediapipe_result()
                                       │  HandFrame（归一化坐标、标签已翻转）
                                       ▼
                         calibration.filter_hands()  ← 置信度 / 工作区 / 主手
                                       ▼
                         hand_smoother.HandSmoother  ← 按手分槽 EMA
                                       ▼
                         overlay.render()            ← 骨架 + HUD（可选）
                                       ▼
                         HandTracker.read() → TrackingUpdate
                                       ▼
                               UI（分工 4）/ 手势层（分工 2）
```

模块之间只依赖 `models/hand.py` 的冻结接口（`HandLandmark`、`DetectedHand`、`HandFrame`），不传递 MediaPipe 原生对象，保证分工可以并行。

## 4. 关键实现

### 4.1 21 关键点与坐标系

MediaPipe 的 21 个关键点按固定顺序：0 腕、1–4 拇指、5–8 食指、9–12 中指、13–16 无名指、17–20 小指。每个点给出 `(x, y, z)`：

- `x, y` 为**归一化图像坐标**（0~1，左上角原点），与分辨率无关，便于分工 4 的摄像头预览和分工 2 的空中指针直接使用；
- `z` 为相对手腕的深度（以手腕处为原点的近似值），本项目仅保留、不做手势判断，避免小样本下的噪声。

`landmarks_to_hand_landmarks()` 强制校验 21 点，防止 MediaPipe 异常输出把错误数据带进业务层。

### 4.2 镜像与左右手判定（最常见 bug）

摄像头预览通常是**镜像**的（自拍视角，右手出现在画面右侧）。MediaPipe 的 `handedness` 是根据**送入模型的那张图**判定的：若画面已镜像，模型返回的 "Left" 实际是用户右手。处理规则：

1. `OpenCVCamera(mirror=True)` 在取帧后 `cv2.flip(frame, 1)`；
2. `MediaPipeHandDetector(mirrored_input=True)`（默认）在转换时调用 `flip_handedness()` 把 left/right 互换；
3. 单元测试 `test_build_hand_frame_mirrors_labels_by_default` 与 `test_build_hand_frame_keeps_labels_when_not_mirrored` 锁定该行为。

### 4.3 平滑（抑制抖动）

原始关键点逐帧抖动明显（指尖 ±2~4% 画面宽度）。采用**指数移动平均**（EMA）：

```
p_t = α·raw_t + (1-α)·p_{t-1},  α = 0.35（AppSettings.landmark_smoothing_alpha）
```

- 单帧延迟低、无窗口缓存、无需历史序列；
- `LandmarkSmoother` 负责单只手；新增 `HandSmoother` 按左右手**分槽**平滑，避免两只手互相污染；
- `forget_after_seconds=0.35`：手消失 0.35 秒后清除该手历史，换人/换手时不会继承旧位置；
- `alpha=1.0` 即关闭平滑（调试用，`--alpha 1`）。

### 4.4 标定与工作区

`CalibrationProfile` 集中所有可调参数（最大手数、检测/跟踪置信度、平滑系数、是否镜像、主手偏好、工作区），`WorkArea` 规定归一化坐标下的有效区域（默认 5%~95%），手中心（关键点 9，中指掌指关节，比指尖稳定）落在区域外则忽略，减少画面边缘误触发。

`inspect_calibration_frame()` 给 UI 提供"请把手放进画面""光线不足"等提示文案，分工 4 可直接绑定。

### 4.5 容错与状态机

`TrackingUpdate.status` 四态：

| 状态 | 含义 | UI 建议 |
| --- | --- | --- |
| `tracking` | 检测到至少一只手 | 正常显示，进入手势识别 |
| `lost` | 刚丢失（≤1.5s） | 保持最后画面，暂不派发新事件 |
| `waiting` | 持续无手 | 显示"请举手开始" |
| `stopped` | 相机/视频流结束 | 停止刷新循环 |

相机读帧失败、模型初始化失败、手离开画面都只改变状态，不抛异常到 UI；`HandTracker.close()` 幂等。

### 4.6 可测试性

- `mediapipe_bridge.py` **不 import mediapipe**，只按鸭子类型（`x/y/z` 属性）转换，因此 21 点校验、镜像翻转、置信度过滤、tasks/legacy 两种结果格式都可以在没装 MediaPipe 的机器上单测；
- `HandTracker` 依赖 `Camera`/`HandDetector` 抽象，测试用 `FakeCamera` + `CountingDetector` 覆盖"有手/无帧/已关闭/分辨率传递"；
- 无摄像头时可跑 `scripts/vision_debug.py --demo`：内置合成动画手（21 点模板 + 抖动 + 旋转），演示平滑与 HUD，也可用于录屏和报告截图。

## 5. 代码清单（分工 1 交付）

| 文件 | 说明 |
| --- | --- |
| `vision/camera.py` | `Camera` 抽象 + `OpenCVCamera`（保持原实现） |
| `vision/hand_detector.py` | `HandDetector` 抽象、`MockHandDetector`、`MediaPipeHandDetector`（双后端 + 模型自动下载）、`create_detector` |
| `vision/mediapipe_bridge.py` | MediaPipe 结果 → `HandFrame` 的纯转换层（无 mediapipe 依赖） |
| `vision/hand_smoother.py` | `LandmarkSmoother`（原实现）+ `HandSmoother`（按手分槽 + 遗忘） |
| `vision/calibration.py` | `CalibrationResult`、`WorkArea`、`CalibrationProfile`、`filter_hands`、`inspect_calibration_frame` |
| `vision/overlay.py` | 21 点骨架连线、指尖高亮、FPS/置信度/状态 HUD |
| `vision/tracker.py` | `HandTracker` 管线与 `TrackingUpdate` 状态机 |
| `scripts/vision_debug.py` | 调试入口：真实摄像头 / `--demo` 合成手、快照、JSON 记录 |
| `tests/test_vision.py` | 30 个单元测试 |

## 6. 测试与验证

```
# 单元测试（不需要摄像头、不需要 mediapipe）
cd StepFlow
python -m unittest discover -s tests -t . -v
```

结果：**30 个测试全部通过**（Ran 30 tests, OK）。覆盖范围：21 点校验、左右手镜像翻转、低置信度过滤、tasks/legacy 两种结果解析、EMA 数值正确性、α 边界、双手机平滑隔离、丢手遗忘、工作区与主手过滤、标定提示、Mock 检测器、Tracker 四种状态与资源释放。

回归：`python main.py` 仍可正常跑通原有演示流程（输出 4 步流程与事件），说明分工 1 的改动没有破坏既有模块。

## 7. 性能与调试方法

```bash
# 真实摄像头（模型已随仓库提供）
python scripts/vision_debug.py --camera 0

# 无摄像头演示（合成手动画，含平滑与 HUD）
python scripts/vision_debug.py --demo --record artifacts/demo.jsonl

# 调整平滑（legacy 后端仅 mediapipe<0.10 可用）
python scripts/vision_debug.py --backend legacy --alpha 0.5
```

窗口按键：`q` 退出、`s` 保存快照（PNG + 关键点 JSON，方便写报告）、`m` 切换镜像标签、`f` 打印 FPS、空格暂停。

实测数据（本机 CPU 实测；本机无摄像头，摄像头相关指标需在目标机补测）：

| 指标 | 实测值 | 说明 |
| --- | --- | --- |
| 模型加载（`open()`） | 1.09 s | tasks 后端，`HandLandmarker.create_from_options` |
| 单帧推理延迟 | 首帧 39 ms，随后 14.9~15.1 ms | 640×480 空画面，CPU + XNNPACK |
| 推理吞吐上限 | ≈ 65 FPS | 不含摄像头读帧与绘制开销 |
| 渲染开销 | 可忽略 | 960×540 demo 整体 ~256 FPS（无 vsync 限制） |
| 分辨率 | 640×480 | 默认摄像头 |
| 摄像头平均 FPS | 待实测 | 预期 20~30，随设备与光照波动 |
| 单手检测率 | 待实测 | 验收项：普通室内光线连续识别一只手 |
| 关键点抖动（平滑前/后） | 待实测 | 用 `--record` 的 JSONL 对比 `--alpha 1` 与 `--alpha 0.35` |

> 说明：本机 `Get-PnpDevice -Class Camera,Image` 未发现摄像头，因此"检测率、摄像头 FPS、抖动抑制"三项需在有摄像头的机器上运行 `python scripts/vision_debug.py` 后补测；模型文件已随仓库放在 `resources/models/hand_landmarker.task`（7.8 MB），故意保留在版本库里，避免首次运行再联网下载。

## 8. 局限与下一步

1. **遮挡与极端光照**：MediaPipe 在手指互挡、逆光时置信度骤降，目前靠 `min_detection_confidence=0.60` 过滤，后续可加入"上一帧位置预测 + IoU 匹配"做短时跟踪；
2. **只有 2D 坐标可用**：`z` 值精度低，捏合、点击等手势建议统一用 `x, y` 的归一化距离（分工 2 已按此设计 `pinch_threshold`）；
3. **单摄像头**：多人场景只取置信度最高的手（或按 `preferred_hand` 指定主手），不做身份区分；
4. **模型文件**：首次运行需要联网下载 `hand_landmarker.task`（约 8 MB）；离线环境可手动放入 `resources/models/` 并用 `--model-path` 指定。

## 9. 与团队约定的接口对齐

- 输出 `HandFrame(timestamp, hands, frame_width, frame_height)`，其中 `hands` 为 `DetectedHand(handedness, landmarks, confidence)`，`landmarks` 长度恒为 21；
- 坐标全部为 0~1 归一化（原点左上角），与 `docs/interfaces-v1.md` 一致；
- 不向上层抛 MediaPipe 原生对象；`HandFrame.annotated_frame` 仅作为预览帧透传，业务层可忽略。
