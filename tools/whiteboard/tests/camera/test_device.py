"""Backend choice outside Windows: only V4L2, whatever the config says (fake VideoCapture)."""

import numpy as np
import pytest

from whiteboard.camera import device


def test_linux_opens_and_probes_only_v4l2(monkeypatch: pytest.MonkeyPatch) -> None:
    opened: list[tuple[int, int]] = []

    class FakeCapture:
        def __init__(self, index: int, api: int) -> None:
            opened.append((index, api))

        def isOpened(self) -> bool:
            return True

        def set(self, *_: object) -> None:
            pass

        def get(self, _: int) -> float:
            return 30.0

        def read(self):
            return True, np.zeros((1080, 1920, 3), np.uint8)

        def release(self) -> None:
            pass

    monkeypatch.setattr(device.cv2, "VideoCapture", FakeCapture)
    monkeypatch.setattr(device, "IS_WINDOWS", False)
    assert device.open_capture(0, 1920, 1080, "msmf").backend == "v4l2"
    assert [info.index for info in device.list_cameras()] == list(range(10))
    assert {api for _, api in opened} == {device.cv2.CAP_V4L2}
