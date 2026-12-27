"""Candy Crush Saga Real-Time Move Advisor (Advisory-Only / Zero Automation).

Usage:
    Desktop GUI:
        python app.py
    Offline image debug analysis:
        python app.py --image path/to/screenshot.png --goal jelly --out /tmp/debug.png
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import Optional

import cv2
import numpy as np

from engine.models import BoardState, CandyColor, LevelGoal, ObjectiveMode
from solver.search import BeamSearchSolver, MoveRecommendation
from vision.calibration import CalibrationConfig, CalibrationManager
from vision.capture import ROI, ScreenCapturer, load_image_bgr
from vision.classifier import CellClassifier, TemplateBank, VisionPipeline
from vision.grid import GridDetector, GridGeometry
from vision.stability import StabilityGate


class AdvisorController:
    """Coordinates stability gating, vision reading, board-hash idle lock, and beam search."""

    def __init__(
        self,
        pipeline: Optional[VisionPipeline] = None,
        solver: Optional[BeamSearchSolver] = None,
        stability: Optional[StabilityGate] = None,
        calibration: Optional[CalibrationManager] = None,
    ) -> None:
        self.template_bank = TemplateBank()
        self.pipeline = pipeline or VisionPipeline(GridDetector(), CellClassifier(self.template_bank))
        self.solver = solver or BeamSearchSolver(beam_width=14, max_depth=3, time_budget_ms=140.0)
        self.stability = stability or StabilityGate(diff_threshold=3.5, required_stable_frames=3)
        self.calibration = calibration or CalibrationManager(template_bank=self.template_bank)

        self.last_board_hash: Optional[str] = None
        self.last_goal: Optional[LevelGoal] = None
        self.last_board: Optional[BoardState] = None
        self.last_geometry: Optional[GridGeometry] = None
        self.last_frame_bgr: Optional[np.ndarray] = None
        self.last_recommendations: list[MoveRecommendation] = []
        self.solve_call_count: int = 0

    def reset_cache(self) -> None:
        self.last_board_hash = None
        self.last_goal = None
        self.stability.reset()

    def process_frame(
        self,
        frame_bgr: np.ndarray,
        goal: LevelGoal,
        roi_offset: tuple[int, int] = (0, 0),
        forced_dims: Optional[tuple[int, int]] = None,
        force: bool = False,
    ) -> tuple[bool, list[MoveRecommendation], str]:
        """Process one captured BGR frame.

        Returns (updated, recommendations, status_text).
        Skips solving when the board hash and objective mode are unchanged (idle ~0% CPU).
        """
        if not force:
            status = self.stability.update(frame_bgr)
            if not status.is_stable:
                return (
                    False,
                    self.last_recommendations,
                    f"Animasyon bekleniyor (fark={status.mean_diff:.1f}, sabit={status.stable_streak}/{status.required_streak})",
                )

        board, geom = self.pipeline.analyze_frame(frame_bgr, roi_offset=roi_offset, forced_dims=forced_dims)
        b_hash = board.board_hash()

        if not force and b_hash == self.last_board_hash and goal == self.last_goal:
            return (False, self.last_recommendations, "Tahta değişmedi (boşta — CPU koruma kilidi aktif)")

        centers = geom.cell_centers_screen()
        recs = self.solver.recommend(board, goal=goal, top_k=3, pixel_centers=centers)
        self.solve_call_count += 1

        self.last_board_hash = b_hash
        self.last_goal = goal
        self.last_board = board
        self.last_geometry = geom
        self.last_frame_bgr = frame_bgr
        self.last_recommendations = recs

        if not recs:
            return (True, [], f"Geçerli hamle bulunamadı ({board.rows}×{board.cols})")
        return (True, recs, f"Hazır ({board.rows}×{board.cols}) — {len(recs)} öneri")

    def calibrate_cell(self, row: int, col: int, class_key: str) -> Optional[Path]:
        if self.last_frame_bgr is None or self.last_geometry is None:
            return None
        if not (0 <= row < self.last_geometry.rows and 0 <= col < self.last_geometry.cols):
            return None
        x1, y1, x2, y2 = self.last_geometry.cell_boxes[row][col]
        crop = self.last_frame_bgr[y1:y2, x1:x2]
        out = self.calibration.save_cell_template(class_key, crop)
        self.reset_cache()
        return out


def _draw_debug_image(
    bgr: np.ndarray,
    geom: GridGeometry,
    recs: list[MoveRecommendation],
    out_path: str | Path,
) -> None:
    canvas = bgr.copy()
    for r in range(geom.rows):
        for c in range(geom.cols):
            x1, y1, x2, y2 = geom.cell_boxes[r][c]
            cv2.rectangle(canvas, (x1, y1), (x2, y2), (90, 120, 140), 1)

    if recs:
        colors = [(153, 211, 34), (248, 189, 56), (250, 139, 167)]
        for idx, rec in enumerate(reversed(recs[:3])):
            rank_i = len(recs[:3]) - 1 - idx
            p1 = geom.cell_center_roi(rec.move.r1, rec.move.c1)
            p2 = geom.cell_center_roi(rec.move.r2, rec.move.c2)
            thick = 5 if rank_i == 0 else 2
            cv2.arrowedLine(canvas, p1, p2, colors[rank_i], thick, tipLength=0.32)

    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    ok, buf = cv2.imencode(".png", canvas)
    if ok:
        out.write_bytes(buf.tobytes())


def run_cli_image(args: argparse.Namespace) -> int:
    goal_mode = ObjectiveMode(args.goal)
    order_colors = (CandyColor[args.order_color.upper()],) if args.order_color else ()
    goal = LevelGoal(mode=goal_mode, order_colors=order_colors)
    forced_dims = (args.rows, args.cols) if (args.rows and args.cols) else None

    img = load_image_bgr(args.image)
    controller = AdvisorController()
    _updated, recs, status = controller.process_frame(
        img,
        goal=goal,
        roi_offset=(0, 0),
        forced_dims=forced_dims,
        force=True,
    )
    print(f"Durum: {status}")
    if controller.last_board is not None:
        print(f"Algılanan Tahta ({controller.last_board.rows}x{controller.last_board.cols}):")
        print(controller.last_board.to_ascii())
    for rec in recs:
        print(f"#{rec.rank} [{rec.total_score:.1f}/100] {rec.explanation_tr}")

    if args.out and controller.last_geometry is not None:
        _draw_debug_image(img, controller.last_geometry, recs, args.out)
        print(f"Debug görseli kaydedildi: {args.out}")
    return 0


def run_gui() -> int:
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication

    from ui import ControlPanelWindow, GlobalHotkeyManager, OverlayWindow, ROISelectorDialog

    qt_app = QApplication(sys.argv)
    controller = AdvisorController()
    capturer = ScreenCapturer()
    cfg = controller.calibration.load_config()
    current_roi: Optional[ROI] = cfg.to_roi()
    forced_dims: Optional[tuple[int, int]] = cfg.forced_dims()
    paused = False
    overlay_visible = True

    overlay = OverlayWindow()
    panel = ControlPanelWindow()
    if forced_dims is not None:
        panel.spin_rows.setValue(forced_dims[0])
        panel.spin_cols.setValue(forced_dims[1])
    if current_roi is not None:
        capturer.set_roi(current_roi)
        overlay.set_roi_geometry(current_roi.left, current_roi.top, current_roi.width, current_roi.height)
        overlay.show()

    def run_single_tick(force: bool = False) -> None:
        if current_roi is None:
            panel.set_status("Önce 'Alan Seç (ROI)' ile oyun tahtasını işaretleyin.")
            return
        frame = capturer.grab_bgr(current_roi)
        if frame is None:
            panel.set_status("Ekran yakalanamadı.")
            return
        updated, recs, status = controller.process_frame(
            frame,
            goal=panel.current_goal(),
            roi_offset=(current_roi.left, current_roi.top),
            forced_dims=forced_dims,
            force=force,
        )
        panel.set_status(status)
        if updated and controller.last_geometry is not None:
            geom = controller.last_geometry
            overlay.set_roi_geometry(
                current_roi.left,
                current_roi.top,
                current_roi.width,
                current_roi.height,
                cell_w=geom.cell_w,
                cell_h=geom.cell_h,
            )
            overlay.update_recommendations(recs)
            panel.update_result(controller.last_board, recs)

    def on_select_roi() -> None:
        nonlocal current_roi
        dlg = ROISelectorDialog()
        if dlg.exec() == dlg.DialogCode.Accepted and dlg.selected_roi is not None:
            current_roi = dlg.selected_roi
            capturer.set_roi(current_roi)
            cfg.roi_left = current_roi.left
            cfg.roi_top = current_roi.top
            cfg.roi_width = current_roi.width
            cfg.roi_height = current_roi.height
            controller.calibration.save_config(cfg)
            controller.reset_cache()
            overlay.set_roi_geometry(current_roi.left, current_roi.top, current_roi.width, current_roi.height)
            if overlay_visible:
                overlay.show()
            run_single_tick(force=True)

    def on_apply_grid(rows: int, cols: int) -> None:
        nonlocal forced_dims
        forced_dims = (rows, cols) if (rows > 0 and cols > 0) else None
        cfg.forced_rows = forced_dims[0] if forced_dims else None
        cfg.forced_cols = forced_dims[1] if forced_dims else None
        controller.calibration.save_config(cfg)
        controller.reset_cache()
        run_single_tick(force=True)

    def on_toggle_pause() -> None:
        nonlocal paused
        paused = not paused
        panel.set_paused_state(paused)
        panel.set_status("Duraklatıldı (F8)" if paused else "Devam ediliyor...")

    def on_toggle_overlay() -> None:
        nonlocal overlay_visible
        overlay_visible = not overlay_visible
        overlay.setVisible(overlay_visible)
        panel.set_overlay_visible_state(overlay_visible)

    def on_cell_calibrated(row: int, col: int, class_key: str) -> None:
        path = controller.calibrate_cell(row, col, class_key)
        if path is not None:
            panel.set_status(f"Şablon kaydedildi: {class_key} -> yeniden analiz")
            run_single_tick(force=True)

    panel.select_roi_clicked.connect(on_select_roi)
    panel.apply_grid_dims.connect(on_apply_grid)
    panel.goal_changed.connect(lambda _g: run_single_tick(force=True))
    panel.toggle_pause_clicked.connect(on_toggle_pause)
    panel.analyze_once_clicked.connect(lambda: run_single_tick(force=True))
    panel.toggle_overlay_clicked.connect(on_toggle_overlay)
    panel.alternatives_toggled.connect(overlay.set_show_alternatives)
    panel.cell_calibrated.connect(on_cell_calibrated)

    timer = QTimer()
    timer.setInterval(180)
    timer.timeout.connect(lambda: None if paused else run_single_tick(force=False))
    timer.start()

    hotkeys = GlobalHotkeyManager(
        on_toggle_pause=lambda: QTimer.singleShot(0, on_toggle_pause),
        on_analyze_once=lambda: QTimer.singleShot(0, lambda: run_single_tick(force=True)),
        on_toggle_overlay=lambda: QTimer.singleShot(0, on_toggle_overlay),
    )
    hotkeys.start()

    panel.show()
    exit_code = qt_app.exec()
    hotkeys.stop()
    capturer.close()
    overlay.close()
    return exit_code


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Candy Crush Saga Karar Destek Uygulaması")
    parser.add_argument("--image", help="Tek bir ekran görüntüsünü çevrimdışı analiz et")
    parser.add_argument(
        "--goal",
        default="general",
        choices=[m.value for m in ObjectiveMode],
        help="Bölüm hedefi (varsayılan: general)",
    )
    parser.add_argument("--order-color", help="Sipariş hedef rengi (red, blue, green, yellow, orange, purple)")
    parser.add_argument("--rows", type=int, help="İsteğe bağlı sabit satır sayısı")
    parser.add_argument("--cols", type=int, help="İsteğe bağlı sabit sütun sayısı")
    parser.add_argument("--out", help="Öneri oklarının çizildiği debug PNG çıktı yolu")
    args = parser.parse_args(argv)

    if args.image:
        return run_cli_image(args)
    return run_gui()


if __name__ == "__main__":
    raise SystemExit(main())
