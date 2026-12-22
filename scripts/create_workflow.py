"""Interactive command-line creator for a valid StepFlow JSON workflow.

Usage:
    python scripts/create_workflow.py
    python scripts/create_workflow.py --output resources/workflows/my_flow.json
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from models.workflow import StepType  # noqa: E402
from workflow.workflow_builder import (  # noqa: E402
    build_step,
    build_workflow_document,
    save_workflow_document,
)


STEP_TYPE_CHOICES = {
    "1": (StepType.INSTRUCTION, "普通说明"),
    "2": (StepType.TIMED, "计时步骤"),
    "3": (StepType.CHECKLIST, "清单确认"),
}


def ask(prompt: str, default: str = "") -> str:
    suffix = f"（默认：{default}）" if default else ""
    value = input(f"{prompt}{suffix}: ").strip()
    return value or default


def ask_int(prompt: str, default: int) -> int:
    while True:
        raw = ask(prompt, str(default))
        try:
            value = int(raw)
            if value > 0:
                return value
        except ValueError:
            pass
        print("请输入大于 0 的整数秒数。")


def ask_step(index: int) -> dict:
    print(f"\n--- 第 {index} 步 ---")
    print("1. 普通说明  2. 计时步骤  3. 清单确认")
    choice = ""
    while choice not in STEP_TYPE_CHOICES:
        choice = ask("选择步骤类型", "1")
    step_type, label = STEP_TYPE_CHOICES[choice]
    print(f"已选择：{label}")

    step_id = ask("步骤英文 id", f"step_{index}")
    title = ask("步骤标题", f"步骤 {index}")
    instruction = ask("操作说明", "请按照提示完成本步骤。")

    duration = None
    checklist = None
    if step_type is StepType.TIMED:
        duration = ask_int("计时秒数", 30)
    elif step_type is StepType.CHECKLIST:
        raw_items = ask("清单项，用逗号分隔", "准备材料, 检查工具")
        checklist = [item for item in raw_items.replace("，", ",").split(",") if item.strip()]

    image_path = ask("步骤图片相对路径（可留空）") or None
    return build_step(
        step_id=step_id,
        title=title,
        instruction=instruction,
        step_type=step_type,
        duration_seconds=duration,
        checklist_items=checklist,
        image_path=image_path,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="交互式创建 StepFlow 流程 JSON")
    parser.add_argument("--output", help="输出 JSON 路径")
    args = parser.parse_args()

    print("StepFlow 流程创建工具")
    workflow_id = ask("流程英文 id", "my_workflow")
    name = ask("流程名称", "我的操作流程")
    description = ask("流程简介", "")
    count = ask_int("步骤数量", 3)

    steps = [ask_step(index) for index in range(1, count + 1)]
    document = build_workflow_document(workflow_id, name, description, steps)

    default_output = PROJECT_ROOT / "resources" / "workflows" / f"{workflow_id}.json"
    output = Path(args.output) if args.output else Path(ask("保存路径", str(default_output)))
    if not output.is_absolute():
        output = PROJECT_ROOT / output

    saved = save_workflow_document(document, output)
    print(f"\n创建成功：{saved}")
    print("可使用以下命令运行：")
    print(f"python run_stepflow.py --workflow \"{saved.stem}\" --fresh")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
