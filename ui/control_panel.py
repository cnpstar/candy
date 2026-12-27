"""Compact control panel for ROI selection, grid calibration, objective selection, and live status."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from engine.models import BoardState, CandyColor, LevelGoal, ObjectiveMode
from solver.search import MoveRecommendation
from .board_preview import BoardPreviewWidget

_OBJECTIVE_OPTIONS: list[tuple[str, ObjectiveMode]] = [
    ("Jöle Temizleme", ObjectiveMode.JELLY),
    ("Malzeme İndirme", ObjectiveMode.INGREDIENTS),
    ("Şeker Siparişi", ObjectiveMode.ORDER),
    ("Engel / Çikolata", ObjectiveMode.BLOCKERS),
    ("Skor / Genel Mod", ObjectiveMode.GENERAL),
]

_ORDER_COLOR_OPTIONS: list[tuple[str, Optional[CandyColor]]] = [
    ("Renk Yok (Tümü)", None),
    ("Kırmızı", CandyColor.RED),
    ("Mavi", CandyColor.BLUE),
    ("Yeşil", CandyColor.GREEN),
    ("Sarı", CandyColor.YELLOW),
    ("Turuncu", CandyColor.ORANGE),
    ("Mor", CandyColor.PURPLE),
]


class ControlPanelWindow(QWidget):
    """Compact always-accessible advisor control window."""

    select_roi_clicked = Signal()
    apply_grid_dims = Signal(int, int)  # (0, 0) means auto-detect
    goal_changed = Signal(object)  # LevelGoal
    toggle_pause_clicked = Signal()
    analyze_once_clicked = Signal()
    toggle_overlay_clicked = Signal()
    alternatives_toggled = Signal(bool)
    cell_calibrated = Signal(int, int, str)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Candy Crush Karar Destek")
        self.setMinimumWidth(330)
        self.setStyleSheet(
            """
            QWidget { background-color: #0f172a; color: #f8fafc; font-family: 'Segoe UI'; font-size: 12px; }
            QPushButton { background-color: #1e293b; border: 1px solid #334155; border-radius: 6px; padding: 6px 10px; }
            QPushButton:hover { background-color: #334155; }
            QComboBox, QSpinBox { background-color: #1e293b; border: 1px solid #334155; border-radius: 5px; padding: 4px; }
            """
        )

        root = QVBoxLayout(self)
        root.setSpacing(8)

        # Row 1: ROI & actions
        btn_row = QHBoxLayout()
        self.btn_roi = QPushButton("Alan Seç (ROI)")
        self.btn_roi.clicked.connect(self.select_roi_clicked.emit)
        self.btn_pause = QPushButton("Duraklat (F8)")
        self.btn_pause.clicked.connect(self.toggle_pause_clicked.emit)
        self.btn_once = QPushButton("Analiz (F9)")
        self.btn_once.clicked.connect(self.analyze_once_clicked.emit)
        btn_row.addWidget(self.btn_roi)
        btn_row.addWidget(self.btn_pause)
        btn_row.addWidget(self.btn_once)
        root.addLayout(btn_row)

        # Row 2: Grid calibration
        grid_row = QHBoxLayout()
        grid_row.addWidget(QLabel("Izgara:"))
        self.spin_rows = QSpinBox()
        self.spin_rows.setRange(0, 12)
        self.spin_rows.setSpecialValueText("Oto")
        self.spin_cols = QSpinBox()
        self.spin_cols.setRange(0, 12)
        self.spin_cols.setSpecialValueText("Oto")
        self.btn_grid = QPushButton("Kalibre Et")
        self.btn_grid.clicked.connect(
            lambda: self.apply_grid_dims.emit(self.spin_rows.value(), self.spin_cols.value())
        )
        grid_row.addWidget(self.spin_rows)
        grid_row.addWidget(QLabel("×"))
        grid_row.addWidget(self.spin_cols)
        grid_row.addWidget(self.btn_grid)
        root.addLayout(grid_row)

        # Row 3: Objective selector
        goal_row = QHBoxLayout()
        goal_row.addWidget(QLabel("Hedef:"))
        self.combo_goal = QComboBox()
        for label, mode in _OBJECTIVE_OPTIONS:
            self.combo_goal.addItem(label, mode)
        self.combo_goal.setCurrentIndex(4)  # GENERAL default
        self.combo_color = QComboBox()
        for label, col in _ORDER_COLOR_OPTIONS:
            self.combo_color.addItem(label, col)
        self.combo_goal.currentIndexChanged.connect(self._emit_goal)
        self.combo_color.currentIndexChanged.connect(self._emit_goal)
        goal_row.addWidget(self.combo_goal, 2)
        goal_row.addWidget(self.combo_color, 1)
        root.addLayout(goal_row)

        # Row 4: Overlay toggles
        opt_row = QHBoxLayout()
        self.chk_alts = QCheckBox("Alternatif oklar (#2, #3)")
        self.chk_alts.setChecked(True)
        self.chk_alts.toggled.connect(self.alternatives_toggled.emit)
        self.btn_overlay = QPushButton("Overlay Gizle (F10)")
        self.btn_overlay.clicked.connect(self.toggle_overlay_clicked.emit)
        opt_row.addWidget(self.chk_alts)
        opt_row.addWidget(self.btn_overlay)
        root.addLayout(opt_row)

        # Live mini board preview
        self.preview = BoardPreviewWidget()
        self.preview.cell_calibrated.connect(self.cell_calibrated.emit)
        root.addWidget(self.preview, 1)

        # Recommendation summary & score breakdown
        self.lbl_rec = QLabel("Öneri: Bekleniyor...")
        self.lbl_rec.setWordWrap(True)
        self.lbl_rec.setStyleSheet("color: #34d399; font-weight: 600;")
        root.addWidget(self.lbl_rec)

        self.lbl_breakdown = QLabel("Mod: advisory_only (otomatik tıklama kapalı)")
        self.lbl_breakdown.setWordWrap(True)
        self.lbl_breakdown.setStyleSheet("color: #94a3b8; font-size: 11px;")
        root.addWidget(self.lbl_breakdown)

        self.lbl_status = QLabel("Hazır — Tahta alanı seçin (F8/F9/F10)")
        self.lbl_status.setStyleSheet("color: #cbd5e1; border-top: 1px solid #334155; padding-top: 4px;")
        root.addWidget(self.lbl_status)

    def current_goal(self) -> LevelGoal:
        mode = self.combo_goal.currentData()
        order_col = self.combo_color.currentData()
        colors = (order_col,) if (mode == ObjectiveMode.ORDER and order_col is not None) else ()
        return LevelGoal(mode=mode, order_colors=colors)

    def _emit_goal(self) -> None:
        self.combo_color.setEnabled(self.combo_goal.currentData() == ObjectiveMode.ORDER)
        self.goal_changed.emit(self.current_goal())

    def set_paused_state(self, paused: bool) -> None:
        self.btn_pause.setText("Devam Et (F8)" if paused else "Duraklat (F8)")

    def set_overlay_visible_state(self, visible: bool) -> None:
        self.btn_overlay.setText("Overlay Gizle (F10)" if visible else "Overlay Göster (F10)")

    def set_status(self, message: str) -> None:
        self.lbl_status.setText(message)

    def update_result(
        self,
        board: Optional[BoardState],
        recommendations: list[MoveRecommendation],
    ) -> None:
        best = recommendations[0] if recommendations else None
        self.preview.set_state(board, best)
        if best is None:
            self.lbl_rec.setText("Öneri: Geçerli hamle bulunamadı.")
            return
        self.lbl_rec.setText(f"{best.explanation_tr}  [{best.total_score:.1f}/100]")
        s = best.sub_scores
        self.lbl_breakdown.setText(
            f"Hedef:{s.goal_progress:.2f}  Kombo:{s.special_combo:.2f}  "
            f"Şelale:{s.cascade_potential:.2f}  Engel:{s.blocker_damage:.2f}  "
            f"Kurulum:{s.setup_potential:.2f}  Güven:{best.board_confidence:.2f}"
        )
