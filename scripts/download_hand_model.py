"""Download the MediaPipe Hand Landmarker model used by local camera tests."""

from pathlib import Path
import sys
from urllib.request import urlopen


PROJECT_ROOT = Path(__file__).resolve().parents[1]
MODEL_PATH = PROJECT_ROOT / "resources" / "models" / "hand_landmarker.task"
MODEL_URL = (
    "https://huggingface.co/litert-community/MediaPipe-HandLandmarker-Full/"
    "resolve/main/hand_landmarker.task"
)


def main() -> None:
    if MODEL_PATH.exists() and MODEL_PATH.stat().st_size > 1_000_000:
        print(f"Model already exists: {MODEL_PATH}")
        return

    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = MODEL_PATH.with_suffix(".task.part")
    print("Downloading the official MediaPipe Hand Landmarker model...")
    try:
        with urlopen(MODEL_URL, timeout=60) as response, temporary_path.open("wb") as file:
            while chunk := response.read(1024 * 1024):
                file.write(chunk)
        if temporary_path.stat().st_size <= 1_000_000:
            raise RuntimeError("downloaded model is unexpectedly small")
        temporary_path.replace(MODEL_PATH)
    except Exception:
        temporary_path.unlink(missing_ok=True)
        raise
    print(f"Saved model to: {MODEL_PATH}")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"Download failed: {error}", file=sys.stderr)
        raise SystemExit(1) from error
