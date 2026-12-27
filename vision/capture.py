"""Fast low-CPU screen/ROI capture using mss (with safe offline image loading)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import cv2
import numpy as np


@dataclass(frozen=True)
class ROI:
    left: int
    top: int
    width: int
    height: int

    def as_mss_monitor(self) -> dict[str, int]:
        return {
            "left": int(self.left),
            "top": int(self.top),
            "width": int(self.width),
            "height": int(self.height),
        }

    def is_valid(self) -> bool:
        return self.width >= 32 and self.height >= 32


class ScreenCapturer:
    """Captures a user-selected screen ROI via mss without interacting with game memory."""

    def __init__(self, roi: Optional[ROI] = None) -> None:
        self.roi = roi
        self._sct = None

    def set_roi(self, roi: ROI) -> None:
        self.roi = roi

    def _ensure_mss(self):
        if self._sct is None:
            import mss

            self._sct = mss.mss()
        return self._sct

    def grab_bgr(self, roi: Optional[ROI] = None) -> Optional[np.ndarray]:
        target = roi or self.roi
        if target is None or not target.is_valid():
            return None
        sct = self._ensure_mss()
        shot = sct.grab(target.as_mss_monitor())
        frame = np.asarray(shot, dtype=np.uint8)
        # mss returns BGRA on desktop platforms
        return cv2.cvtColor(frame, cv2.COLOR_BGRA2BGR)

    def grab_full_screen_bgr(self, monitor_index: int = 1) -> np.ndarray:
        sct = self._ensure_mss()
        idx = min(monitor_index, len(sct.monitors) - 1)
        shot = sct.grab(sct.monitors[idx])
        frame = np.asarray(shot, dtype=np.uint8)
        return cv2.cvtColor(frame, cv2.COLOR_BGRA2BGR)

    def close(self) -> None:
        if self._sct is not None:
            try:
                self._sct.close()
            except Exception:
                pass
            self._sct = None


def load_image_bgr(path: str | Path) -> np.ndarray:
    """Load an image from disk safely (supports Unicode/Turkish paths on Windows)."""
    raw = np.fromfile(str(path), dtype=np.uint8)
    img = cv2.imdecode(raw, cv2.IMREAD_COLOR)
    if img is None:
        raise FileNotFoundError(f"Could not decode image: {path}")
    return img
