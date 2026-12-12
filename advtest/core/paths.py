"""Repository-local paths for persistent data and temporary build artifacts."""

from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def data_dir() -> Path:
    path = ROOT / "advtest" / "data"
    path.mkdir(parents=True, exist_ok=True)
    return path


def build_dir() -> Path:
    path = ROOT / ".advtest-build"
    path.mkdir(parents=True, exist_ok=True)
    return path


def examples_dir() -> Path:
    return ROOT / "advtest" / "examples"
