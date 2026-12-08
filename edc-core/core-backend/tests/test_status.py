from pathlib import Path

import pytest

from app import status, version

ROOT = Path(__file__).resolve().parents[3]


@pytest.mark.spec("FS-c4r8nk")
def test_status_is_ok():
    assert status() == "ok"


@pytest.mark.spec("FS-4ua5lk")
def test_version_is_the_version_file():
    assert version() == (ROOT / "VERSION").read_text(encoding="utf-8").strip()
