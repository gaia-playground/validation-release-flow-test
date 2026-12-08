from pathlib import Path

VERSION_FILE = Path(__file__).resolve().parents[2] / "VERSION"


def status():
    return "ok"


def version():
    return VERSION_FILE.read_text(encoding="utf-8").strip()
