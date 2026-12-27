"""Three-layer hybrid cell classifier (TemplateBank + Lab/HSV + Sobel stripe energy)."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import cv2
import numpy as np

from engine.models import BlockerType, BoardState, CandyColor, Cell, SpecialType
from .grid import GridDetector, GridGeometry

CLASS_KEY_TO_STATE: dict[str, tuple[CandyColor, SpecialType, BlockerType, int, bool, bool]] = {
    # key: (color, special, blocker, blocker_layers, locked, is_ingredient)
    "red": (CandyColor.RED, SpecialType.NONE, BlockerType.NONE, 0, False, False),
    "blue": (CandyColor.BLUE, SpecialType.NONE, BlockerType.NONE, 0, False, False),
    "green": (CandyColor.GREEN, SpecialType.NONE, BlockerType.NONE, 0, False, False),
    "yellow": (CandyColor.YELLOW, SpecialType.NONE, BlockerType.NONE, 0, False, False),
    "orange": (CandyColor.ORANGE, SpecialType.NONE, BlockerType.NONE, 0, False, False),
    "purple": (CandyColor.PURPLE, SpecialType.NONE, BlockerType.NONE, 0, False, False),
    "red_striped_h": (CandyColor.RED, SpecialType.STRIPED_H, BlockerType.NONE, 0, False, False),
    "blue_striped_h": (CandyColor.BLUE, SpecialType.STRIPED_H, BlockerType.NONE, 0, False, False),
    "green_striped_h": (CandyColor.GREEN, SpecialType.STRIPED_H, BlockerType.NONE, 0, False, False),
    "yellow_striped_h": (CandyColor.YELLOW, SpecialType.STRIPED_H, BlockerType.NONE, 0, False, False),
    "orange_striped_h": (CandyColor.ORANGE, SpecialType.STRIPED_H, BlockerType.NONE, 0, False, False),
    "purple_striped_h": (CandyColor.PURPLE, SpecialType.STRIPED_H, BlockerType.NONE, 0, False, False),
    "red_striped_v": (CandyColor.RED, SpecialType.STRIPED_V, BlockerType.NONE, 0, False, False),
    "blue_striped_v": (CandyColor.BLUE, SpecialType.STRIPED_V, BlockerType.NONE, 0, False, False),
    "green_striped_v": (CandyColor.GREEN, SpecialType.STRIPED_V, BlockerType.NONE, 0, False, False),
    "yellow_striped_v": (CandyColor.YELLOW, SpecialType.STRIPED_V, BlockerType.NONE, 0, False, False),
    "orange_striped_v": (CandyColor.ORANGE, SpecialType.STRIPED_V, BlockerType.NONE, 0, False, False),
    "purple_striped_v": (CandyColor.PURPLE, SpecialType.STRIPED_V, BlockerType.NONE, 0, False, False),
    "red_wrapped": (CandyColor.RED, SpecialType.WRAPPED, BlockerType.NONE, 0, False, False),
    "blue_wrapped": (CandyColor.BLUE, SpecialType.WRAPPED, BlockerType.NONE, 0, False, False),
    "green_wrapped": (CandyColor.GREEN, SpecialType.WRAPPED, BlockerType.NONE, 0, False, False),
    "yellow_wrapped": (CandyColor.YELLOW, SpecialType.WRAPPED, BlockerType.NONE, 0, False, False),
    "orange_wrapped": (CandyColor.ORANGE, SpecialType.WRAPPED, BlockerType.NONE, 0, False, False),
    "purple_wrapped": (CandyColor.PURPLE, SpecialType.WRAPPED, BlockerType.NONE, 0, False, False),
    "color_bomb": (CandyColor.NONE, SpecialType.COLOR_BOMB, BlockerType.NONE, 0, False, False),
    "jelly_fish": (CandyColor.RED, SpecialType.JELLY_FISH, BlockerType.NONE, 0, False, False),
    "frosting_1": (CandyColor.NONE, SpecialType.NONE, BlockerType.FROSTING, 1, False, False),
    "frosting_2": (CandyColor.NONE, SpecialType.NONE, BlockerType.FROSTING, 2, False, False),
    "chocolate": (CandyColor.NONE, SpecialType.NONE, BlockerType.CHOCOLATE, 1, False, False),
    "licorice_swirl": (CandyColor.NONE, SpecialType.NONE, BlockerType.LICORICE_SWIRL, 1, False, False),
    "ingredient": (CandyColor.NONE, SpecialType.NONE, BlockerType.NONE, 0, False, True),
    "hole": (CandyColor.NONE, SpecialType.NONE, BlockerType.NONE, 0, False, False),
}

_COLOR_LIST = [
    CandyColor.RED,
    CandyColor.ORANGE,
    CandyColor.YELLOW,
    CandyColor.GREEN,
    CandyColor.BLUE,
    CandyColor.PURPLE,
]


def _read_bgr(path: Path) -> Optional[np.ndarray]:
    try:
        raw = np.fromfile(str(path), dtype=np.uint8)
        return cv2.imdecode(raw, cv2.IMREAD_COLOR)
    except Exception:
        return None


class TemplateBank:
    """Loads user calibration and reference icon templates without min-max normalization."""

    def __init__(
        self,
        user_dir: str | Path = "assets/user_templates",
        base_dir: str | Path = "assets/templates",
        wiki_dir: str | Path = "wiki_export/images",
        norm_size: tuple[int, int] = (48, 48),
    ) -> None:
        self.user_dir = Path(user_dir)
        self.base_dir = Path(base_dir)
        self.wiki_dir = Path(wiki_dir)
        self.norm_size = norm_size
        self.user_templates: list[tuple[str, np.ndarray]] = []
        self.base_templates: list[tuple[str, np.ndarray]] = []
        self.reload()

    def reload(self) -> None:
        self.user_templates = self._load_class_folders(self.user_dir)
        self.base_templates = self._load_class_folders(self.base_dir)
        if not self.base_templates and self.wiki_dir.exists():
            self.base_templates.extend(self._load_wiki_flat(self.wiki_dir))

    def _load_class_folders(self, root: Path) -> list[tuple[str, np.ndarray]]:
        items: list[tuple[str, np.ndarray]] = []
        if not root.exists():
            return items
        for key in CLASS_KEY_TO_STATE:
            folder = root / key
            if not folder.is_dir():
                continue
            for img_path in sorted(folder.glob("*.png")):
                img = _read_bgr(img_path)
                if img is not None:
                    items.append((key, cv2.resize(img, self.norm_size, interpolation=cv2.INTER_AREA)))
        return items

    def _load_wiki_flat(self, root: Path) -> list[tuple[str, np.ndarray]]:
        items: list[tuple[str, np.ndarray]] = []
        for img_path in sorted(root.glob("*.png")):
            low = img_path.stem.lower()
            matched_key: Optional[str] = None
            for color in ("red", "blue", "green", "yellow", "orange", "purple"):
                if color in low:
                    if "striped" in low and ("horiz" in low or "_h" in low):
                        matched_key = f"{color}_striped_h"
                    elif "striped" in low and ("vert" in low or "_v" in low):
                        matched_key = f"{color}_striped_v"
                    elif "wrapped" in low:
                        matched_key = f"{color}_wrapped"
                    elif "normal" in low or "regular" in low or "candy" in low:
                        matched_key = color
                    break
            if matched_key is None:
                if "color_bomb" in low or "colour_bomb" in low:
                    matched_key = "color_bomb"
                elif "licorice_swirl" in low or "liquorice_swirl" in low:
                    matched_key = "licorice_swirl"
                elif "chocolate" in low:
                    matched_key = "chocolate"
                elif "frosting" in low or "icing" in low:
                    matched_key = "frosting_1"
            if matched_key:
                img = _read_bgr(img_path)
                if img is not None:
                    items.append((matched_key, cv2.resize(img, self.norm_size, interpolation=cv2.INTER_AREA)))
        return items

    def match_best(
        self,
        cell_bgr: np.ndarray,
        *,
        user_only: bool = False,
    ) -> tuple[Optional[str], float]:
        """Return (class_key, raw_ncc_score) without min-max normalization."""
        templates = self.user_templates if user_only else (self.user_templates + self.base_templates)
        if not templates or cell_bgr.size == 0:
            return None, -1.0

        resized = cv2.resize(cell_bgr, self.norm_size, interpolation=cv2.INTER_AREA)
        best_key: Optional[str] = None
        best_score = -1.0
        for key, tmpl in templates:
            res = cv2.matchTemplate(resized, tmpl, cv2.TM_CCOEFF_NORMED)
            score = float(res[0, 0])
            if score > best_score:
                best_score = score
                best_key = key
        return best_key, best_score


class CellClassifier:
    """Three-layer classifier: (1) Hole/Jelly, (2) Color/Special/Blocker, (3) Lock/Bomb."""

    def __init__(self, template_bank: Optional[TemplateBank] = None) -> None:
        self.template_bank = template_bank or TemplateBank()

    def _detect_jelly_layers(self, cell_bgr: np.ndarray) -> int:
        """Detect 0/1/2 bright whitish translucent jelly backing in the outer cell rim."""
        h, w = cell_bgr.shape[:2]
        if h < 12 or w < 12:
            return 0
        hsv = cv2.cvtColor(cell_bgr, cv2.COLOR_BGR2HSV)
        rim_mask = np.zeros((h, w), dtype=bool)
        pad_y = max(2, int(round(h * 0.14)))
        pad_x = max(2, int(round(w * 0.14)))
        rim_mask[:pad_y, :] = True
        rim_mask[h - pad_y :, :] = True
        rim_mask[:, :pad_x] = True
        rim_mask[:, w - pad_x :] = True

        # Exclude very outermost 1-2 px border line
        if h > 16 and w > 16:
            rim_mask[0, :] = False
            rim_mask[-1, :] = False
            rim_mask[:, 0] = False
            rim_mask[:, -1] = False

        rim_s = hsv[:, :, 1][rim_mask]
        rim_v = hsv[:, :, 2][rim_mask]
        if rim_s.size == 0:
            return 0

        # Jelly plates appear distinctly brighter and less saturated than the dark blue-grey tray
        jelly_px = (rim_v >= 182) & (rim_s <= 82)
        ratio = float(np.mean(jelly_px))
        if ratio >= 0.62 and float(np.mean(rim_v[jelly_px])) >= 218.0:
            return 2
        if ratio >= 0.28:
            return 1
        return 0

    def _hue_votes(self, core_hsv: np.ndarray) -> tuple[CandyColor, float, int]:
        """Vote among the 6 basic Candy Crush colors using rich-saturation foreground pixels."""
        h = core_hsv[:, :, 0]
        s = core_hsv[:, :, 1]
        v = core_hsv[:, :, 2]

        # Real Candy Crush candies have very high saturation (typically S=220..255),
        # while wood roofs, stone floors, and the blue-grey board tray stay much lower.
        fg = (s >= 180) & (v >= 95)
        fg_count = int(np.sum(fg))
        total_px = max(core_hsv.shape[0] * core_hsv.shape[1], 1)
        if fg_count < total_px * 0.16:
            return CandyColor.NONE, 0.0, fg_count

        fh = h[fg]
        counts = {
            CandyColor.RED: int(np.sum((fh < 9) | (fh >= 166))),
            CandyColor.ORANGE: int(np.sum((fh >= 9) & (fh < 20))),
            CandyColor.YELLOW: int(np.sum((fh >= 20) & (fh < 42))),
            CandyColor.GREEN: int(np.sum((fh >= 42) & (fh < 88))),
            CandyColor.BLUE: int(np.sum((fh >= 88) & (fh < 128))),
            CandyColor.PURPLE: int(np.sum((fh >= 128) & (fh < 166))),
        }
        best_color = max(_COLOR_LIST, key=lambda col: counts[col])
        purity = counts[best_color] / max(fg_count, 1)
        return best_color, purity, fg_count

    def _detect_special_variant(
        self,
        cell_bgr: np.ndarray,
        core_bgr: np.ndarray,
        core_hsv: np.ndarray,
        dominant_color: CandyColor,
    ) -> tuple[SpecialType, float]:
        """Detect Striped H/V (white stripe + Sobel ratio) and Wrapped (outer wrapper frame)."""
        if dominant_color == CandyColor.NONE:
            return SpecialType.NONE, 0.0

        s = core_hsv[:, :, 1]
        v = core_hsv[:, :, 2]
        white_stripe_ratio = float(np.mean((s < 75) & (v > 205)))

        # Compute directional edge energy inside core
        gray = cv2.cvtColor(core_bgr, cv2.COLOR_BGR2GRAY)
        gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
        gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
        ex = float(np.mean(np.abs(gx)))
        ey = float(np.mean(np.abs(gy)))

        # Horizontal white stripes vary strongly vertically (ey >> ex)
        if white_stripe_ratio >= 0.10:
            if ey > ex * 1.32 and ey > 18.0:
                return SpecialType.STRIPED_H, min(0.95, 0.72 + white_stripe_ratio)
            if ex > ey * 1.32 and ex > 18.0:
                return SpecialType.STRIPED_V, min(0.95, 0.72 + white_stripe_ratio)

        # Wrapped candy exhibits a bright square candy-wrapper halo between core and cell rim
        h, w = cell_bgr.shape[:2]
        if h >= 20 and w >= 20:
            hsv_full = cv2.cvtColor(cell_bgr, cv2.COLOR_BGR2HSV)
            ring = np.zeros((h, w), dtype=bool)
            ring[int(h * 0.08) : int(h * 0.92), int(w * 0.08) : int(w * 0.92)] = True
            ring[int(h * 0.24) : int(h * 0.76), int(w * 0.24) : int(w * 0.76)] = False
            ring_edges = cv2.Canny(cv2.cvtColor(cell_bgr, cv2.COLOR_BGR2GRAY), 60, 160)
            ring_edge_density = float(np.mean(ring_edges[ring] > 0))
            ring_bright = float(np.mean((hsv_full[:, :, 2][ring] >= 195) & (hsv_full[:, :, 1][ring] <= 115)))
            if ring_edge_density >= 0.10 and ring_bright >= 0.30:
                return SpecialType.WRAPPED, 0.78

        return SpecialType.NONE, 0.0

    def _detect_color_bomb(self, core_hsv: np.ndarray) -> bool:
        """Color Bomb: dark neutral sphere studded with multi-colored sprinkles."""
        h = core_hsv[:, :, 0]
        s = core_hsv[:, :, 1]
        v = core_hsv[:, :, 2]

        dark_ratio = float(np.mean(v < 90))
        if dark_ratio < 0.22:
            return False

        bright_sat = (s >= 130) & (v >= 130)
        if np.sum(bright_sat) < max(6, int(core_hsv.shape[0] * core_hsv.shape[1] * 0.04)):
            return False

        fh = h[bright_sat]
        distinct_hues = 0
        for cond in (
            (fh < 11) | (fh >= 166),
            (fh >= 11) & (fh < 28),
            (fh >= 28) & (fh < 45),
            (fh >= 45) & (fh < 90),
            (fh >= 90) & (fh < 130),
            (fh >= 130) & (fh < 166),
        ):
            if int(np.sum(cond)) >= 2:
                distinct_hues += 1
        return distinct_hues >= 3

    def _detect_lock_overlay(self, cell_bgr: np.ndarray) -> bool:
        """Detect dark crossed licorice-lock bands over the cell corners/edges."""
        h, w = cell_bgr.shape[:2]
        if h < 18 or w < 18:
            return False
        hsv = cv2.cvtColor(cell_bgr, cv2.COLOR_BGR2HSV)
        dark = (hsv[:, :, 2] < 55) & (hsv[:, :, 1] < 95)
        diag_mask = np.zeros((h, w), dtype=bool)
        for i in range(h):
            j1 = int(i * (w - 1) / max(h - 1, 1))
            j2 = (w - 1) - j1
            for dj in (-1, 0, 1):
                if 0 <= j1 + dj < w:
                    diag_mask[i, j1 + dj] = True
                if 0 <= j2 + dj < w:
                    diag_mask[i, j2 + dj] = True
        diag_dark = float(np.mean(dark[diag_mask]))
        off_dark = float(np.mean(dark[~diag_mask]))
        return diag_dark >= 0.48 and (diag_dark - off_dark) >= 0.22

    def classify_cell(self, cell_bgr: np.ndarray) -> Cell:
        if cell_bgr.size == 0 or cell_bgr.shape[0] < 8 or cell_bgr.shape[1] < 8:
            return Cell(is_hole=True, confidence=0.5)

        jelly_layers = self._detect_jelly_layers(cell_bgr)

        # Priority 1: User-calibrated templates (raw NCC without min-max normalization)
        if self.template_bank.user_templates:
            key, score = self.template_bank.match_best(cell_bgr, user_only=True)
            if key is not None and score >= 0.84:
                if key == "hole":
                    return Cell(is_hole=True, confidence=min(1.0, score))
                color, special, blocker, blayers, locked, is_ing = CLASS_KEY_TO_STATE[key]
                return Cell(
                    is_hole=False,
                    jelly_layers=jelly_layers,
                    candy_color=color,
                    special=special,
                    blocker=blocker,
                    blocker_layers=blayers,
                    locked=locked,
                    is_ingredient=is_ing,
                    confidence=round(min(1.0, score), 3),
                )

        # Priority 2: Base/wiki templates when strongly confident
        if self.template_bank.base_templates:
            key, score = self.template_bank.match_best(cell_bgr, user_only=False)
            if key is not None and score >= 0.88 and key != "hole":
                color, special, blocker, blayers, locked, is_ing = CLASS_KEY_TO_STATE[key]
                return Cell(
                    is_hole=False,
                    jelly_layers=jelly_layers,
                    candy_color=color,
                    special=special,
                    blocker=blocker,
                    blocker_layers=blayers,
                    locked=locked,
                    is_ingredient=is_ing,
                    confidence=round(min(1.0, score), 3),
                )

        h, w = cell_bgr.shape[:2]
        pad_y = max(2, int(round(h * 0.16)))
        pad_x = max(2, int(round(w * 0.16)))
        core_bgr = cell_bgr[pad_y : h - pad_y, pad_x : w - pad_x]
        if core_bgr.size == 0:
            core_bgr = cell_bgr
        core_hsv = cv2.cvtColor(core_bgr, cv2.COLOR_BGR2HSV)

        # Check Color Bomb (dark base + multi-color sprinkles)
        if self._detect_color_bomb(core_hsv):
            locked = self._detect_lock_overlay(cell_bgr)
            return Cell(
                is_hole=False,
                jelly_layers=jelly_layers,
                candy_color=CandyColor.NONE,
                special=SpecialType.COLOR_BOMB,
                locked=locked,
                confidence=0.88,
            )

        # Check basic 6 candy colors via saturated foreground hue voting
        color, purity, fg_count = self._hue_votes(core_hsv)
        total_px = max(core_hsv.shape[0] * core_hsv.shape[1], 1)
        fg_ratio = fg_count / total_px

        if color != CandyColor.NONE and purity >= 0.45:
            # Distinguish real centered candies from flat/continuous background cutouts
            # (red carpet, wood roof, grass, water) which bleed uniformly into all 4 corners.
            corner_pad_y = max(3, int(round(h * 0.14)))
            corner_pad_x = max(3, int(round(w * 0.14)))
            corners_bgr = np.concatenate(
                [
                    cell_bgr[:corner_pad_y, :corner_pad_x].reshape(-1, 3),
                    cell_bgr[:corner_pad_y, w - corner_pad_x :].reshape(-1, 3),
                    cell_bgr[h - corner_pad_y :, :corner_pad_x].reshape(-1, 3),
                    cell_bgr[h - corner_pad_y :, w - corner_pad_x :].reshape(-1, 3),
                ],
                axis=0,
            )
            corners_hsv = cv2.cvtColor(corners_bgr.reshape(1, -1, 3), cv2.COLOR_BGR2HSV).reshape(-1, 3)
            c_fg = (corners_hsv[:, 1] >= 155) & (corners_hsv[:, 2] >= 80)
            c_h = corners_hsv[:, 0]
            if color == CandyColor.RED:
                same_hue_corner = (c_h < 9) | (c_h >= 166)
            elif color == CandyColor.ORANGE:
                same_hue_corner = (c_h >= 9) & (c_h < 20)
            elif color == CandyColor.YELLOW:
                same_hue_corner = (c_h >= 20) & (c_h < 42)
            elif color == CandyColor.GREEN:
                same_hue_corner = (c_h >= 42) & (c_h < 88)
            elif color == CandyColor.BLUE:
                same_hue_corner = (c_h >= 88) & (c_h < 128)
            else:
                same_hue_corner = (c_h >= 128) & (c_h < 166)

            corner_same_ratio = float(np.mean(c_fg & same_hue_corner))
            core_std = float(np.std(cv2.cvtColor(core_bgr, cv2.COLOR_BGR2GRAY)))
            core_s_med = float(np.median(core_hsv[:, :, 1]))
            core_v_p95 = float(np.percentile(core_hsv[:, :, 2], 95))

            # Real candies sit inside a tray/jelly border (low corner same-hue ratio)
            # AND exhibit glossy candy saturation & specular highlight brightness.
            if corner_same_ratio >= 0.48:
                return Cell(is_hole=True, jelly_layers=0, confidence=0.88)
            if corner_same_ratio >= 0.25 and core_std < 14.5:
                return Cell(is_hole=True, jelly_layers=0, confidence=0.86)
            if core_v_p95 < 185.0 or core_s_med < 165.0:
                # Guard against dark brown chocolate falling into low-value ORANGE bin
                mean_v = float(np.mean(core_hsv[:, :, 2]))
                mean_s = float(np.mean(core_hsv[:, :, 1]))
                if (
                    color == CandyColor.ORANGE
                    and 35.0 <= mean_v <= 125.0
                    and 50.0 <= mean_s <= 170.0
                    and fg_ratio > 0.55
                    and core_std < 22.0
                ):
                    return Cell(
                        is_hole=False,
                        jelly_layers=jelly_layers,
                        blocker=BlockerType.CHOCOLATE,
                        blocker_layers=1,
                        confidence=0.80,
                    )
                return Cell(is_hole=True, jelly_layers=0, confidence=0.84)

            # Guard against dark brown chocolate falling into low-value ORANGE bin
            mean_v = float(np.mean(core_hsv[:, :, 2]))
            mean_s = float(np.mean(core_hsv[:, :, 1]))
            if color == CandyColor.ORANGE and mean_v < 130.0 and mean_s < 165.0 and fg_ratio > 0.65:
                return Cell(
                    is_hole=False,
                    jelly_layers=jelly_layers,
                    blocker=BlockerType.CHOCOLATE,
                    blocker_layers=1,
                    confidence=0.80,
                )

            special, sp_conf = self._detect_special_variant(cell_bgr, core_bgr, core_hsv, color)
            locked = self._detect_lock_overlay(cell_bgr)
            conf = max(purity * min(1.0, fg_ratio / 0.30), sp_conf)
            return Cell(
                is_hole=False,
                jelly_layers=jelly_layers,
                candy_color=color,
                special=special,
                locked=locked,
                confidence=round(min(0.99, max(0.55, conf)), 3),
            )

        # Non-candy blockers vs holes
        cs = core_hsv[:, :, 1]
        cv = core_hsv[:, :, 2]
        ch = core_hsv[:, :, 0]
        mean_v = float(np.mean(cv))
        mean_s = float(np.mean(cs))

        # Frosting: bright white/ivory solid block covering the center
        if mean_v >= 190.0 and mean_s <= 58.0 and float(np.mean(cv >= 180)) >= 0.72:
            return Cell(
                is_hole=False,
                jelly_layers=jelly_layers,
                blocker=BlockerType.FROSTING,
                blocker_layers=1,
                confidence=0.82,
            )

        # Chocolate: uniform medium-dark brown block
        brown_ratio = float(np.mean((ch >= 6) & (ch <= 24) & (cv >= 35) & (cv <= 145) & (cs >= 45)))
        if brown_ratio >= 0.65:
            return Cell(
                is_hole=False,
                jelly_layers=jelly_layers,
                blocker=BlockerType.CHOCOLATE,
                blocker_layers=1,
                confidence=0.80,
            )

        # Licorice swirl: dark neutral textured spiral filling center
        dark_neutral = float(np.mean((cv <= 78) & (cs <= 75)))
        if dark_neutral >= 0.60:
            return Cell(
                is_hole=False,
                jelly_layers=jelly_layers,
                blocker=BlockerType.LICORICE_SWIRL,
                blocker_layers=1,
                confidence=0.78,
            )

        # Otherwise treat as empty board cutout / hole
        return Cell(is_hole=True, jelly_layers=0, confidence=0.85)


class VisionPipeline:
    """Combines GridDetector + CellClassifier into a single frame-to-BoardState pass."""

    def __init__(
        self,
        grid_detector: Optional[GridDetector] = None,
        classifier: Optional[CellClassifier] = None,
    ) -> None:
        self.grid_detector = grid_detector or GridDetector()
        self.classifier = classifier or CellClassifier()

    def analyze_frame(
        self,
        bgr: np.ndarray,
        roi_offset: tuple[int, int] = (0, 0),
        forced_dims: Optional[tuple[int, int]] = None,
    ) -> tuple[BoardState, GridGeometry]:
        geom = self.grid_detector.detect_grid(bgr, roi_offset=roi_offset, forced_dims=forced_dims)
        grid: list[list[Cell]] = []
        for r in range(geom.rows):
            row_cells: list[Cell] = []
            for c in range(geom.cols):
                x1, y1, x2, y2 = geom.cell_boxes[r][c]
                crop = bgr[y1:y2, x1:x2]
                row_cells.append(self.classifier.classify_cell(crop))
            grid.append(row_cells)

        # Trim fully empty/hole outer borders if dimensions were auto-detected
        if forced_dims is None and grid:
            r0, r1 = 0, len(grid) - 1
            c0, c1 = 0, len(grid[0]) - 1
            while r0 <= r1 and all(cell.is_hole for cell in grid[r0]):
                r0 += 1
            while r1 >= r0 and all(cell.is_hole for cell in grid[r1]):
                r1 -= 1
            while c0 <= c1 and all(grid[rr][c0].is_hole for rr in range(r0, r1 + 1)):
                c0 += 1
            while c1 >= c0 and all(grid[rr][c1].is_hole for rr in range(r0, r1 + 1)):
                c1 -= 1
            if r0 > 0 or r1 < len(grid) - 1 or c0 > 0 or c1 < len(grid[0]) - 1:
                if r1 >= r0 and c1 >= c0:
                    grid = [row[c0 : c1 + 1] for row in grid[r0 : r1 + 1]]
                    boxes = [row[c0 : c1 + 1] for row in geom.cell_boxes[r0 : r1 + 1]]
                    geom = GridGeometry(
                        rows=len(grid),
                        cols=len(grid[0]),
                        roi_offset=geom.roi_offset,
                        cell_boxes=boxes,
                        cell_w=geom.cell_w,
                        cell_h=geom.cell_h,
                    )

        return BoardState(rows=len(grid), cols=len(grid[0]) if grid else 0, grid=grid), geom
