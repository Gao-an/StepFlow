"""OpenCV-based live application for StepFlow.

This is the dependency-light graphical fallback requested for the course demo:
it shows the camera, hand skeleton, current tutorial step, timer, checklist,
gesture recognition status and keyboard fallback controls in one window.

The workflow rules remain in ``workflow.WorkflowEngine``; this module only draws
state and forwards input events through :class:`LiveController`.
"""

from __future__ import annotations

import argparse
import sys
import threading
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from config.settings import AppSettings  # noqa: E402
from interaction.interaction_manager import (  # noqa: E402
    InteractionManagerConfig,
    MediaPipeInteractionManager,
)
from models.workflow import StepType, WorkflowStatus  # noqa: E402
from services.history import SQLiteHistoryRecorder  # noqa: E402
from services.speech import ConsoleSpeechService, Pyttsx3SpeechService  # noqa: E402
from services.storage import SQLiteStepFlowRepository  # noqa: E402
from ui.chinese_text import (  # noqa: E402
    bgr_to_pil,
    draw_wrapped,
    load_font,
    pil_to_bgr,
    rounded_rectangle,
)
from ui.live_controller import GATE_LABELS_ZH, LiveController  # noqa: E402
from ui.runtime_view import format_state  # noqa: E402
from ui.widgets import button_row, find_button  # noqa: E402
from workflow.timer_manager import TimerManager  # noqa: E402
from workflow.workflow_engine import WorkflowEngine  # noqa: E402
from workflow.workflow_loader import load_workflow  # noqa: E402


WINDOW_NAME = "StepFlow - Gesture Guide"
WIDTH, HEIGHT = 1600, 900
DISPLAY_WIDTH, DISPLAY_HEIGHT = 1200, 675
CAMERA_BOX = (40, 142, 888, 570)

HAND_CONNECTIONS = (
    (0, 1), (1, 2), (2, 3), (3, 4),
    (0, 5), (5, 6), (6, 7), (7, 8),
    (5, 9), (9, 10), (10, 11), (11, 12),
    (9, 13), (13, 14), (14, 15), (15, 16),
    (13, 17), (17, 18), (18, 19), (19, 20), (0, 17),
)

STATUS_ZH = {
    WorkflowStatus.READY: "准备开始",
    WorkflowStatus.RUNNING: "进行中",
    WorkflowStatus.PAUSED: "已暂停",
    WorkflowStatus.COMPLETED: "已完成",
}

STEP_TYPE_ZH = {
    StepType.INSTRUCTION: "操作说明",
    StepType.TIMED: "计时步骤",
    StepType.CHECKLIST: "清单确认",
}

GESTURE_ZH = {
    "open_palm": "张开手掌",
    "fist": "握拳",
    "thumbs_up": "点赞",
    "pinch": "捏合",
    "swipe_left": "向左挥手",
    "swipe_right": "向右挥手",
    "two_hand_zoom": "双手缩放",
}

BUTTON_SPECS = [
    (ord("a"), "上一步"),
    (ord("d"), "下一步"),
    (13, "完成"),
    (ord("t"), "计时"),
    (ord("p"), "暂停"),
    (ord("c"), "朗读"),
    (ord("r"), "重开"),
]


def resolve_workflow(value: str | None, settings: AppSettings) -> Path:
    if not value:
        return settings.demo_workflow_path

    candidate = Path(value)
    if candidate.exists():
        return candidate

    directory = settings.workflow_directory
    for path in sorted(directory.glob("*.json")):
        if path.stem == value or path.name == value:
            return path
        try:
            workflow = load_workflow(path)
        except Exception:
            continue
        if workflow.id == value:
            return path

    available = ", ".join(p.stem for p in directory.glob("*.json"))
    raise FileNotFoundError(f"找不到流程 {value!r}，可选：{available}")


def list_workflows(settings: AppSettings) -> list[tuple[str, str, int]]:
    result = []
    for path in sorted(settings.workflow_directory.glob("*.json")):
        if path.name == "workflow.schema.json":
            continue
        try:
            workflow = load_workflow(path)
            result.append((path.stem, workflow.name, len(workflow.steps)))
        except Exception:
            result.append((path.stem, "（无法解析）", 0))
    return result


