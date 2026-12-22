"""Shared global label collision detection, connector clearance, and canvas bounds normalization."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Iterable, Sequence


@dataclass(frozen=True)
class Rect:
    """Axis-aligned bounding rectangle."""

    x0: float
    y0: float
    x1: float
    y1: float

    @property
    def cx(self) -> float:
        return (self.x0 + self.x1) / 2.0

    @property
    def cy(self) -> float:
        return (self.y0 + self.y1) / 2.0

    @property
    def w(self) -> float:
        return max(0.0, self.x1 - self.x0)

    @property
    def h(self) -> float:
        return max(0.0, self.y1 - self.y0)

    def expanded(self, pad: float) -> "Rect":
        return Rect(self.x0 - pad, self.y0 - pad, self.x1 + pad, self.y1 + pad)

    def intersects(self, other: "Rect", pad: float = 0.0) -> bool:
        return not (
            self.x1 + pad <= other.x0
            or other.x1 + pad <= self.x0
            or self.y1 + pad <= other.y0
            or other.y1 + pad <= self.y0
        )

    def intersects_segment(
        self, p0: tuple[float, float], p1: tuple[float, float], pad: float = 4.0
    ) -> bool:
        bx0, by0 = self.x0 - pad, self.y0 - pad
        bx1, by1 = self.x1 + pad, self.y1 + pad
        if max(p0[0], p1[0]) < bx0 or min(p0[0], p1[0]) > bx1:
            return False
        if max(p0[1], p1[1]) < by0 or min(p0[1], p1[1]) > by1:
            return False
        # Sample along segment for exact intersection check
        steps = 12
        for i in range(steps + 1):
            t = i / steps
            sx = p0[0] + (p1[0] - p0[0]) * t
            sy = p0[1] + (p1[1] - p0[1]) * t
            if bx0 <= sx <= bx1 and by0 <= sy <= by1:
                return True
        return False


def measure_label_rect(text: str, cx: float, cy: float, *, font_size: float = 11.0) -> Rect:
    """Estimate accurate pill bounding box for an edge/cardinality label."""
    char_w = font_size * 0.62
    pill_w = max(50.0, len(text) * char_w + 20.0)
    pill_h = max(22.0, font_size + 11.0)
    return Rect(cx - pill_w / 2.0, cy - pill_h / 2.0, cx + pill_w / 2.0, cy + pill_h / 2.0)


def _display_label_for_edge(edge: object, is_crows_foot: bool) -> str:
    meta = getattr(edge, "metadata", None) or {}
    if is_crows_foot and meta.get("relationship_name"):
        card = meta.get("cardinality", "1:N")
        return f"{card} {meta['relationship_name']}"
    return str(getattr(edge, "label", "") or "")


def resolve_edge_labels(
    pos_edges: Sequence[object],
    node_boxes: Iterable[Rect],
    *,
    is_crows_foot: bool = False,
    min_top_y: float = 72.0,
    min_left_x: float = 20.0,
) -> None:
    """Resolve label-to-node, label-to-marker, label-to-connector, and label-to-label collisions."""
    node_rects = list(node_boxes)

    # Build exclusion zones around every connector endpoint (arrowheads & Crow's Foot symbols)
    marker_rects: list[Rect] = []
    all_segments: list[tuple[int, tuple[float, float], tuple[float, float]]] = []
    for idx, pe in enumerate(pos_edges):
        pts = getattr(pe, "points", [])
        if len(pts) >= 2:
            for s_pt in (pts[0], pts[-1]):
                marker_rects.append(Rect(s_pt[0] - 26.0, s_pt[1] - 22.0, s_pt[0] + 26.0, s_pt[1] + 22.0))
            for i in range(len(pts) - 1):
                all_segments.append((idx, pts[i], pts[i + 1]))

    placed_labels: list[Rect] = []

    for idx, pe in enumerate(pos_edges):
        pts = getattr(pe, "points", [])
        lbl_text = _display_label_for_edge(pe.edge, is_crows_foot)
        if not lbl_text or len(pts) < 2:
            continue

        lbl_font = 11.5 if is_crows_foot else 11.0
        candidates = _generate_label_candidates(pts, pe.label_pos, is_crows_foot)
        best_pos = candidates[0]
        best_score = float("inf")
        best_rect = measure_label_rect(lbl_text, best_pos[0], best_pos[1], font_size=lbl_font)

        for cand_order, (cx, cy) in enumerate(candidates):
            rect = measure_label_rect(lbl_text, cx, cy, font_size=lbl_font)
            score = cand_order * 0.5  # Slight preference for earlier/closer candidates

            if rect.x0 < min_left_x:
                score += 4000.0 + (min_left_x - rect.x0) * 10.0
            if rect.y0 < min_top_y:
                score += 4000.0 + (min_top_y - rect.y0) * 10.0

            # 1. Label-to-node collisions
            for nr in node_rects:
                if rect.intersects(nr, pad=8.0):
                    score += 10000.0

            # 2. Label-to-cardinality/arrowhead marker collisions
            for mr in marker_rects:
                if rect.intersects(mr, pad=4.0):
                    score += 6500.0

            # 3. Label-to-label collisions
            for pr in placed_labels:
                if rect.intersects(pr, pad=8.0):
                    score += 9000.0

            # 4. Label-to-connector line collisions (keep labels offset cleanly beside lines)
            for seg_edge_idx, s0, s1 in all_segments:
                pad = 3.0 if seg_edge_idx == idx else 6.0
                if rect.intersects_segment(s0, s1, pad=pad):
                    score += 1200.0 if seg_edge_idx == idx else 2200.0

            if score < best_score:
                best_score = score
                best_pos = (cx, cy)
                best_rect = rect
                if score < 5.0:
                    break

        pe.label_pos = best_pos
        placed_labels.append(best_rect)


def _generate_label_candidates(
    pts: Sequence[tuple[float, float]],
    initial_pos: tuple[float, float],
    is_crows_foot: bool,
) -> list[tuple[float, float]]:
    """Generate ordered perpendicular and along-segment candidate positions."""
    # Pick the longest segment (often the horizontal or main connector span)
    best_seg = (pts[0], pts[1])
    best_len = -1.0
    for i in range(len(pts) - 1):
        seg_len = math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1])
        if seg_len > best_len:
            best_len = seg_len
            best_seg = (pts[i], pts[i + 1])

    p0, p1 = best_seg
    dx = p1[0] - p0[0]
    dy = p1[1] - p0[1]
    dist = math.hypot(dx, dy) or 1.0
    ux, uy = dx / dist, dy / dist
    # Perpendicular unit normal (pointing up for LR, right for TD)
    nx, ny = -uy, ux
    if abs(nx) < 0.2 and ny > 0:
        nx, ny = -nx, -ny

    mx, my = (p0[0] + p1[0]) / 2.0, (p0[1] + p1[1]) / 2.0
    base_off = 22.0 if is_crows_foot else 16.0

    candidates: list[tuple[float, float]] = []
    # 1. Clean perpendicular offsets tightly anchored around the segment midpoint
    mults = (1.0, -1.0, 1.65, -1.65, 2.4, -2.4, 3.2, -3.2) if is_crows_foot else (0.9, -0.9, 1.5, -1.5, 2.2, -2.2, 2.9, -2.9)
    for mult in mults:
        off = base_off * mult
        candidates.append((mx + nx * off, my + ny * off))

    # 2. Small along-segment shifts near the midpoint (never floating far away from the line)
    for t in (0.38, 0.62, 0.25, 0.75):
        sx = p0[0] + dx * t
        sy = p0[1] + dy * t
        for mult in (1.0, -1.0, 1.75, -1.75, 2.6, -2.6):
            off = base_off * mult
            candidates.append((sx + nx * off, sy + ny * off))

    # 3. Secondary segments if primary segment is blocked near a node/marker
    for i in range(len(pts) - 1):
        sp0, sp1 = pts[i], pts[i + 1]
        if math.hypot(sp1[0] - sp0[0], sp1[1] - sp0[1]) < 36.0:
            continue
        smx, smy = (sp0[0] + sp1[0]) / 2.0, (sp0[1] + sp1[1]) / 2.0
        for dx_n, dy_n in ((0, -20), (0, 20), (28, -18), (-28, -18), (28, 18), (-28, 18)):
            candidates.append((smx + dx_n, smy + dy_n))

    # 4. Initial hint fallback
    candidates.append(initial_pos)
    return candidates


def normalize_layout_bounds(
    layout: object,
    *,
    is_crows_foot: bool = False,
    min_margin_x: float = 80.0,
    min_top_y: float = 88.0,
    min_bottom_margin: float = 68.0,
) -> None:
    """Shift coordinates and expand canvas width/height so zero nodes or labels are clipped."""
    nodes = list(getattr(layout, "nodes", {}).values())
    edges = list(getattr(layout, "edges", []))
    if not nodes:
        return

    min_x = min(pn.x for pn in nodes)
    min_y = min(pn.y for pn in nodes)
    max_x = max(pn.x + pn.w for pn in nodes)
    max_y = max(pn.y + pn.h for pn in nodes)

    for pe in edges:
        for px, py in pe.points:
            min_x = min(min_x, px - 12.0)
            min_y = min(min_y, py - 12.0)
            max_x = max(max_x, px + 12.0)
            max_y = max(max_y, py + 12.0)
        lbl = _display_label_for_edge(pe.edge, is_crows_foot)
        if lbl:
            r = measure_label_rect(lbl, pe.label_pos[0], pe.label_pos[1])
            min_x = min(min_x, r.x0)
            min_y = min(min_y, r.y0)
            max_x = max(max_x, r.x1)
            max_y = max(max_y, r.y1)

    shift_x = max(0.0, min_margin_x - min_x)
    shift_y = max(0.0, min_top_y - min_y)

    if shift_x > 0.5 or shift_y > 0.5:
        for pn in nodes:
            pn.x += shift_x
            pn.y += shift_y
        for pe in edges:
            pe.points = [(px + shift_x, py + shift_y) for px, py in pe.points]
            pe.label_pos = (pe.label_pos[0] + shift_x, pe.label_pos[1] + shift_y)
        if getattr(layout, "is_sequence", False):
            layout.lifeline_bottom += shift_y
        max_x += shift_x
        max_y += shift_y

    layout.width = max(float(getattr(layout, "width", 640.0)), max_x + min_margin_x + 24.0)
    layout.height = max(float(getattr(layout, "height", 400.0)), max_y + min_bottom_margin)
