"""Live ROI/grid persistence and one-click user template calibration."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import json
from pathlib import Path
import time
from typing import Optional

import cv2
import numpy as np

from .capture import ROI
from .classifier import CLASS_KEY_TO_STATE, TemplateBank


@dataclass
class CalibrationConfig:
    roi_left: int = 0
    roi_top: int = 0
    roi_width: int = 0
    roi_height: int = 0
    forced_rows: Optional[int] = None
    forced_cols: Optional[int] = None

    def to_roi(self) -> Optional[ROI]:
        roi = ROI(self.roi_left, self.roi_top, self.roi_width, self.roi_height)
        return roi if roi.is_valid() else None

    def forced_dims(self) -> Optional[tuple[int, int]]:
        if self.forced_rows and self.forced_cols:
            return (int(self.forced_rows), int(self.forced_cols))
        return None


class CalibrationManager:
    """Stores calibration JSON and saves user-labeled cell crops as live templates."""

    def __init__(
        self,
        config_path: str | Path = "assets/calibration_config.json",
        user_templates_dir: str | Path = "assets/user_templates",
        template_bank: Optional[TemplateBank] = None,
    ) -> None:
        self.config_path = Path(config_path)
        self.user_templates_dir = Path(user_templates_dir)
        self.template_bank = template_bank

    def load_config(self) -> CalibrationConfig:
        if not self.config_path.exists():
            return CalibrationConfig()
        try:
            data = json.loads(self.config_path.read_text(encoding="utf-8"))
            return CalibrationConfig(**{k: data[k] for k in CalibrationConfig.__dataclass_fields__ if k in data})
        except Exception:
            return CalibrationConfig()

    def save_config(self, cfg: CalibrationConfig) -> None:
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        self.config_path.write_text(json.dumps(asdict(cfg), indent=2), encoding="utf-8")

    def save_cell_template(self, class_key: str, cell_bgr: np.ndarray) -> Path:
        if class_key not in CLASS_KEY_TO_STATE:
            raise ValueError(f"Unknown template class key: {class_key}")
        target_dir = self.user_templates_dir / class_key
        target_dir.mkdir(parents=True, exist_ok=True)
        filename = f"calib_{int(time.time() * 1000)}.png"
        out_path = target_dir / filename
        resized = cv2.resize(cell_bgr, (48, 48), interpolation=cv2.INTER_AREA)
        ok, buf = cv2.imencode(".png", resized)
        if not ok:
            raise RuntimeError("Failed to encode calibration PNG")
        out_path.write_bytes(buf.tobytes())
        if self.template_bank is not None:
            self.template_bank.reload()
        return out_path