def build_engine(
    workflow_path: Path,
    settings: AppSettings,
    restore: bool = True,
) -> WorkflowEngine:
    workflow = load_workflow(workflow_path)
    repository = SQLiteStepFlowRepository(settings.database_path)
    repository.initialize()
    repository.save_workflow(workflow)
    history = SQLiteHistoryRecorder(settings.database_path)
    return WorkflowEngine(
        workflow,
        TimerManager(),
        repository=repository,
        history=history,
        auto_restore=restore,
    )


def build_manager(settings: AppSettings) -> MediaPipeInteractionManager:
    return MediaPipeInteractionManager(
        InteractionManagerConfig(
            min_hand_confidence=settings.min_hand_confidence,
            activation_hold_seconds=settings.activation_hold_seconds,
            command_window_seconds=settings.command_window_seconds,
            cooldown_seconds=settings.command_cooldown_seconds,
            static_command_hold_seconds=settings.static_command_hold_seconds,
            pinch_ratio_threshold=settings.pinch_threshold,
            swipe_min_distance=settings.swipe_min_distance,
            pointer_smoothing=settings.pointer_smoothing,
        )
    )


def play_timer_alarm() -> None:
    def beep() -> None:
        try:
            import winsound

            winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)
        except Exception:
            print("\a[计时结束]")

    threading.Thread(target=beep, daemon=True).start()


def format_seconds(value: float | None) -> str:
    if value is None:
        return "--:--"
    seconds = max(0, int(value + 0.999))
    return f"{seconds // 60:02d}:{seconds % 60:02d}"


def enable_windows_dpi_awareness() -> None:
    """Prevent Windows bitmap stretching and coordinate virtualization."""
    if sys.platform != "win32":
        return
    try:
        import ctypes

        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


def display_size_for_work_area(work_w: int, work_h: int) -> tuple[int, int]:
    """Calculate a large initial window for high-DPI Windows displays."""
    if work_w <= 320 or work_h <= 240:
        return DISPLAY_WIDTH, DISPLAY_HEIGHT
    # The 2.0 cap keeps 4K screens usable while allowing 200% scaled laptops
    # to show the interface at approximately its intended physical size.
    scale = min(2.0, (work_w - 40) / WIDTH, (work_h - 96) / HEIGHT)
    scale = max(0.72, scale)
    return int(WIDTH * scale), int(HEIGHT * scale)


def fit_display_size() -> tuple[int, int]:
    """Fit the 16:9 canvas into the real Windows work area."""
    try:
        import ctypes
        from ctypes import wintypes

        class Rect(ctypes.Structure):
            _fields_ = [
                ("left", wintypes.LONG),
                ("top", wintypes.LONG),
                ("right", wintypes.LONG),
                ("bottom", wintypes.LONG),
            ]

        rect = Rect()
        ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rect), 0)
        return display_size_for_work_area(
            rect.right - rect.left,
            rect.bottom - rect.top,
        )
    except Exception:
        return DISPLAY_WIDTH, DISPLAY_HEIGHT


def fit_frame(frame, box_w: int, box_h: int):
    import cv2

    h, w = frame.shape[:2]
    scale = min(box_w / w, box_h / h)
    new_w, new_h = max(1, int(w * scale)), max(1, int(h * scale))
    return cv2.resize(frame, (new_w, new_h), interpolation=cv2.INTER_AREA)


