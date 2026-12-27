"""Flexible NxM grid detector supporting irregular boards and holes."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import cv2
import numpy as np


@dataclass
class GridGeometry:
    rows: int
    cols: int
    roi_offset: tuple[int, int]  # (left, top) of analyzed ROI on screen
    cell_boxes: list[list[tuple[int, int, int, int]]]  # (x1, y1, x2, y2) relative to ROI
    cell_w: float
    cell_h: float

    def cell_center_roi(self, r: int, c: int) -> tuple[int, int]:
        x1, y1, x2, y2 = self.cell_boxes[r][c]
        return ((x1 + x2) // 2, (y1 + y2) // 2)

    def cell_centers_screen(self) -> list[list[tuple[int, int]]]:
        ox, oy = self.roi_offset
        return [
            [
                (ox + (x1 + x2) // 2, oy + (y1 + y2) // 2)
                for (x1, y1, x2, y2) in row
            ]
            for row in self.cell_boxes
        ]


def _cluster_1d_positions(values: np.ndarray, tol: float) -> list[float]:
    """Group sorted 1D coordinates separated by less than tol into cluster centers."""
    if len(values) == 0:
        return []
    sorted_vals = np.sort(values.astype(np.float64))
    clusters: list[list[float]] = [[float(sorted_vals[0])]]
    for v in sorted_vals[1:]:
        if v - clusters[-1][-1] <= tol:
            clusters[-1].append(float(v))
        else:
            clusters.append([float(v)])
    return [float(np.median(cl)) for cl in clusters]


def _fill_regular_axis(centers: list[float], pitch: float, limit_max: int) -> list[float]:
    """Fill missing internal slots along an axis if a row/col had holes or blockers."""
    if not centers or pitch <= 1.0:
        return centers
    filled: list[float] = [centers[0]]
    for c in centers[1:]:
        gap = c - filled[-1]
        steps = int(round(gap / pitch))
        if steps >= 2:
            for k in range(1, steps):
                filled.append(filled[0] + (len(filled)) * pitch)
        filled.append(c)

    # Smooth positions onto a least-squares regular lattice
    anchor = filled[0]
    indices = np.array([int(round((v - anchor) / pitch)) for v in filled], dtype=np.float64)
    vals = np.array(filled, dtype=np.float64)
    if len(indices) >= 2 and np.ptp(indices) > 0:
        slope, intercept = np.polyfit(indices, vals, 1)
        if slope > 1.0:
            max_idx = int(indices.max())
            lattice = [intercept + k * slope for k in range(max_idx + 1)]
            return [v for v in lattice if 0.0 <= v <= float(limit_max)]
    return filled


def _estimate_pitch(coords: np.ndarray, min_pitch: float, max_pitch: float) -> Optional[float]:
    if len(coords) < 2:
        return None
    diffs: list[float] = []
    # Pairwise nearest-neighbor distances along both axes
    for i in range(len(coords)):
        d = np.hypot(coords[:, 0] - coords[i, 0], coords[:, 1] - coords[i, 1])
        d = d[(d >= min_pitch) & (d <= max_pitch)]
        if len(d) > 0:
            diffs.append(float(np.min(d)))
    if not diffs:
        return None
    # Use lower quartile / histogram mode so diagonals aren't picked
    arr = np.array(diffs, dtype=np.float64)
    hist, edges = np.histogram(arr, bins=max(8, int((arr.max() - arr.min()) / 2.5) + 1))
    peak = int(np.argmax(hist))
    lo, hi = edges[peak], edges[peak + 1]
    in_bin = arr[(arr >= lo - 2.0) & (arr <= hi + 2.0)]
    return float(np.median(in_bin)) if len(in_bin) else float(np.median(arr))


def _filter_largest_board_cluster(
    centers: np.ndarray,
    sizes: np.ndarray,
    pitch: float,
) -> tuple[np.ndarray, np.ndarray]:
    """Keep the largest connected cluster of candy-like blobs separated by <= ~2.3*pitch."""
    n = len(centers)
    if n <= 3:
        return centers, sizes

    parent = list(range(n))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    max_dist = pitch * 2.35
    for i in range(n):
        for j in range(i + 1, n):
            dx = abs(centers[i, 0] - centers[j, 0])
            dy = abs(centers[i, 1] - centers[j, 1])
            if dx <= max_dist and dy <= max_dist:
                # Prefer grid-aligned neighbors (avoid bridging distant HUD icons)
                if dx <= pitch * 1.45 and dy <= pitch * 1.45:
                    union(i, j)
                elif dx <= pitch * 0.45 or dy <= pitch * 0.45:
                    union(i, j)

    groups: dict[int, list[int]] = {}
    for i in range(n):
        groups.setdefault(find(i), []).append(i)
    best_indices = max(groups.values(), key=len)
    return centers[best_indices], sizes[best_indices]


class GridDetector:
    """Detects variable-size NxM Candy Crush grids without assuming 9x9 or fixed boxes."""

    def detect_grid(
        self,
        bgr: np.ndarray,
        roi_offset: tuple[int, int] = (0, 0),
        forced_dims: Optional[tuple[int, int]] = None,
    ) -> GridGeometry:
        h, w = bgr.shape[:2]

        # When user explicitly calibrated tight board ROI and dimensions
        if forced_dims is not None:
            rows, cols = forced_dims
            cw = w / cols
            ch = h / rows
            boxes = [
                [
                    (int(round(c * cw)), int(round(r * ch)), int(round((c + 1) * cw)), int(round((r + 1) * ch)))
                    for c in range(cols)
                ]
                for r in range(rows)
            ]
            return GridGeometry(rows=rows, cols=cols, roi_offset=roi_offset, cell_boxes=boxes, cell_w=cw, cell_h=ch)

        # Primary detector: find high-saturation candy-like blobs and fit a regular lattice
        detected = self._detect_from_candy_blobs(bgr, roi_offset)
        if detected is not None:
            return detected

        # Fallback: divide ROI into square-like cells estimating 9x9
        rows, cols = 9, 9
        cw = w / cols
        ch = h / rows
        boxes = [
            [
                (int(round(c * cw)), int(round(r * ch)), int(round((c + 1) * cw)), int(round((r + 1) * ch)))
                for c in range(cols)
            ]
            for r in range(rows)
        ]
        return GridGeometry(rows=rows, cols=cols, roi_offset=roi_offset, cell_boxes=boxes, cell_w=cw, cell_h=ch)

    def _detect_from_candy_blobs(
        self,
        bgr: np.ndarray,
        roi_offset: tuple[int, int],
    ) -> Optional[GridGeometry]:
        h, w = bgr.shape[:2]
        min_dim = min(h, w)
        if min_dim < 100:
            return None

        hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
        sat = hsv[:, :, 1]
        val = hsv[:, :, 2]

        # Candy Crush candies are richly saturated (S~220-255) compared to tray/background
        mask = ((sat >= 155) & (val >= 95)).astype(np.uint8) * 255

        k_open = max(3, int(round(min_dim * 0.008)) | 1)
        k_close = max(3, int(round(min_dim * 0.012)) | 1)
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((k_open, k_open), np.uint8))
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((k_close, k_close), np.uint8))

        num_labels, _labels, stats, _centroids = cv2.connectedComponentsWithStats(mask, connectivity=8)
        if num_labels <= 4:
            return None

        min_box = min_dim * 0.045
        max_box = min_dim * 0.22
        raw_centers: list[tuple[float, float]] = []
        raw_sizes: list[tuple[float, float]] = []

        for idx in range(1, num_labels):
            bw = float(stats[idx, cv2.CC_STAT_WIDTH])
            bh = float(stats[idx, cv2.CC_STAT_HEIGHT])
            area = float(stats[idx, cv2.CC_STAT_AREA])
            if bw < min_box or bh < min_box or bw > max_box or bh > max_box:
                continue
            aspect = bw / max(bh, 1.0)
            if not (0.55 <= aspect <= 1.80):
                continue
            fill_ratio = area / max(bw * bh, 1.0)
            if fill_ratio < 0.35:
                continue
            cx = float(stats[idx, cv2.CC_STAT_LEFT]) + bw * 0.5
            cy = float(stats[idx, cv2.CC_STAT_TOP]) + bh * 0.5
            raw_centers.append((cx, cy))
            raw_sizes.append((bw, bh))

        if len(raw_centers) < 12:
            return None

        centers = np.array(raw_centers, dtype=np.float64)
        sizes = np.array(raw_sizes, dtype=np.float64)
        med_size = float(np.median(np.maximum(sizes[:, 0], sizes[:, 1])))

        size_ok = (
            (sizes[:, 0] >= med_size * 0.55)
            & (sizes[:, 0] <= med_size * 1.45)
            & (sizes[:, 1] >= med_size * 0.55)
            & (sizes[:, 1] <= med_size * 1.45)
        )
        centers = centers[size_ok]
        sizes = sizes[size_ok]
        if len(centers) < 12:
            return None

        # Estimate cell_w and cell_h separately from axis-aligned near pairs
        def axis_pitch(primary: np.ndarray, secondary: np.ndarray) -> Optional[float]:
            diffs: list[float] = []
            lo, hi = med_size * 0.85, med_size * 1.65
            sec_tol = med_size * 0.36
            for i in range(len(primary)):
                d_sec = np.abs(secondary - secondary[i])
                d_pri = np.abs(primary - primary[i])
                cands = d_pri[(d_sec <= sec_tol) & (d_pri >= lo) & (d_pri <= hi)]
                if len(cands) > 0:
                    diffs.append(float(np.min(cands)))
            if not diffs:
                return None
            arr = np.array(diffs, dtype=np.float64)
            hist, edges = np.histogram(arr, bins=max(8, int((arr.max() - arr.min()) / 1.5) + 1))
            peak = int(np.argmax(hist))
            in_bin = arr[(arr >= edges[peak] - 1.5) & (arr <= edges[peak + 1] + 1.5)]
            return float(np.median(in_bin)) if len(in_bin) else float(np.median(arr))

        cell_w = axis_pitch(centers[:, 0], centers[:, 1])
        cell_h = axis_pitch(centers[:, 1], centers[:, 0])
        if cell_w is None or cell_h is None:
            fallback_p = _estimate_pitch(centers, med_size * 0.85, med_size * 1.75)
            if fallback_p is None:
                return None
            cell_w = cell_w or fallback_p
            cell_h = cell_h or fallback_p

        if cell_w < 14.0 or cell_h < 14.0:
            return None

        # Vote for modular lattice phase (ox, oy) to cleanly reject random HUD/background blobs
        def best_phase(vals: np.ndarray, step: float) -> float:
            best_p = 0.0
            best_count = -1
            phases = np.linspace(0.0, step, num=max(24, int(step)), endpoint=False)
            tol = step * 0.22
            for ph in phases:
                rem = np.abs(((vals - ph + step * 0.5) % step) - step * 0.5)
                cnt = int(np.sum(rem <= tol))
                if cnt > best_count:
                    best_count = cnt
                    best_p = float(ph)
            return best_p

        ph_x = best_phase(centers[:, 0], cell_w)
        ph_y = best_phase(centers[:, 1], cell_h)
        tol_x = cell_w * 0.26
        tol_y = cell_h * 0.26
        rem_x = np.abs(((centers[:, 0] - ph_x + cell_w * 0.5) % cell_w) - cell_w * 0.5)
        rem_y = np.abs(((centers[:, 1] - ph_y + cell_h * 0.5) % cell_h) - cell_h * 0.5)
        inliers = (rem_x <= tol_x) & (rem_y <= tol_y)
        in_pts = centers[inliers]
        if len(in_pts) < 12:
            return None

        # Map each inlier to integer lattice coordinate (col_idx, row_idx)
        c_idx = np.rint((in_pts[:, 0] - ph_x) / cell_w).astype(int)
        r_idx = np.rint((in_pts[:, 1] - ph_y) / cell_h).astype(int)
        occupied: dict[tuple[int, int], list[tuple[float, float]]] = {}
        for i in range(len(in_pts)):
            occupied.setdefault((int(r_idx[i]), int(c_idx[i])), []).append(
                (float(in_pts[i, 0]), float(in_pts[i, 1]))
            )

        # Keep largest 8-connected (distance <= 1) lattice component — rejects distant booster bar
        unvisited = set(occupied.keys())
        best_comp: set[tuple[int, int]] = set()
        while unvisited:
            seed = unvisited.pop()
            comp = {seed}
            stack = [seed]
            while stack:
                cr, cc = stack.pop()
                for dr in (-1, 0, 1):
                    for dc in (-1, 0, 1):
                        if dr == 0 and dc == 0:
                            continue
                        nb = (cr + dr, cc + dc)
                        if nb in unvisited:
                            unvisited.remove(nb)
                            comp.add(nb)
                            stack.append(nb)
            if len(comp) > len(best_comp):
                best_comp = comp

        if len(best_comp) < 12:
            return None

        # Refine lattice origin and spacing with least-squares over the winning board component
        comp_rs: list[float] = []
        comp_cs: list[float] = []
        comp_xs: list[float] = []
        comp_ys: list[float] = []
        for (rr, cc) in sorted(best_comp):
            pts_rc = np.array(occupied[(rr, cc)], dtype=np.float64)
            comp_rs.append(float(rr))
            comp_cs.append(float(cc))
            comp_xs.append(float(np.median(pts_rc[:, 0])))
            comp_ys.append(float(np.median(pts_rc[:, 1])))

        r_min, r_max = int(min(comp_rs)), int(max(comp_rs))
        c_min, c_max = int(min(comp_cs)), int(max(comp_cs))
        rows = r_max - r_min + 1
        cols = c_max - c_min + 1
        if not (3 <= rows <= 12 and 3 <= cols <= 12):
            return None

        # Fit exact linear mapping from lattice index to pixel center
        if len(set(comp_cs)) >= 2:
            slope_x, intercept_x = np.polyfit(np.array(comp_cs) - c_min, np.array(comp_xs), 1)
            if slope_x > 10.0:
                cell_w = float(slope_x)
                origin_x = float(intercept_x)
            else:
                origin_x = float(min(comp_xs))
        else:
            origin_x = float(min(comp_xs))

        if len(set(comp_rs)) >= 2:
            slope_y, intercept_y = np.polyfit(np.array(comp_rs) - r_min, np.array(comp_ys), 1)
            if slope_y > 10.0:
                cell_h = float(slope_y)
                origin_y = float(intercept_y)
            else:
                origin_y = float(min(comp_ys))
        else:
            origin_y = float(min(comp_ys))

        boxes: list[list[tuple[int, int, int, int]]] = []
        for r in range(rows):
            row_boxes: list[tuple[int, int, int, int]] = []
            cy = origin_y + r * cell_h
            y1 = max(0, int(round(cy - cell_h * 0.5)))
            y2 = min(h, int(round(cy + cell_h * 0.5)))
            for c in range(cols):
                cx = origin_x + c * cell_w
                x1 = max(0, int(round(cx - cell_w * 0.5)))
                x2 = min(w, int(round(cx + cell_w * 0.5)))
                row_boxes.append((x1, y1, x2, y2))
            boxes.append(row_boxes)

        return GridGeometry(
            rows=rows,
            cols=cols,
            roi_offset=roi_offset,
            cell_boxes=boxes,
            cell_w=cell_w,
            cell_h=cell_h,
        )
