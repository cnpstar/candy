"""Tests for StabilityGate, GridDetector, CellClassifier, CalibrationManager, and VisionPipeline."""

from pathlib import Path

import cv2
import numpy as np

from engine.models import BlockerType, CandyColor, SpecialType
from vision import (
    CalibrationConfig,
    CalibrationManager,
    CellClassifier,
    GridDetector,
    StabilityGate,
    TemplateBank,
    VisionPipeline,
)

# BGR canonical colors matching Candy Crush palette
BGR_COLORS = {
    CandyColor.RED: (18, 22, 232),
    CandyColor.ORANGE: (10, 130, 248),
    CandyColor.YELLOW: (12, 220, 245),
    CandyColor.GREEN: (20, 185, 35),
    CandyColor.BLUE: (238, 128, 20),
    CandyColor.PURPLE: (225, 45, 195),
}


def _draw_synthetic_board(
    layout: list[list[tuple[CandyColor, SpecialType, BlockerType, int]]],
    cell_size: int = 64,
    pad: int = 24,
) -> np.ndarray:
    rows = len(layout)
    cols = len(layout[0])
    img = np.full((rows * cell_size + 2 * pad, cols * cell_size + 2 * pad, 3), (75, 55, 40), dtype=np.uint8)

    for r in range(rows):
        for c in range(cols):
            color, special, blocker, jelly = layout[r][c]
            x1 = pad + c * cell_size
            y1 = pad + r * cell_size
            x2 = x1 + cell_size
            y2 = y1 + cell_size
            cx = (x1 + x2) // 2
            cy = (y1 + y2) // 2

            if blocker == BlockerType.NONE and color == CandyColor.NONE and special == SpecialType.NONE:
                # Cutout hole (background wall)
                continue

            # Dark tray background
            cv2.rectangle(img, (x1 + 1, y1 + 1), (x2 - 1, y2 - 1), (125, 92, 68), -1)

            if jelly >= 1:
                col_j = (232, 236, 238) if jelly == 1 else (250, 250, 252)
                cv2.rectangle(img, (x1 + 2, y1 + 2), (x2 - 2, y2 - 2), col_j, -1)

            if blocker == BlockerType.FROSTING:
                cv2.rectangle(img, (x1 + 6, y1 + 6), (x2 - 6, y2 - 6), (235, 240, 245), -1)
                continue
            if blocker == BlockerType.CHOCOLATE:
                cv2.rectangle(img, (x1 + 6, y1 + 6), (x2 - 6, y2 - 6), (38, 66, 108), -1)
                continue
            if blocker == BlockerType.LICORICE_SWIRL:
                cv2.circle(img, (cx, cy), cell_size // 3, (35, 35, 35), -1)
                continue

            if special == SpecialType.COLOR_BOMB:
                cv2.circle(img, (cx, cy), cell_size // 3, (32, 42, 62), -1)
                dots = [
                    (-8, -8, (15, 20, 240)),
                    (8, -6, (240, 140, 20)),
                    (-6, 8, (20, 210, 40)),
                    (8, 8, (20, 230, 245)),
                ]
                for dx, dy, dc in dots:
                    cv2.circle(img, (cx + dx, cy + dy), 4, dc, -1)
                continue

            bgr = BGR_COLORS[color]
            radius = int(cell_size * 0.36)
            cv2.circle(img, (cx, cy), radius, bgr, -1)

            if special == SpecialType.STRIPED_H:
                for off in (-10, 0, 10):
                    cv2.line(img, (cx - radius + 3, cy + off), (cx + radius - 3, cy + off), (252, 252, 252), 4)
            elif special == SpecialType.STRIPED_V:
                for off in (-10, 0, 10):
                    cv2.line(img, (cx + off, cy - radius + 3), (cx + off, cy + radius - 3), (252, 252, 252), 4)
            elif special == SpecialType.WRAPPED:
                cv2.rectangle(img, (x1 + 6, y1 + 6), (x2 - 6, y2 - 6), (242, 242, 242), 5)

    return img


def test_stability_gate_hysteresis() -> None:
    gate = StabilityGate(diff_threshold=3.5, required_stable_frames=3)
    frame_a = np.full((120, 120, 3), 100, dtype=np.uint8)
    frame_b = np.full((120, 120, 3), 150, dtype=np.uint8)

    assert gate.update(frame_a).is_stable is False
    assert gate.update(frame_a).is_stable is False
    assert gate.update(frame_a).is_stable is False
    # 3 consecutive low-diff transitions after initial reference frame
    s4 = gate.update(frame_a)
    assert s4.is_stable is True
    assert s4.stable_streak == 3

    # A single animation frame resets stability immediately
    sb = gate.update(frame_b)
    assert sb.is_stable is False
    assert sb.stable_streak == 0


def test_synthetic_board_detects_colors_specials_blockers_jelly_and_holes(tmp_path: Path) -> None:
    R, O, Y, G, B, P, N = (
        CandyColor.RED,
        CandyColor.ORANGE,
        CandyColor.YELLOW,
        CandyColor.GREEN,
        CandyColor.BLUE,
        CandyColor.PURPLE,
        CandyColor.NONE,
    )
    SN, SH, SV, SW, CB = (
        SpecialType.NONE,
        SpecialType.STRIPED_H,
        SpecialType.STRIPED_V,
        SpecialType.WRAPPED,
        SpecialType.COLOR_BOMB,
    )
    BN, FR, CH, LS = (
        BlockerType.NONE,
        BlockerType.FROSTING,
        BlockerType.CHOCOLATE,
        BlockerType.LICORICE_SWIRL,
    )
    layout = [
        [(N, SN, BN, 0), (R, SN, BN, 0), (O, SN, BN, 0), (Y, SN, BN, 1), (N, SN, BN, 0)],
        [(G, SN, BN, 0), (B, SN, BN, 0), (P, SN, BN, 0), (R, SH, BN, 0), (B, SV, BN, 0)],
        [(Y, SW, BN, 0), (N, CB, BN, 0), (N, SN, FR, 0), (N, SN, CH, 0), (N, SN, LS, 0)],
        [(B, SN, BN, 0), (G, SN, BN, 2), (O, SN, BN, 0), (P, SN, BN, 0), (R, SN, BN, 0)],
        [(N, SN, BN, 0), (Y, SN, BN, 0), (G, SN, BN, 0), (B, SN, BN, 0), (N, SN, BN, 0)],
    ]
    img = _draw_synthetic_board(layout)
    bank = TemplateBank(user_dir=tmp_path / "u", base_dir=tmp_path / "b", wiki_dir=tmp_path / "w")
    pipeline = VisionPipeline(GridDetector(), CellClassifier(bank))
    board, geom = pipeline.analyze_frame(img)

    assert (board.rows, board.cols) == (5, 5)
    assert board.cell(0, 0).is_hole is True
    assert board.cell(0, 1).candy_color == R
    assert board.cell(0, 2).candy_color == O
    assert board.cell(0, 3).candy_color == Y and board.cell(0, 3).jelly_layers >= 1
    assert board.cell(1, 0).candy_color == G
    assert board.cell(1, 1).candy_color == B
    assert board.cell(1, 2).candy_color == P
    assert board.cell(1, 3).candy_color == R and board.cell(1, 3).special == SH
    assert board.cell(1, 4).candy_color == B and board.cell(1, 4).special == SV
    assert board.cell(2, 0).candy_color == Y and board.cell(2, 0).special == SW
    assert board.cell(2, 1).special == CB
    assert board.cell(2, 2).blocker == FR
    assert board.cell(2, 3).blocker == CH
    assert board.cell(2, 4).blocker == LS
    assert board.cell(3, 1).candy_color == G and board.cell(3, 1).jelly_layers >= 1
    assert geom.cell_w > 40 and geom.cell_h > 40


def test_calibration_manager_round_trip_and_user_template_override(tmp_path: Path) -> None:
    user_dir = tmp_path / "user_templates"
    cfg_path = tmp_path / "calib.json"
    bank = TemplateBank(user_dir=user_dir, base_dir=tmp_path / "base", wiki_dir=tmp_path / "wiki")
    mgr = CalibrationManager(config_path=cfg_path, user_templates_dir=user_dir, template_bank=bank)

    cfg = CalibrationConfig(roi_left=100, roi_top=200, roi_width=640, roi_height=640, forced_rows=9, forced_cols=9)
    mgr.save_config(cfg)
    loaded = mgr.load_config()
    assert loaded == cfg
    assert loaded.forced_dims() == (9, 9)

    # Save a custom crop as "purple_wrapped" and confirm instant reload overrides color-only heuristic
    crop = np.full((64, 64, 3), (128, 128, 128), dtype=np.uint8)
    cv2.rectangle(crop, (10, 10), (54, 54), (210, 40, 190), -1)
    cv2.line(crop, (12, 12), (52, 52), (255, 255, 255), 3)
    out = mgr.save_cell_template("purple_wrapped", crop)
    assert out.exists()

    clf = CellClassifier(bank)
    detected = clf.classify_cell(crop)
    assert detected.candy_color == CandyColor.PURPLE
    assert detected.special == SpecialType.WRAPPED
    assert detected.confidence >= 0.84
