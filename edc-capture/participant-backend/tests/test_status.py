import pytest

from app import status


@pytest.mark.spec("FS-c4r8nk")
def test_status_is_ok():
    assert status() == "ok"
