"""Hysteresis frame-diff stability gate to prevent reading animated/falling boards."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import cv2
import numpy as np


@dataclass(frozen=True)
class StabilityStatus:
    is_stable: bool
    mean_diff: float
    stable_streak: int
    required_streak: int


class StabilityGate:
    """Requires N consecutive low-diff frames before declaring the board stable."""

    def __init__(
        self,
        diff_threshold: float = 3.5,
        required_stable_frames: int = 3,
        sample_size: tuple[int, int] = (120, 120),
    ) -> None:
        self.diff_threshold = float(diff_threshold)
        self.required_stable_frames = max(1, int(required_stable_frames))
        self.sample_size = sample_size
        self._prev_thumb: Optional[np.ndarray] = None
        self._stable_streak: int = 0

    def reset(self) -> None:
        self._prev_thumb = None
        self._stable_streak = 0

    def _to_thumbnail(self, bgr: np.ndarray) -> np.ndarray:
        small = cv2.resize(bgr, self.sample_size, interpolation=cv2.INTER_AREA)
        lab = cv2.cvtColor(small, cv2.COLOR_BGR2LAB)
        return lab.astype(np.float32)

    def update(self, bgr: np.ndarray) -> StabilityStatus:
        thumb = self._to_thumbnail(bgr)
        if self._prev_thumb is None:
            self._prev_thumb = thumb
            self._stable_streak = 0
            return StabilityStatus(
                is_stable=False,
                mean_diff=999.0,
                stable_streak=0,
                required_streak=self.required_stable_frames,
            )

        diff = float(np.mean(np.abs(thumb - self._prev_thumb)))
        self._prev_thumb = thumb

        if diff < self.diff_threshold:
            self._stable_streak += 1
        else:
            self._stable_streak = 0

        return StabilityStatus(
            is_stable=self._stable_streak >= self.required_stable_frames,
            mean_diff=round(diff, 3),
            stable_streak=self._stable_streak,
            required_streak=self.required_stable_frames,
        )