def cover_frame(frame, box_w: int, box_h: int):
    """Resize and center-crop a frame so it fills the whole preview box."""
    import cv2

    h, w = frame.shape[:2]
    scale = max(box_w / w, box_h / h)
    new_w, new_h = max(box_w, int(w * scale)), max(box_h, int(h * scale))
    resized = cv2.resize(frame, (new_w, new_h), interpolation=cv2.INTER_AREA)
    x_off = max(0, (new_w - box_w) // 2)
    y_off = max(0, (new_h - box_h) // 2)
    return resized[y_off:y_off + box_h, x_off:x_off + box_w]


def draw_hand_skeleton(frame, hand) -> None:
    import cv2

    h, w = frame.shape[:2]
    points = [(int(p.x * w), int(p.y * h)) for p in hand.landmarks]
    for start, end in HAND_CONNECTIONS:
        cv2.line(frame, points[start], points[end], (92, 214, 138), 2, cv2.LINE_AA)
    for x, y in points:
        cv2.circle(frame, (x, y), 3, (255, 176, 74), -1, cv2.LINE_AA)


def load_step_image(step, max_w: int, max_h: int):
    if not step.image_path:
        return None
    import cv2
    import numpy as np
    from PIL import Image

    path = PROJECT_ROOT / step.image_path
    if not path.exists():
        return None
    data = np.fromfile(str(path), dtype=np.uint8)
    image = cv2.imdecode(data, cv2.IMREAD_COLOR)
    if image is None:
        return None
    image = fit_frame(image, max_w, max_h)
    return bgr_to_pil(image)


def render_window(
    canvas_bgr,
    controller: LiveController,
    camera_status: str,
    fps: float,
    layout: dict | None = None,
    mouse_pos: tuple[int, int] | None = None,
    camera_frame=None,
):
    from PIL import Image

    state = controller.engine.state()
    feedback = controller.last_feedback
    image = bgr_to_pil(canvas_bgr)
    draw = ImageDrawShim(image)
    fonts = {
        "title": load_font(34, True),
        "h2": load_font(23, True),
        "body": load_font(21),
        "small": load_font(17),
        "timer": load_font(54, True),
        "number": load_font(20, True),
    }

    bg = (17, 22, 29)
    panel = (28, 35, 45)
    panel_2 = (37, 46, 59)
    text = (235, 241, 248)
    muted = (151, 166, 184)
    accent = (74, 144, 226)
    green = (72, 199, 142)
    orange = (245, 178, 74)
    red = (239, 104, 104)

    draw.rectangle((0, 0, WIDTH, 78), fill=(22, 29, 39))
    draw.text((28, 18), "StepFlow", font=fonts["title"], fill=text)
    draw.text((218, 29), state.workflow_name, font=fonts["body"], fill=muted)
    status_color = {
        WorkflowStatus.RUNNING: green,
        WorkflowStatus.PAUSED: orange,
        WorkflowStatus.COMPLETED: accent,
    }.get(state.status, muted)
    status_text = STATUS_ZH.get(state.status, state.status.value)
    rounded_rectangle(draw, (1320, 20, 1568, 58), 18, panel_2)
    draw.text((1350, 27), f"状态：{status_text}", font=fonts["number"], fill=status_color)

    # Left camera card. The video frame is pasted after the card background;
    # otherwise the opaque rounded panel would cover the camera image.
    rounded_rectangle(draw, (24, 96, 904, 650), 18, panel)
    draw.text((48, 112), "摄像头预览", font=fonts["h2"], fill=text)
    draw.text((760, 119), f"{fps:4.1f} FPS", font=fonts["small"], fill=muted)

    video_x1, video_y1, video_x2, video_y2 = CAMERA_BOX
    video_w = video_x2 - video_x1
    video_h = video_y2 - video_y1
    rounded_rectangle(draw, CAMERA_BOX, 14, (9, 13, 19))
    if camera_frame is not None:
        preview = cover_frame(camera_frame, video_w, video_h)
        preview_image = bgr_to_pil(preview)
        image.paste(preview_image, (video_x1, video_y1))
    else:
        message = camera_status or "正在启动摄像头…"
        draw_wrapped(
            draw,
            (video_x1 + 32, 286),
            message,
            fonts["body"],
            muted,
            video_w - 64,
            line_spacing=8,
        )

    # Mouse/touch-friendly fallback controls.
    rounded_rectangle(draw, (40, 586, 888, 642), 14, (23, 30, 40))
    buttons = button_row(BUTTON_SPECS, 48, 594, 832, height=40, gap=8)
    if layout is not None:
        layout["buttons"] = buttons
    for button in buttons:
        hovered = mouse_pos is not None and button.contains(*mouse_pos)
        fill = accent if hovered else panel_2
        rounded_rectangle(draw, button.rect, 12, fill)
        x1, y1, x2, y2 = button.rect
        bbox = draw.textbbox((0, 0), button.label, font=fonts["small"])
        text_w = bbox[2] - bbox[0]
        text_h = bbox[3] - bbox[1]
        draw.text(
            (x1 + (x2 - x1 - text_w) / 2, y1 + (y2 - y1 - text_h) / 2 - 2),
            button.label,
            font=fonts["small"],
            fill=text,
        )

    # Gesture status card.
    rounded_rectangle(draw, (24, 670, 904, 864), 18, panel)
    gate = GATE_LABELS_ZH.get(feedback.gate_state, feedback.gate_state)
    gesture = GESTURE_ZH.get(feedback.gesture_name or "", feedback.gesture_name or "未识别")
    draw.text((48, 690), f"手势：{gesture}", font=fonts["body"], fill=text)
    draw.text((48, 724), f"控制门：{gate}", font=fonts["body"], fill=accent)
    bar_x, bar_y, bar_w, bar_h = 48, 766, 520, 14
    rounded_rectangle(draw, (bar_x, bar_y, bar_x + bar_w, bar_y + bar_h), 7, panel_2)
    fill_w = int(bar_w * max(0.0, min(1.0, feedback.activation_progress)))
    if fill_w > 0:
        rounded_rectangle(draw, (bar_x, bar_y, bar_x + fill_w, bar_y + bar_h), 7, green)
    cooldown = max(0.0, feedback.cooldown_remaining_seconds)
    draw.text((590, 760), f"冷却 {cooldown:.1f}s", font=fonts["small"], fill=muted)
    notice = controller.visible_notice()
    if notice:
        draw_wrapped(draw, (48, 806), notice, fonts["small"], orange, 820, line_spacing=4)
    else:
        draw.text(
            (48, 808),
            "张掌保持激活 → 左右挥手切换步骤；点赞完成，握拳暂停。",
            font=fonts["small"],
            fill=muted,
        )
    draw.text((48, 833), "也可点击预览区底部按钮；键盘：→ 下一步  ← 上一步  Enter 完成  T 计时  P 暂停",
              font=fonts["small"], fill=muted)

    # Right workflow card.
    rounded_rectangle(draw, (928, 96, 1576, 864), 18, panel)
    step_no = state.current_step_index + 1
    draw.text((960, 122), f"步骤 {step_no}/{state.total_steps}", font=fonts["h2"], fill=accent)
    progress = step_no / state.total_steps
    rounded_rectangle(draw, (960, 162, 1544, 174), 6, panel_2)
    rounded_rectangle(draw, (960, 162, 960 + int(584 * progress), 174), 6, accent)

    step = state.current_step
    y = draw_wrapped(draw, (960, 196), step.title, fonts["title"], text, 584, line_spacing=10)
    y += 10
    type_text = STEP_TYPE_ZH.get(step.step_type, step.step_type.value)
    rounded_rectangle(draw, (960, y, 1080, y + 34), 14, panel_2)
    draw.text((978, y + 5), type_text, font=fonts["small"], fill=orange)
    y += 54

    y = draw_wrapped(draw, (960, y), step.instruction, fonts["body"], text, 584, 10)
    y += 14

    if step.checklist_items:
        checked = step.id in state.completed_step_ids or state.status == WorkflowStatus.COMPLETED
        for item in step.checklist_items:
            mark = "☑" if checked else "☐"
            draw.text((970, y), mark, font=fonts["body"], fill=green if checked else muted)
            y = draw_wrapped(draw, (1008, y), item, fonts["body"], text, 536, 8)
            y += 8

    step_image = load_step_image(step, 520, 170)
    if step_image is not None:
        image_x, image_y = 960, min(y + 8, 650)
        image.paste(step_image, (image_x, image_y))
        y = image_y + step_image.height + 16

    if state.timer_remaining_seconds is not None:
        timer_text = format_seconds(state.timer_remaining_seconds)
        timer_font = fonts["timer"]
        timer_color = red if state.timer_remaining_seconds == 0 else text
    elif step.duration_seconds:
        timer_text = format_seconds(float(step.duration_seconds))
        timer_font = fonts["timer"]
        timer_color = text
    else:
        timer_text = "本步骤无需计时"
        timer_font = fonts["h2"]
        timer_color = muted
    rounded_rectangle(draw, (960, 720, 1544, 824), 16, panel_2)
    draw.text((986, 738), "步骤计时", font=fonts["small"], fill=muted)
    timer_y = 762 if step.duration_seconds else 770
    draw.text((986, timer_y), timer_text, font=timer_font, fill=timer_color)
    draw.text((1260, 778), f"最近指令：{controller.last_command}", font=fonts["small"], fill=muted)

    if state.status == WorkflowStatus.COMPLETED:
        overlay = Image.new("RGBA", image.size, (8, 12, 18, 178))
        image.paste(overlay, (0, 0), overlay)
        draw = ImageDrawShim(image)
        draw.text((610, 390), "流程已完成", font=load_font(52, True), fill=(255, 255, 255))
        draw.text((520, 462), "点击“重开”或按 R 重新开始，按 Q 退出", font=fonts["body"], fill=(220, 230, 240))

    return pil_to_bgr(image)


class ImageDrawShim:
    """Small wrapper so rendering code can keep a Pillow draw reference."""

    def __init__(self, image):
        from PIL import ImageDraw

        self._image = image
        self._draw = ImageDraw.Draw(image)

    def __getattr__(self, name):
        return getattr(self._draw, name)


def run_app(args: argparse.Namespace, settings: AppSettings) -> int:
    import cv2
    import numpy as np

    enable_windows_dpi_awareness()
    display_width, display_height = fit_display_size()
    display_size = {"width": display_width, "height": display_height}

    workflow_path = resolve_workflow(args.workflow, settings)
    engine = build_engine(workflow_path, settings, restore=not args.fresh)
    speech = Pyttsx3SpeechService() if args.voice else ConsoleSpeechService()
    manager = None if args.no_camera else build_manager(settings)
    controller = LiveController(engine=engine, speech=speech, interaction_manager=manager)

    camera = None
    detector = None
    camera_status = "键盘备用模式：可使用右侧快捷键完成全部流程。" if args.no_camera else ""
    if not args.no_camera:
        from vision.camera import OpenCVCamera
        from vision.hand_detector import MediaPipeHandDetector

        try:
            camera = OpenCVCamera(args.camera)
            camera.open()
            detector = MediaPipeHandDetector(
                model_path=settings.hand_model_path,
                min_detection_confidence=settings.min_hand_confidence,
                min_tracking_confidence=0.5,
            )
            detector.open()
        except Exception as exc:
            camera_status = (
                f"摄像头或手势模型暂不可用：{exc}\n"
                "已切换为键盘备用模式；可重新运行并添加 --no-camera 跳过摄像头初始化。"
            )
            if detector is not None:
                detector.close()
            if camera is not None:
                camera.close()
            detector = None
            camera = None

    cv2.namedWindow(WINDOW_NAME, cv2.WINDOW_AUTOSIZE)
    cv2.resizeWindow(WINDOW_NAME, display_width, display_height)

    layout: dict = {"buttons": []}
    mouse_state: dict = {"position": None, "clicks": []}

    def on_mouse(event, x, y, _flags, _param) -> None:
        # The window shows a scaled image, while hit rectangles use the
        # original 1600x900 render coordinates.
        render_x = int(x * WIDTH / display_size["width"])
        render_y = int(y * HEIGHT / display_size["height"])
        mouse_state["position"] = (render_x, render_y)
        if event == cv2.EVENT_LBUTTONDOWN:
            button = find_button(layout["buttons"], render_x, render_y)
            if button is not None:
                mouse_state["clicks"].append(button.key)

    cv2.setMouseCallback(WINDOW_NAME, on_mouse)

    fps = 0.0
    fps_frame_count = 0
    fps_started_at = time.monotonic()
    frames = 0
    window_positioned = False

    try:
        while True:
            canvas = np.zeros((HEIGHT, WIDTH, 3), dtype=np.uint8)
            camera_frame = None
            if camera is not None:
                ok, frame = camera.read()
                if not ok:
                    camera_status = "摄像头读取失败，已保留键盘操作。"
                    camera.close()
                    camera = None
                else:
                    camera_status = ""
                    if detector is not None:
                        try:
                            hand_frame = detector.detect(frame)
                        except Exception:
                            # A single bad frame should not freeze the preview.
                            hand_frame = None
                        if hand_frame is not None:
                            controller.process_hand_frame(hand_frame)
                            for hand in hand_frame.hands:
                                draw_hand_skeleton(frame, hand)
                    camera_frame = frame

            if controller.poll_timer_alarm():
                play_timer_alarm()

            while mouse_state["clicks"]:
                controller.handle_key(mouse_state["clicks"].pop(0))

            rendered = render_window(
                canvas,
                controller,
                camera_status,
                fps,
                layout=layout,
                mouse_pos=mouse_state["position"],
                camera_frame=camera_frame,
            )
            interpolation = cv2.INTER_AREA if display_width <= WIDTH else cv2.INTER_CUBIC
            display_frame = cv2.resize(
                rendered,
                (display_width, display_height),
                interpolation=interpolation,
            )
            cv2.imshow(WINDOW_NAME, display_frame)
            if not window_positioned:
                cv2.moveWindow(WINDOW_NAME, 0, 0)
                window_positioned = True
            key = cv2.waitKeyEx(20)
            if key != -1 and not controller.handle_key(key):
                break
            if cv2.getWindowProperty(WINDOW_NAME, cv2.WND_PROP_VISIBLE) < 1:
                break

            frames += 1
            fps_frame_count += 1
            fps_elapsed = time.monotonic() - fps_started_at
            if fps_elapsed >= 0.5:
                fps = fps_frame_count / fps_elapsed
                fps_frame_count = 0
                fps_started_at = time.monotonic()
            if args.max_frames and frames >= args.max_frames:
                break
    finally:
        if detector is not None:
            detector.close()
        if camera is not None:
            camera.close()
        cv2.destroyAllWindows()
    return 0


def parse_args(argv=None) -> argparse.Namespace:
    settings = AppSettings()
    parser = argparse.ArgumentParser(description="StepFlow 手势分步助手")
    parser.add_argument("--workflow", help="流程文件名、stem 或 workflow.id")
    parser.add_argument("--camera", type=int, default=settings.camera_id)
    parser.add_argument("--no-camera", action="store_true", help="仅使用键盘备用操作")
    parser.add_argument("--fresh", action="store_true", help="本次不恢复上次进度，从第一步开始")
    parser.add_argument("--voice", action="store_true", help="启用 pyttsx3 语音朗读")
    parser.add_argument("--list", action="store_true", help="列出内置流程后退出")
    parser.add_argument("--check", action="store_true", help="初始化引擎并打印状态后退出")
    parser.add_argument("--max-frames", type=int, help=argparse.SUPPRESS)
    return parser.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    settings = AppSettings()

    if args.list:
        for stem, name, count in list_workflows(settings):
            print(f"{stem:28s} {name}（{count} 步）")
        return 0

    try:
        workflow_path = resolve_workflow(args.workflow, settings)
    except (FileNotFoundError, Exception) as exc:
        print(f"流程加载失败：{exc}")
        return 2

    if args.check:
        engine = build_engine(workflow_path, settings, restore=not args.fresh)
        print(format_state(engine.state()))
        return 0

    try:
        return run_app(args, settings)
    except ModuleNotFoundError as exc:
        print(f"缺少图形/视觉依赖：{exc.name}")
        print("请先运行：python -m pip install -r requirements.txt")
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
