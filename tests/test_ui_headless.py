"""Headless Qt UI and end-to-end controller tests (QT_QPA_PLATFORM=offscreen)."""

from pathlib import Path
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

import app as candy_app
from engine.models import LevelGoal, ObjectiveMode
from tests.test_vision_pipeline import _draw_synthetic_board
from engine.models import BlockerType, CandyColor, SpecialType
from ui import BoardPreviewWidget, ControlPanelWindow, OverlayWindow
from vision import CellClassifier, GridDetector, TemplateBank, VisionPipeline


def _qt_app() -> QApplication:
    existing = QApplication.instance()
    return existing if existing is not None else QApplication([])


def test_advisor_controller_hash_lock_skips_redundant_solves(tmp_path: Path) -> None:
    R, O, Y, G, B = (
        CandyColor.RED,
        CandyColor.ORANGE,
        CandyColor.YELLOW,
        CandyColor.GREEN,
        CandyColor.BLUE,
    )
    SN = SpecialType.NONE
    BN = BlockerType.NONE
    layout = [
        [(B, SN, BN, 0), (G, SN, BN, 0), (R, SN, BN, 0), (O, SN, BN, 0)],
        [(R, SN, BN, 0), (R, SN, BN, 0), (G, SN, BN, 0), (Y, SN, BN, 0)],
        [(O, SN, BN, 0), (Y, SN, BN, 0), (B, SN, BN, 0), (G, SN, BN, 0)],
        [(Y, SN, BN, 0), (O, SN, BN, 0), (G, SN, BN, 0), (B, SN, BN, 0)],
    ]
    frame = _draw_synthetic_board(layout)
    bank = TemplateBank(user_dir=tmp_path / "u", base_dir=tmp_path / "b", wiki_dir=tmp_path / "w")
    pipe = VisionPipeline(GridDetector(), CellClassifier(bank))
    ctrl = candy_app.AdvisorController(pipeline=pipe)
    goal = LevelGoal(mode=ObjectiveMode.GENERAL)

    # First 3 identical frames build stability streak; 4th triggers solve #1
    for _ in range(3):
        updated, _recs, _status = ctrl.process_frame(frame, goal=goal, force=False)
        assert updated is False
        assert ctrl.solve_call_count == 0

    updated, recs, _status = ctrl.process_frame(frame, goal=goal, force=False)
    assert updated is True
    assert ctrl.solve_call_count == 1
    assert len(recs) >= 1

    # Sending identical frame again with same goal MUST hit board-hash lock (0 new solves!)
    updated_again, recs_again, status_again = ctrl.process_frame(frame, goal=goal, force=False)
    assert updated_again is False
    assert ctrl.solve_call_count == 1
    assert "CPU koruma" in status_again
    assert len(recs_again) == len(recs)

    # Changing objective mode invalidates cache and triggers solve #2
    updated_goal, _recs_goal, _status_goal = ctrl.process_frame(
        frame, goal=LevelGoal(mode=ObjectiveMode.JELLY), force=False
    )
    assert updated_goal is True
    assert ctrl.solve_call_count == 2


def test_ui_widgets_instantiate_and_render_offscreen(tmp_path: Path) -> None:
    _qt_app()
    overlay = OverlayWindow()
    panel = ControlPanelWindow()
    preview = BoardPreviewWidget()

    R, G, B, O = CandyColor.RED, CandyColor.GREEN, CandyColor.BLUE, CandyColor.ORANGE
    layout = [
        [(B, SpecialType.NONE, BlockerType.NONE, 0), (G, SpecialType.NONE, BlockerType.NONE, 0), (R, SpecialType.NONE, BlockerType.NONE, 0)],
        [(R, SpecialType.NONE, BlockerType.NONE, 0), (R, SpecialType.NONE, BlockerType.NONE, 0), (G, SpecialType.NONE, BlockerType.NONE, 0)],
        [(O, SpecialType.NONE, BlockerType.NONE, 0), (B, SpecialType.NONE, BlockerType.NONE, 0), (O, SpecialType.NONE, BlockerType.NONE, 0)],
    ]
    frame = _draw_synthetic_board(layout)
    bank = TemplateBank(user_dir=tmp_path / "u", base_dir=tmp_path / "b", wiki_dir=tmp_path / "w")
    ctrl = candy_app.AdvisorController(pipeline=VisionPipeline(GridDetector(), CellClassifier(bank)))
    updated, recs, _ = ctrl.process_frame(frame, goal=panel.current_goal(), force=True)
    assert updated is True

    overlay.set_roi_geometry(0, 0, frame.shape[1], frame.shape[0], 64.0, 64.0)
    overlay.update_recommendations(recs)
    panel.update_result(ctrl.last_board, recs)
    preview.set_state(ctrl.last_board, recs[0] if recs else None)
    assert overlay.grab().width() > 0
    assert panel.grab().width() > 0
    assert preview.grab().width() > 0

    overlay.close()
    panel.close()
    preview.close()


def test_cli_image_mode_writes_debug_output(tmp_path: Path, capsys) -> None:
    R, G, B, Y = CandyColor.RED, CandyColor.GREEN, CandyColor.BLUE, CandyColor.YELLOW
    layout = [
        [(B, SpecialType.NONE, BlockerType.NONE, 0), (G, SpecialType.NONE, BlockerType.NONE, 0), (R, SpecialType.NONE, BlockerType.NONE, 0), (Y, SpecialType.NONE, BlockerType.NONE, 0)],
        [(R, SpecialType.NONE, BlockerType.NONE, 0), (R, SpecialType.NONE, BlockerType.NONE, 0), (G, SpecialType.NONE, BlockerType.NONE, 0), (B, SpecialType.NONE, BlockerType.NONE, 0)],
        [(Y, SpecialType.NONE, BlockerType.NONE, 0), (B, SpecialType.NONE, BlockerType.NONE, 0), (Y, SpecialType.NONE, BlockerType.NONE, 0), (G, SpecialType.NONE, BlockerType.NONE, 0)],
        [(G, SpecialType.NONE, BlockerType.NONE, 0), (Y, SpecialType.NONE, BlockerType.NONE, 0), (B, SpecialType.NONE, BlockerType.NONE, 0), (R, SpecialType.NONE, BlockerType.NONE, 0)],
    ]
    import cv2

    img_path = tmp_path / "board.png"
    out_path = tmp_path / "debug.png"
    cv2.imwrite(str(img_path), _draw_synthetic_board(layout))

    rc = candy_app.main(["--image", str(img_path), "--goal", "jelly", "--out", str(out_path)])
    assert rc == 0
    assert out_path.exists()
    out = capsys.readouterr().out
    assert "Öneri: (" in out
