"""Pure-Python diagram layout engine, intelligent connector router, Graphviz DOT builder, and Academic/Vector SVG renderer."""

from __future__ import annotations

import html
import math
from collections import defaultdict, deque
from dataclasses import dataclass, field

from database.models import DiagramEdge, DiagramNode
from services.layout_collision import (
    Rect,
    measure_label_rect,
    normalize_layout_bounds,
    resolve_edge_labels,
)
from utils.config import THEMES
from utils.helpers import wrap_label


@dataclass
class PositionedNode:
    """Layout coordinates and visual dimensions for a node."""

    node: DiagramNode
    x: float
    y: float
    w: float
    h: float

    @property
    def cx(self) -> float:
        return self.x + self.w / 2.0

    @property
    def cy(self) -> float:
        return self.y + self.h / 2.0

    def to_rect(self, pad: float = 0.0) -> Rect:
        return Rect(self.x - pad, self.y - pad, self.x + self.w + pad, self.y + self.h + pad)


@dataclass
class PositionedEdge:
    """Routed coordinates and metadata for an edge."""

    edge: DiagramEdge
    points: list[tuple[float, float]] = field(default_factory=list)
    label_pos: tuple[float, float] = (0.0, 0.0)
    curve_type: str = "straight"  # straight, orthogonal, curved, skip, feedback


@dataclass
class DiagramLayout:
    """Complete computed geometry ready for 2D Academic SVG, PNG/PDF, and 3D Exploration rendering."""

    title: str
    diagram_type: str
    direction: str
    width: float
    height: float
    nodes: dict[str, PositionedNode] = field(default_factory=dict)
    edges: list[PositionedEdge] = field(default_factory=list)
    is_sequence: bool = False
    lifeline_bottom: float = 0.0
    is_cnn: bool = False
    is_er: bool = False
    er_notation: str = "crows_foot"


class LayoutService:
    """Computes intelligent layouts, obstacle-avoiding routes, and publication-quality vector SVG."""

    def compute_layout(
        self,
        title: str,
        diagram_type: str,
        direction: str,
        nodes: list[DiagramNode],
        edges: list[DiagramEdge],
        *,
        er_notation: str = "crows_foot",
        visualization_mode: str = "exploration",
    ) -> DiagramLayout:
        if not nodes:
            placeholder = DiagramNode(id="N1", label=title or "Empty Diagram", shape="round", role="terminal")
            nodes = [placeholder]

        if diagram_type == "UML Sequence Diagram":
            return self._layout_sequence(title, diagram_type, direction, nodes, edges)

        is_cnn = any((n.metadata or {}).get("layer_type") for n in nodes)
        if is_cnn:
            return self._layout_cnn(title, diagram_type, direction, nodes, edges)

        is_er = diagram_type == "Entity Relationship Diagram"
        if is_er and er_notation == "chen":
            return self._layout_er_chen(title, diagram_type, direction, nodes, edges)

        return self._layout_layered_graph(
            title,
            diagram_type,
            direction,
            nodes,
            edges,
            is_er=is_er,
            er_notation=er_notation,
        )

    # ------------------------------------------------------------------
    # Sequence Diagram Layout
    # ------------------------------------------------------------------
    def _layout_sequence(
        self,
        title: str,
        diagram_type: str,
        direction: str,
        nodes: list[DiagramNode],
        edges: list[DiagramEdge],
    ) -> DiagramLayout:
        margin_x = 68.0
        top_header = 88.0
        box_w = max(160.0, max((len(n.label) * 7.8 + 34.0 for n in nodes), default=160.0))
        box_h = 58.0
        max_lbl_w = max((len(e.label) * 6.8 + 24.0 for e in edges if e.label), default=60.0)
        col_gap = max(78.0, min(180.0, max_lbl_w * 0.55 + 48.0))
        step_gap = 64.0

        positioned: dict[str, PositionedNode] = {}
        for idx, n in enumerate(nodes):
            x = margin_x + idx * (box_w + col_gap)
            positioned[n.id] = PositionedNode(node=n, x=x, y=top_header, w=box_w, h=box_h)

        lifeline_top = top_header + box_h
        lifeline_bottom = lifeline_top + max(2, len(edges)) * step_gap + 46.0

        pos_edges: list[PositionedEdge] = []
        for idx, e in enumerate(edges):
            if e.source not in positioned or e.target not in positioned:
                continue
            y = lifeline_top + 46.0 + idx * step_gap
            sx = positioned[e.source].cx
            tx = positioned[e.target].cx
            pos_edges.append(
                PositionedEdge(
                    edge=e,
                    points=[(sx, y), (tx, y)],
                    label_pos=((sx + tx) / 2.0, y - 16.0),
                    curve_type="straight",
                )
            )

        total_w = max(600.0, margin_x * 2 + len(nodes) * box_w + max(0, len(nodes) - 1) * col_gap)
        total_h = lifeline_bottom + 48.0
        layout = DiagramLayout(
            title=title,
            diagram_type=diagram_type,
            direction="LR",
            width=total_w,
            height=total_h,
            nodes=positioned,
            edges=pos_edges,
            is_sequence=True,
            lifeline_bottom=lifeline_bottom,
        )
        normalize_layout_bounds(layout, min_margin_x=56.0, min_top_y=86.0)
        return layout

    # ------------------------------------------------------------------
    # CNN Tensor-Proportional Layout (Zero Label Overlap / Clipping)
    # ------------------------------------------------------------------
    def _layout_cnn(
        self,
        title: str,
        diagram_type: str,
        direction: str,
        nodes: list[DiagramNode],
        edges: list[DiagramEdge],
    ) -> DiagramLayout:
        is_horizontal = direction in {"LR", "RL"}
        margin_x = 68.0
        top_y = 148.0

        dims: dict[str, tuple[float, float]] = {}
        for n in nodes:
            meta = n.metadata or {}
            ltype = str(meta.get("layer_type") or "")
            out_shape = meta.get("output_shape") or [112, 112, 64]
            h_dim, w_dim, ch = int(out_shape[0]), int(out_shape[1]), int(out_shape[2])

            out_str = str(meta.get("output_shape_str") or "")
            op_str = self._cnn_op_detail(meta, ltype)
            label_w = len(n.label) * 7.8 + 38.0
            dim_w = len(out_str) * 7.4 + 38.0
            op_w = len(op_str) * 6.5 + 34.0
            min_text_w = max(148.0, label_w, dim_w, op_w)

            if ltype in {"flatten", "gap", "dense", "softmax"}:
                nw = max(min_text_w, 152.0)
                nh = 98.0 if ltype in {"dense", "softmax"} else 92.0
            elif ltype in {"batchnorm", "relu"}:
                nw = max(min_text_w, 148.0)
                nh = 92.0
            else:
                spatial_scale = max(0.58, min(1.15, (max(h_dim, w_dim) / 224.0) * 0.65 + 0.48))
                ch_bonus = min(36.0, math.log2(max(2, ch)) * 4.5)
                nw = max(min_text_w, min(220.0, 134.0 + ch_bonus))
                nh = max(94.0, min(168.0, 128.0 * spatial_scale + 24.0))
            dims[n.id] = (nw, nh)

        # Ensure enough horizontal gap for tensor flow labels + 2.5D plate offsets
        seq_edges = [e for e in edges if (e.metadata or {}).get("connection_type") != "skip" and e.style != "dashed"]
        max_edge_lbl_w = max((len(e.label) * 6.6 + 26.0 for e in seq_edges if e.label), default=86.0)
        gap_h = max(116.0, min(190.0, max_edge_lbl_w + 38.0))
        gap_v = 96.0

        positioned: dict[str, PositionedNode] = {}
        ordered_nodes = list(reversed(nodes)) if direction in {"RL", "BT"} else list(nodes)

        if is_horizontal:
            max_h = max(dims[n.id][1] for n in ordered_nodes)
            cur_x = margin_x
            center_y = top_y + max_h / 2.0
            for n in ordered_nodes:
                nw, nh = dims[n.id]
                positioned[n.id] = PositionedNode(node=n, x=cur_x, y=center_y - nh / 2.0, w=nw, h=nh)
                cur_x += nw + gap_h
            total_w = max(760.0, cur_x - gap_h + margin_x)
            total_h = max(440.0, top_y + max_h + 96.0)
        else:
            max_w = max(dims[n.id][0] for n in ordered_nodes)
            total_w = max(680.0, max_w + margin_x * 2 + 200.0)
            cx_mid = total_w / 2.0
            cur_y = 100.0
            for n in ordered_nodes:
                nw, nh = dims[n.id]
                positioned[n.id] = PositionedNode(node=n, x=cx_mid - nw / 2.0, y=cur_y, w=nw, h=nh)
                cur_y += nh + gap_v
            total_h = max(460.0, cur_y + 44.0)

        min_node_top = min(pn.y for pn in positioned.values())
        max_node_right = max(pn.x + pn.w for pn in positioned.values())

        pos_edges: list[PositionedEdge] = []
        skip_idx = 0
        for e in edges:
            if e.source not in positioned or e.target not in positioned:
                continue
            sp = positioned[e.source]
            tp = positioned[e.target]
            is_skip = (e.metadata or {}).get("connection_type") == "skip" or e.style == "dashed"
            if is_skip:
                skip_idx += 1
                if is_horizontal:
                    arch_y = min_node_top - 48.0 - (skip_idx - 1) * 32.0
                    p0 = (sp.cx, sp.y - 8.0)
                    p1 = (sp.cx, arch_y)
                    p2 = (tp.cx, arch_y)
                    p3 = (tp.cx, tp.y - 8.0)
                    pos_edges.append(
                        PositionedEdge(
                            edge=e,
                            points=[p0, p1, p2, p3],
                            label_pos=((sp.cx + tp.cx) / 2.0, arch_y - 18.0),
                            curve_type="skip",
                        )
                    )
                else:
                    arch_x = max_node_right + 68.0 + (skip_idx - 1) * 34.0
                    p0 = (sp.x + sp.w + 8.0, sp.cy)
                    p1 = (arch_x, sp.cy)
                    p2 = (arch_x, tp.cy)
                    p3 = (tp.x + tp.w + 8.0, tp.cy)
                    pos_edges.append(
                        PositionedEdge(
                            edge=e,
                            points=[p0, p1, p2, p3],
                            label_pos=(arch_x + 18.0, (sp.cy + tp.cy) / 2.0),
                            curve_type="skip",
                        )
                    )
            else:
                if is_horizontal:
                    # Handle RL vs LR correctly
                    if sp.cx <= tp.cx:
                        p0 = (sp.x + sp.w + 8.0, sp.cy)
                        p1 = (tp.x, tp.cy)
                    else:
                        p0 = (sp.x, sp.cy)
                        p1 = (tp.x + tp.w + 8.0, tp.cy)
                    lbl_pos = ((p0[0] + p1[0]) / 2.0, sp.cy + 24.0)
                else:
                    if sp.cy <= tp.cy:
                        p0 = (sp.cx, sp.y + sp.h)
                        p1 = (tp.cx, tp.y - 8.0)
                    else:
                        p0 = (sp.cx, sp.y - 8.0)
                        p1 = (tp.cx, tp.y + tp.h)
                    lbl_pos = (p0[0] + 54.0, (p0[1] + p1[1]) / 2.0)
                pos_edges.append(
                    PositionedEdge(
                        edge=e,
                        points=[p0, p1],
                        label_pos=lbl_pos,
                        curve_type="straight",
                    )
                )

        # Pad node obstacle rects slightly for 2.5D stacked plates
        node_rects = [Rect(pn.x - 4.0, pn.y - 10.0, pn.x + pn.w + 10.0, pn.y + pn.h + 4.0) for pn in positioned.values()]
        resolve_edge_labels(pos_edges, node_rects, is_crows_foot=False, min_top_y=74.0)

        layout = DiagramLayout(
            title=title,
            diagram_type=diagram_type,
            direction=direction,
            width=total_w,
            height=total_h,
            nodes=positioned,
            edges=pos_edges,
            is_cnn=True,
        )
        normalize_layout_bounds(layout, min_margin_x=56.0, min_top_y=92.0)
        return layout

    @staticmethod
    def _cnn_op_detail(meta: dict, ltype: str) -> str:
        if meta.get("kernel_size"):
            return f"k={meta['kernel_size']}x{meta['kernel_size']} s={meta.get('stride', 1)}"
        if meta.get("pool_size"):
            return f"pool={meta['pool_size']}x{meta['pool_size']} s={meta.get('stride', 2)}"
        if ltype in {"dense", "softmax"}:
            return f"units={meta.get('channels', '')}"
        if meta.get("operation"):
            return str(meta["operation"])[:22]
        return ""

    # ------------------------------------------------------------------
    # Chen ER Spacious Layout (Entities + Attribute Ellipses + Diamonds)
    # ------------------------------------------------------------------
    def _layout_er_chen(
        self,
        title: str,
        diagram_type: str,
        direction: str,
        nodes: list[DiagramNode],
        edges: list[DiagramEdge],
    ) -> DiagramLayout:
        is_horizontal = direction in {"LR", "RL"}
        cols = max(2, min(3, math.ceil(math.sqrt(len(nodes))))) if len(nodes) > 2 else len(nodes)
        ent_w = max(176.0, max((len(n.label) * 8.4 + 36.0 for n in nodes), default=176.0))
        ent_h = 60.0
        cell_w = 460.0 if is_horizontal else 420.0
        cell_h = 330.0
        margin_x = 220.0
        margin_y = 195.0

        positioned: dict[str, PositionedNode] = {}
        for idx, n in enumerate(nodes):
            r = idx // cols if is_horizontal else idx % cols
            c = idx % cols if is_horizontal else idx // cols
            if direction == "RL":
                c = (cols - 1) - c
            if direction == "BT":
                rows_total = math.ceil(len(nodes) / cols)
                r = (rows_total - 1) - r
            cx = margin_x + c * cell_w
            cy = margin_y + r * cell_h
            positioned[n.id] = PositionedNode(
                node=n,
                x=cx - ent_w / 2.0,
                y=cy - ent_h / 2.0,
                w=ent_w,
                h=ent_h,
            )

        max_x = max((p.x + p.w for p in positioned.values()), default=640.0) + 225.0
        max_y = max((p.y + p.h for p in positioned.values()), default=440.0) + 185.0

        pos_edges: list[PositionedEdge] = []
        used_mids: list[tuple[float, float]] = []
        for e in edges:
            if e.source not in positioned or e.target not in positioned:
                continue
            sp = positioned[e.source]
            tp = positioned[e.target]
            p0, p1 = self._closest_box_anchors(sp, tp)
            mid = ((p0[0] + p1[0]) / 2.0, (p0[1] + p1[1]) / 2.0)
            for ux, uy in used_mids:
                if math.hypot(mid[0] - ux, mid[1] - uy) < 88.0:
                    mid = (mid[0], mid[1] + 64.0)
            used_mids.append(mid)
            pos_edges.append(
                PositionedEdge(
                    edge=e,
                    points=[p0, mid, p1],
                    label_pos=mid,
                    curve_type="chen_relationship",
                )
            )

        layout = DiagramLayout(
            title=title,
            diagram_type=diagram_type,
            direction=direction,
            width=max(880.0, max_x),
            height=max(580.0, max_y),
            nodes=positioned,
            edges=pos_edges,
            is_er=True,
            er_notation="chen",
        )
        # Ensure outer attribute ellipses fit comfortably inside canvas margins
        min_ax = min((pn.cx - 195.0 for pn in positioned.values()), default=50.0)
        min_ay = min((pn.cy - 120.0 for pn in positioned.values()), default=80.0)
        shift_x = max(0.0, 44.0 - min_ax)
        shift_y = max(0.0, 86.0 - min_ay)
        if shift_x > 0.5 or shift_y > 0.5:
            for pn in positioned.values():
                pn.x += shift_x
                pn.y += shift_y
            for pe in pos_edges:
                pe.points = [(px + shift_x, py + shift_y) for px, py in pe.points]
                pe.label_pos = (pe.label_pos[0] + shift_x, pe.label_pos[1] + shift_y)
            layout.width += shift_x
            layout.height += shift_y
        max_ax = max((pn.cx + 195.0 for pn in positioned.values()), default=layout.width)
        max_ay = max((pn.cy + 120.0 for pn in positioned.values()), default=layout.height)
        layout.width = max(layout.width, max_ax + 48.0)
        layout.height = max(layout.height, max_ay + 48.0)
        return layout

    # ------------------------------------------------------------------
    # Intelligent Layered Graph Layout + Multi-Port Branching & Global Collision
    # ------------------------------------------------------------------
    def _layout_layered_graph(
        self,
        title: str,
        diagram_type: str,
        direction: str,
        nodes: list[DiagramNode],
        edges: list[DiagramEdge],
        *,
        is_er: bool = False,
        er_notation: str = "crows_foot",
    ) -> DiagramLayout:
        node_map = {n.id: n for n in nodes}
        adj: dict[str, list[str]] = defaultdict(list)
        indeg: dict[str, int] = {n.id: 0 for n in nodes}

        # Ignore explicit feedback/back edges during topological layering
        for e in edges:
            btype = (e.metadata or {}).get("branch_type", "")
            if e.source in node_map and e.target in node_map and e.source != e.target:
                if btype == "feedback":
                    continue
                adj[e.source].append(e.target)
                indeg[e.target] += 1

        layers: dict[str, int] = {}
        roots = [n.id for n in nodes if indeg[n.id] == 0] or [nodes[0].id]
        queue: deque[str] = deque(roots)
        for r in roots:
            layers[r] = 0

        visited_edges: set[tuple[str, str]] = set()
        while queue:
            curr = queue.popleft()
            curr_layer = layers.get(curr, 0)
            for nxt in adj.get(curr, []):
                if (curr, nxt) in visited_edges:
                    continue
                visited_edges.add((curr, nxt))
                if curr_layer + 1 < len(nodes) and layers.get(nxt, -1) < curr_layer + 1:
                    layers[nxt] = curr_layer + 1
                    queue.append(nxt)

        next_layer = (max(layers.values()) + 1) if layers else 0
        for n in nodes:
            if n.id not in layers:
                layers[n.id] = next_layer
                next_layer += 1

        by_layer: dict[int, list[DiagramNode]] = defaultdict(list)
        for n in nodes:
            by_layer[layers[n.id]].append(n)

        # Deterministic branch ordering: PASS/primary nodes left/top, FAIL/secondary right/bottom
        for l_idx, l_nodes in by_layer.items():
            if len(l_nodes) > 1:
                l_nodes.sort(key=lambda nd: self._branch_sort_key(nd, edges))

        dims: dict[str, tuple[float, float]] = {n.id: self._measure_node(n) for n in nodes}
        is_horizontal = direction in {"LR", "RL"}
        ordered_layers = sorted(by_layer.keys())
        margin_x = 84.0
        top_y = 92.0

        is_crows_foot = is_er and er_notation == "crows_foot"
        max_lbl_w = max(
            (len(self._edge_display_text(e, is_crows_foot)) * 6.9 + 26.0 for e in edges if self._edge_display_text(e, is_crows_foot)),
            default=60.0,
        )
        has_branches = any(len(adj.get(nid, [])) >= 2 for nid in node_map)

        if is_er:
            gap_x = max(210.0, min(360.0, max_lbl_w + 116.0))
            gap_y = max(118.0, 96.0 + (24.0 if is_crows_foot else 0.0))
        else:
            gap_x = max(124.0 if has_branches else 104.0, min(240.0, max_lbl_w * 0.72 + 72.0))
            gap_y = max(112.0 if has_branches else 92.0, 96.0 + (26.0 if has_branches else 0.0))

        positioned: dict[str, PositionedNode] = {}

        if is_horizontal:
            max_cols_per_row = (
                4 if (is_er and len(ordered_layers) > 4)
                else (5 if len(ordered_layers) > 6 else max(1, len(ordered_layers)))
            )
            layer_chunks = [ordered_layers[i : i + max_cols_per_row] for i in range(0, len(ordered_layers), max_cols_per_row)]
            cur_y = top_y
            max_right = 680.0
            for chunk in layer_chunks:
                col_widths = [max(dims[n.id][0] for n in by_layer[l]) for l in chunk]
                chunk_h = max(
                    sum(dims[n.id][1] for n in by_layer[l]) + max(0, len(by_layer[l]) - 1) * gap_y
                    for l in chunk
                )
                cur_x = margin_x
                ordered_chunk = list(reversed(chunk)) if direction == "RL" else chunk
                widths_iter = list(reversed(col_widths)) if direction == "RL" else col_widths
                for c_idx, (l_idx, col_w) in enumerate(zip(ordered_chunk, widths_iter)):
                    col_nodes = list(by_layer[l_idx])
                    # Barycenter sort against already-positioned neighbors to minimize edge crossings
                    if c_idx > 0 and len(col_nodes) > 1:
                        def _bary_y(nd: DiagramNode) -> float:
                            nbrs = [
                                positioned[e.source].cy if e.target == nd.id else positioned[e.target].cy
                                for e in edges
                                if (e.target == nd.id and e.source in positioned)
                                or (e.source == nd.id and e.target in positioned)
                            ]
                            return sum(nbrs) / len(nbrs) if nbrs else 0.0

                        col_nodes.sort(key=_bary_y)

                    total_col_h = sum(dims[n.id][1] for n in col_nodes) + max(0, len(col_nodes) - 1) * gap_y
                    # For ER diagrams, align sparse columns toward connected neighbor barycenters
                    if is_er and c_idx > 0 and total_col_h < chunk_h - 10.0:
                        desired_ys: list[tuple[DiagramNode, float, float, float]] = []
                        for n in col_nodes:
                            nw = col_w if is_er else dims[n.id][0]
                            nh = dims[n.id][1]
                            nbr_ys = [
                                positioned[e.source].cy if e.target == n.id else positioned[e.target].cy
                                for e in edges
                                if (e.target == n.id and e.source in positioned)
                                or (e.source == n.id and e.target in positioned)
                            ]
                            target_cy = (sum(nbr_ys) / len(nbr_ys)) if nbr_ys else (cur_y + chunk_h / 2.0)
                            ny = max(cur_y, min(cur_y + chunk_h - nh, target_cy - nh / 2.0))
                            desired_ys.append((n, nw, nh, ny))
                        desired_ys.sort(key=lambda item: item[3])
                        prev_bottom = cur_y - gap_y
                        for n, nw, nh, ny in desired_ys:
                            ny = max(ny, prev_bottom + gap_y)
                            ny = min(ny, cur_y + chunk_h - nh)
                            positioned[n.id] = PositionedNode(node=n, x=cur_x, y=ny, w=nw, h=nh)
                            prev_bottom = ny + nh
                    else:
                        y_offset = cur_y + (chunk_h - total_col_h) / 2.0
                        for n in col_nodes:
                            nw = col_w if is_er else dims[n.id][0]
                            nh = dims[n.id][1]
                            nx = cur_x if is_er else cur_x + (col_w - nw) / 2.0
                            positioned[n.id] = PositionedNode(node=n, x=nx, y=y_offset, w=nw, h=nh)
                            y_offset += nh + gap_y
                    cur_x += col_w + gap_x
                max_right = max(max_right, cur_x - gap_x + margin_x)
                cur_y += chunk_h + gap_y * 1.25
            total_w = max_right
            total_h = max(420.0, cur_y + 48.0)
        else:
            ordered = list(reversed(ordered_layers)) if direction == "BT" else ordered_layers
            layer_heights = [max(dims[n.id][1] for n in by_layer[l]) for l in ordered]
            row_widths = [
                sum(dims[n.id][0] for n in by_layer[l]) + max(0, len(by_layer[l]) - 1) * gap_x
                for l in ordered
            ]
            total_w = max(720.0, max(row_widths) + margin_x * 2 + 120.0)
            cur_y = top_y
            for l_idx, lh in zip(ordered, layer_heights):
                row_nodes = by_layer[l_idx]
                rw = sum(dims[n.id][0] for n in row_nodes) + max(0, len(row_nodes) - 1) * gap_x
                cur_x = (total_w - rw) / 2.0
                row_xs: list[float] = []
                for n in row_nodes:
                    nw, nh = dims[n.id]
                    row_xs.append(cur_x)
                    cur_x += nw + gap_x

                # Align branch column nodes directly under their single parent's center axis
                if len(row_nodes) >= 2:
                    aligned_xs: list[float] = []
                    can_align = True
                    for idx_n, n in enumerate(row_nodes):
                        nw, _ = dims[n.id]
                        parents = [
                            positioned[e.source]
                            for e in edges
                            if e.target == n.id
                            and e.source in positioned
                            and (e.metadata or {}).get("branch_type", "") != "feedback"
                        ]
                        if len(parents) == 1 and len(adj.get(parents[0].node.id, [])) == 1:
                            aligned_xs.append(parents[0].cx - nw / 2.0)
                        else:
                            aligned_xs.append(row_xs[idx_n])
                    for idx_n in range(len(aligned_xs) - 1):
                        nw_curr = dims[row_nodes[idx_n].id][0]
                        if aligned_xs[idx_n] + nw_curr + gap_x * 0.45 > aligned_xs[idx_n + 1]:
                            can_align = False
                            break
                    if can_align:
                        row_xs = aligned_xs

                for n, nx in zip(row_nodes, row_xs):
                    nw, nh = dims[n.id]
                    ny = cur_y + (lh - nh) / 2.0
                    positioned[n.id] = PositionedNode(node=n, x=nx, y=ny, w=nw, h=nh)
                cur_y += lh + gap_y
            total_h = max(440.0, cur_y + 56.0)

        # Precompute multi-port fan-out & fan-in slot maps so multiple edges separate cleanly
        out_groups: dict[str, list[int]] = defaultdict(list)
        in_groups: dict[str, list[int]] = defaultdict(list)
        for idx, e in enumerate(edges):
            if e.source in positioned and e.target in positioned:
                if (e.metadata or {}).get("branch_type") != "feedback":
                    out_groups[e.source].append(idx)
                    in_groups[e.target].append(idx)

        all_boxes = list(positioned.values())
        pos_edges: list[PositionedEdge] = []

        for idx, e in enumerate(edges):
            if e.source not in positioned or e.target not in positioned:
                continue
            sp = positioned[e.source]
            tp = positioned[e.target]
            out_list = out_groups.get(e.source, [idx])
            in_list = in_groups.get(e.target, [idx])
            out_slot = out_list.index(idx) if idx in out_list else 0
            in_slot = in_list.index(idx) if idx in in_list else 0

            pts, lbl_pt, ctype = (
                self._route_er_edge_orthogonal(
                    sp,
                    tp,
                    idx,
                    all_boxes,
                    out_slot=out_slot,
                    out_total=len(out_list),
                    in_slot=in_slot,
                    in_total=len(in_list),
                )
                if is_er
                else self._route_edge_smart(
                    sp,
                    tp,
                    idx,
                    e,
                    all_boxes,
                    out_slot=out_slot,
                    out_total=len(out_list),
                    in_slot=in_slot,
                    in_total=len(in_list),
                )
            )
            pos_edges.append(PositionedEdge(edge=e, points=pts, label_pos=lbl_pt, curve_type=ctype))

        # Global label collision resolution across all nodes, markers, lines, and labels
        node_rects = [pn.to_rect(pad=4.0) for pn in positioned.values()]
        resolve_edge_labels(pos_edges, node_rects, is_crows_foot=is_crows_foot, min_top_y=72.0)

        layout = DiagramLayout(
            title=title,
            diagram_type=diagram_type,
            direction=direction,
            width=total_w,
            height=total_h,
            nodes=positioned,
            edges=pos_edges,
            is_sequence=False,
            is_er=is_er,
            er_notation=er_notation,
        )
        normalize_layout_bounds(layout, is_crows_foot=is_crows_foot, min_margin_x=96.0, min_top_y=88.0)
        return layout

    @staticmethod
    def _branch_sort_key(node: DiagramNode, edges: list[DiagramEdge]) -> tuple[int, str]:
        for e in edges:
            if e.target == node.id:
                btype = (e.metadata or {}).get("branch_type", "")
                if btype == "pass":
                    return (0, node.id)
                if btype == "fail":
                    return (2, node.id)
        return (1, node.id)

    @staticmethod
    def _edge_display_text(edge: DiagramEdge, is_crows_foot: bool) -> str:
        meta = edge.metadata or {}
        if is_crows_foot and meta.get("relationship_name"):
            return f"{meta.get('cardinality', '1:N')} {meta['relationship_name']}"
        return edge.label or ""

    @staticmethod
    def _extract_er_rows(node: DiagramNode) -> list[dict[str, object]]:
        """Normalize structured ER attributes from metadata or string list."""
        meta_list = (node.metadata or {}).get("attributes_meta")
        rows: list[dict[str, object]] = []
        if meta_list:
            for item in meta_list:
                kind = str(item.get("kind") or "normal").lower()
                is_pk = kind in {"pk", "pk/fk", "pk_fk"} or bool(item.get("is_pk"))
                is_fk = kind in {"fk", "pk/fk", "pk_fk"} or bool(item.get("is_fk"))
                badges: list[str] = []
                if is_pk and is_fk:
                    badges.append("PK/FK")
                elif is_pk:
                    badges.append("PK")
                elif is_fk:
                    badges.append("FK")
                if item.get("unique") or kind == "unique":
                    badges.append("UQ")
                rows.append(
                    {
                        "badges": badges,
                        "name": str(item.get("name") or "attr"),
                        "data_type": str(item.get("data_type") or ""),
                        "nullable": bool(item.get("nullable", False)),
                        "kind": kind,
                        "description": str(item.get("description") or ""),
                    }
                )
            return rows

        for raw in node.attributes:
            txt = raw.strip()
            upper = txt.upper()
            badges = []
            rest = txt
            if upper.startswith("PK/FK ") or upper.startswith("PK,FK "):
                badges.append("PK/FK")
                rest = txt[6:].strip()
                kind = "pk/fk"
            elif upper.startswith("PK "):
                badges.append("PK")
                rest = txt[3:].strip()
                kind = "pk"
            elif upper.startswith("FK "):
                badges.append("FK")
                rest = txt[3:].strip()
                kind = "fk"
            elif upper.startswith("UQ "):
                badges.append("UQ")
                rest = txt[3:].strip()
                kind = "unique"
            else:
                kind = "normal"

            nullable = False
            if rest.endswith("?"):
                nullable = True
                rest = rest[:-1].strip()
            if ":" in rest:
                name_part, dtype_part = rest.split(":", 1)
                name_str, dtype_str = name_part.strip(), dtype_part.strip()
            else:
                name_str, dtype_str = rest, ""
            rows.append(
                {
                    "badges": badges,
                    "name": name_str,
                    "data_type": dtype_str,
                    "nullable": nullable,
                    "kind": kind,
                    "description": "",
                }
            )
        return rows

    @classmethod
    def _measure_node(cls, node: DiagramNode) -> tuple[float, float]:
        lines = wrap_label(node.label, max_chars=22)
        max_line = max((len(l) for l in lines), default=6)
        if node.shape in {"er_entity", "class_box"}:
            if node.shape == "er_entity":
                rows = cls._extract_er_rows(node)
                row_widths = []
                for r in rows:
                    badge_len = sum(len(b) + 2 for b in r["badges"])
                    dtype_len = len(r["data_type"]) + (2 if r["data_type"] else 0)
                    null_len = 5 if r["nullable"] else 0
                    row_widths.append(badge_len + len(r["name"]) + dtype_len + null_len)
                content_chars = max(max_line + 4, max(row_widths, default=12))
                w = max(228.0, min(380.0, content_chars * 7.6 + 46.0))
                h = 38.0 + max(1, len(rows)) * 22.0 + 14.0
                return w, h
            attr_max = max((len(a) for a in node.attributes), default=10)
            meth_max = max((len(m) for m in node.methods[:4]), default=0)
            w = max(214.0, min(320.0, max(max_line, attr_max, meth_max) * 7.8 + 44.0))
            rows_cnt = len(node.attributes) + len(node.methods[:4])
            h = 48.0 + max(1, rows_cnt) * 20.0 + (14.0 if node.methods else 10.0)
            return w, h
        if node.shape == "diamond" or node.role == "decision":
            w = max(194.0, min(260.0, max_line * 8.6 + 68.0))
            h = max(98.0, len(lines) * 21.0 + 50.0)
            return w, h
        if node.shape == "cylinder" or node.role == "data":
            w = max(176.0, min(250.0, max_line * 8.2 + 42.0))
            h = max(78.0, len(lines) * 19.0 + 44.0)
            return w, h
        w = max(172.0, min(260.0, max_line * 8.2 + 42.0))
        h = max(62.0, len(lines) * 20.0 + 32.0)
        return w, h

    @staticmethod
    def _closest_box_anchors(sp: PositionedNode, tp: PositionedNode) -> tuple[tuple[float, float], tuple[float, float]]:
        dx = tp.cx - sp.cx
        dy = tp.cy - sp.cy
        if abs(dx) >= abs(dy):
            if dx >= 0:
                return (sp.x + sp.w, sp.cy), (tp.x, tp.cy)
            return (sp.x, sp.cy), (tp.x + tp.w, tp.cy)
        if dy >= 0:
            return (sp.cx, sp.y + sp.h), (tp.cx, tp.y)
        return (sp.cx, sp.y), (tp.cx, tp.y + tp.h)

    @staticmethod
    def _segment_hits_box(p0: tuple[float, float], p1: tuple[float, float], box: PositionedNode, pad: float = 12.0) -> bool:
        min_x, max_x = min(p0[0], p1[0]), max(p0[0], p1[0])
        min_y, max_y = min(p0[1], p1[1]), max(p0[1], p1[1])
        bx0, by0 = box.x - pad, box.y - pad
        bx1, by1 = box.x + box.w + pad, box.y + box.h + pad
        if max_x < bx0 or min_x > bx1 or max_y < by0 or min_y > by1:
            return False
        for step in range(1, 12):
            t = step / 12.0
            sx = p0[0] + (p1[0] - p0[0]) * t
            sy = p0[1] + (p1[1] - p0[1]) * t
            if bx0 <= sx <= bx1 and by0 <= sy <= by1:
                return True
        return False

    def _route_er_edge_orthogonal(
        self,
        sp: PositionedNode,
        tp: PositionedNode,
        edge_idx: int,
        all_boxes: list[PositionedNode],
        *,
        out_slot: int = 0,
        out_total: int = 1,
        in_slot: int = 0,
        in_total: int = 1,
    ) -> tuple[list[tuple[float, float]], tuple[float, float], str]:
        """Shortest obstacle-avoiding orthogonal ER route with perpendicular 34px endpoint stubs."""
        obstacles = [b for b in all_boxes if b.node.id not in {sp.node.id, tp.node.id}]

        def path_clear(pts: list[tuple[float, float]]) -> bool:
            for i in range(len(pts) - 1):
                for obs in obstacles:
                    if self._segment_hits_box(pts[i], pts[i + 1], obs, pad=14.0):
                        return False
            return True

        out_off = (out_slot - (out_total - 1) / 2.0) * 28.0
        in_off = (in_slot - (in_total - 1) / 2.0) * 28.0

        # Horizontal dominant (entity columns left <-> right)
        if tp.x >= sp.x + sp.w - 12.0 or sp.x >= tp.x + tp.w - 12.0:
            left_to_right = tp.x >= sp.x + sp.w - 12.0
            sx = (sp.x + sp.w) if left_to_right else sp.x
            tx = tp.x if left_to_right else (tp.x + tp.w)
            sy = max(sp.y + 28.0, min(sp.y + sp.h - 28.0, sp.cy + out_off))
            ty = max(tp.y + 28.0, min(tp.y + tp.h - 28.0, tp.cy + in_off))

            if abs(sy - ty) <= 10.0:
                # Snap nearly aligned ports into a crisp straight horizontal line
                shared_y = max(
                    max(sp.y + 28.0, tp.y + 28.0),
                    min(min(sp.y + sp.h - 28.0, tp.y + tp.h - 28.0), (sy + ty) / 2.0),
                )
                straight = [(sx, shared_y), (tx, shared_y)]
                if path_clear(straight):
                    return straight, ((sx + tx) / 2.0, shared_y - 20.0), "straight"

            sign = 1.0 if left_to_right else -1.0
            min_stub = 34.0
            span_x = abs(tx - sx)
            if span_x >= min_stub * 2.0:
                slot_shift = (out_slot - (out_total - 1) / 2.0) * 18.0
                for frac in (0.5, 0.36, 0.64, 0.25, 0.75):
                    mid_x = sx + sign * (span_x * frac) + slot_shift
                    mid_x = (
                        max(sx + min_stub, min(tx - min_stub, mid_x))
                        if left_to_right
                        else min(sx - min_stub, max(tx + min_stub, mid_x))
                    )
                    cand = [(sx, sy), (mid_x, sy), (mid_x, ty), (tx, ty)]
                    if path_clear(cand):
                        return cand, (mid_x, (sy + ty) / 2.0), "orthogonal"

            # Route cleanly around blocking entities via top or bottom corridor
            all_obs_y0 = min((b.y for b in obstacles), default=min(sp.y, tp.y))
            all_obs_y1 = max((b.y + b.h for b in obstacles), default=max(sp.y + sp.h, tp.y + tp.h))
            top_lane = min(sp.y, tp.y, all_obs_y0) - 34.0 - (edge_idx % 3) * 18.0
            bot_lane = max(sp.y + sp.h, tp.y + tp.h, all_obs_y1) + 34.0 + (edge_idx % 3) * 18.0
            lane_y = top_lane if (abs((sy + ty) / 2.0 - top_lane) <= abs((sy + ty) / 2.0 - bot_lane)) else bot_lane
            stub_sx = sx + sign * 36.0
            stub_tx = tx - sign * 36.0
            pts = [(sx, sy), (stub_sx, sy), (stub_sx, lane_y), (stub_tx, lane_y), (stub_tx, ty), (tx, ty)]
            return pts, ((stub_sx + stub_tx) / 2.0, lane_y - 20.0), "orthogonal"

        # Vertical dominant (entities stacked top <-> bottom in same column or wrapped rows)
        top_to_bot = tp.cy >= sp.cy
        sy = (sp.y + sp.h) if top_to_bot else sp.y
        ty = tp.y if top_to_bot else (tp.y + tp.h)
        sx = max(sp.x + 30.0, min(sp.x + sp.w - 30.0, sp.cx + out_off))
        tx = max(tp.x + 30.0, min(tp.x + tp.w - 30.0, tp.cx + in_off))

        if abs(sx - tx) <= 10.0:
            shared_x = max(
                max(sp.x + 30.0, tp.x + 30.0),
                min(min(sp.x + sp.w - 30.0, tp.x + tp.w - 30.0), (sx + tx) / 2.0),
            )
            straight = [(shared_x, sy), (shared_x, ty)]
            if path_clear(straight):
                return straight, (shared_x + 28.0, (sy + ty) / 2.0), "straight"

        sign_y = 1.0 if top_to_bot else -1.0
        span_y = abs(ty - sy)
        if span_y >= 64.0:
            for frac in (0.5, 0.36, 0.64):
                mid_y = sy + sign_y * (span_y * frac)
                cand = [(sx, sy), (sx, mid_y), (tx, mid_y), (tx, ty)]
                if path_clear(cand):
                    return cand, ((sx + tx) / 2.0, mid_y - 20.0), "orthogonal"

        side_x = max(sp.x + sp.w, tp.x + sp.w, max((b.x + b.w for b in obstacles), default=0.0)) + 44.0 + (edge_idx % 3) * 18.0
        stub_sy = sy + sign_y * 34.0
        stub_ty = ty - sign_y * 34.0
        pts = [(sx, sy), (sx, stub_sy), (side_x, stub_sy), (side_x, stub_ty), (tx, stub_ty), (tx, ty)]
        return pts, (side_x + 24.0, (stub_sy + stub_ty) / 2.0), "orthogonal"

    def _route_edge_smart(
        self,
        sp: PositionedNode,
        tp: PositionedNode,
        edge_idx: int,
        edge: DiagramEdge,
        all_boxes: list[PositionedNode],
        *,
        out_slot: int = 0,
        out_total: int = 1,
        in_slot: int = 0,
        in_total: int = 1,
    ) -> tuple[list[tuple[float, float]], tuple[float, float], str]:
        dx = tp.cx - sp.cx
        dy = tp.cy - sp.cy
        btype = (edge.metadata or {}).get("branch_type", "")
        is_feedback = btype == "feedback" or (edge.style == "dashed" and dy < -20.0)

        # Port spread offsets so multi-edge attachments never stack on top of each other
        out_spread = (out_slot - (out_total - 1) / 2.0) * 26.0
        in_spread = (in_slot - (in_total - 1) / 2.0) * 26.0

        # Explicit feedback loop routed cleanly outside node bounding corridor
        if is_feedback:
            max_bot = max(b.y + b.h for b in all_boxes)
            drop = max(sp.y + sp.h, tp.y + tp.h, max_bot) + 48.0 + (edge_idx % 3) * 22.0
            p0_bot = (sp.cx, sp.y + sp.h)
            p1_bot = (sp.cx, drop)
            p2_bot = (tp.cx, drop)
            p3_bot = (tp.cx, tp.y + tp.h)
            hits_row = any(
                b.node.id not in {sp.node.id, tp.node.id}
                and (self._segment_hits_box(p0_bot, p1_bot, b) or self._segment_hits_box(p2_bot, p3_bot, b))
                for b in all_boxes
            )
            if abs(dx) >= abs(dy) and dx < 0 and not hits_row:
                return [p0_bot, p1_bot, p2_bot, p3_bot], ((p1_bot[0] + p2_bot[0]) / 2.0, drop - 18.0), "feedback"
            p0 = (sp.x + sp.w, sp.cy)
            p3 = (tp.x + tp.w, tp.cy)
            max_right = max(b.x + b.w for b in all_boxes)
            side_x = max(sp.x + sp.w, tp.x + tp.w, max_right) + 64.0 + (edge_idx % 3) * 24.0
            p1 = (side_x, sp.cy)
            p2 = (side_x, tp.cy)
            return [p0, p1, p2, p3], (side_x + 28.0, (sp.cy + tp.cy) / 2.0), "feedback"

        if abs(dx) >= abs(dy) and (dx >= 0 or dy <= 30.0):
            if dx >= 0:
                sy = max(sp.y + 18.0, min(sp.y + sp.h - 18.0, sp.cy + out_spread))
                ty = max(tp.y + 18.0, min(tp.y + tp.h - 18.0, tp.cy + in_spread))
                p0 = (sp.x + sp.w, sy)
                p1 = (tp.x, ty)
                obstacles = [
                    b for b in all_boxes
                    if b.node.id not in {sp.node.id, tp.node.id} and self._segment_hits_box(p0, p1, b)
                ]
                if obstacles:
                    lane_y = min(b.y for b in obstacles) - 34.0 - (edge_idx % 3) * 20.0
                    mid_x1 = p0[0] + 28.0
                    mid_x2 = p1[0] - 28.0
                    return (
                        [p0, (mid_x1, lane_y), (mid_x2, lane_y), p1],
                        ((mid_x1 + mid_x2) / 2.0, lane_y - 18.0),
                        "orthogonal",
                    )
                if abs(p0[1] - p1[1]) > 14.0:
                    mid_x = (p0[0] + p1[0]) / 2.0 + (out_slot - (out_total - 1) / 2.0) * 16.0
                    return (
                        [p0, (mid_x, p0[1]), (mid_x, p1[1]), p1],
                        (mid_x, (p0[1] + p1[1]) / 2.0 - 16.0),
                        "orthogonal",
                    )
                return [p0, p1], ((p0[0] + p1[0]) / 2.0, (p0[1] + p1[1]) / 2.0 - 20.0), "straight"

            # Right-to-left non-feedback loop
            p0 = (sp.cx, sp.y + sp.h)
            p3 = (tp.cx, tp.y + tp.h)
            drop = max(sp.y + sp.h, tp.y + tp.h) + 42.0 + (edge_idx % 3) * 18.0
            p1 = (sp.cx, drop)
            p2 = (tp.cx, drop)
            return [p0, p1, p2, p3], ((p1[0] + p2[0]) / 2.0, drop - 16.0), "orthogonal"

        # Vertical dominant routing (handles TD decision branch fan-out cleanly!)
        if dy >= 0:
            # For diamond decision nodes fanning out left/right, attach to side flanks!
            if (sp.node.shape == "diamond" or sp.node.role == "decision") and out_total >= 2 and abs(dx) > 40.0:
                if dx < 0:
                    p0 = (sp.x, sp.cy)
                    p1 = (tp.cx, tp.y)
                    return (
                        [p0, (p1[0], p0[1]), p1],
                        ((p0[0] + p1[0]) / 2.0, p0[1] - 20.0),
                        "orthogonal",
                    )
                p0 = (sp.x + sp.w, sp.cy)
                p1 = (tp.cx, tp.y)
                return (
                    [p0, (p1[0], p0[1]), p1],
                    ((p0[0] + p1[0]) / 2.0, p0[1] - 20.0),
                    "orthogonal",
                )

            sx = max(sp.x + 20.0, min(sp.x + sp.w - 20.0, sp.cx + out_spread))
            tx = max(tp.x + 20.0, min(tp.x + tp.w - 20.0, tp.cx + in_spread))
            p0 = (sx, sp.y + sp.h)
            p1 = (tx, tp.y)
            obstacles = [
                b for b in all_boxes
                if b.node.id not in {sp.node.id, tp.node.id} and self._segment_hits_box(p0, p1, b)
            ]
            if obstacles:
                lane_x = max(b.x + b.w for b in obstacles) + 38.0 + (edge_idx % 3) * 20.0
                return (
                    [p0, (lane_x, p0[1] + 22.0), (lane_x, p1[1] - 22.0), p1],
                    (lane_x + 22.0, (p0[1] + p1[1]) / 2.0),
                    "orthogonal",
                )
            if abs(p0[0] - p1[0]) > 20.0:
                mid_y = (p0[1] + p1[1]) / 2.0 + (out_slot - (out_total - 1) / 2.0) * 18.0
                return (
                    [p0, (p0[0], mid_y), (p1[0], mid_y), p1],
                    ((p0[0] + p1[0]) / 2.0, mid_y - 18.0),
                    "orthogonal",
                )
            return [p0, p1], ((p0[0] + p1[0]) / 2.0 + 28.0, (p0[1] + p1[1]) / 2.0), "straight"

        p0 = (sp.x + sp.w, sp.cy)
        p3 = (tp.x + tp.w, tp.cy)
        side_x = max(sp.x + sp.w, tp.x + tp.w) + 48.0 + (edge_idx % 3) * 18.0
        p1 = (side_x, sp.cy)
        p2 = (side_x, tp.cy)
        return [p0, p1, p2, p3], (side_x + 24.0, (sp.cy + tp.cy) / 2.0), "orthogonal"

    # ------------------------------------------------------------------
    # Publication-Ready Vector SVG Renderer
    # ------------------------------------------------------------------
    def render_svg(
        self,
        layout: DiagramLayout,
        theme_name: str = "Academic Slate",
        transparent: bool = False,
        *,
        er_notation: str = "crows_foot",
        visualization_mode: str = "exploration",
    ) -> str:
        """Render the computed layout into a crisp, self-contained vector SVG."""
        resolved_theme_name = (
            "Academic Slate"
            if (visualization_mode == "academic" and theme_name == "Midnight Research")
            else theme_name
        )
        theme = THEMES.get(resolved_theme_name, THEMES["Academic Slate"])
        effective_er = layout.er_notation if layout.is_er else er_notation

        w = int(math.ceil(layout.width))
        h = int(math.ceil(layout.height))
        bg_rect = (
            ""
            if transparent
            else f'<rect x="0" y="0" width="{w}" height="{h}" rx="12" fill="{theme["bg"]}" />'
        )

        parts: list[str] = [
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" font-family="Inter, Segoe UI, Arial, sans-serif">',
            "<defs>",
            self._svg_markers(theme),
            '  <filter id="cardShadow" x="-10%" y="-10%" width="120%" height="125%">',
            '    <feDropShadow dx="0" dy="2" stdDeviation="2.5" flood-color="#0F172A" flood-opacity="0.07"/>',
            "  </filter>",
            "</defs>",
            bg_rect,
            f'<text x="28" y="34" font-size="16.5" font-weight="700" fill="{theme["text"]}">{html.escape(layout.title)}</text>',
            f'<text x="28" y="53" font-size="11.5" font-weight="500" fill="{theme["muted_text"]}">{html.escape(self._subtitle_text(layout, effective_er, visualization_mode))}</text>',
        ]

        if layout.is_sequence:
            for pn in layout.nodes.values():
                parts.append(
                    f'<line x1="{pn.cx:.1f}" y1="{pn.y + pn.h:.1f}" x2="{pn.cx:.1f}" y2="{layout.lifeline_bottom:.1f}" '
                    f'stroke="{theme["border"]}" stroke-width="2" stroke-dasharray="6 5" />'
                )

        if layout.is_er and effective_er == "chen":
            parts.extend(self._render_chen_er_svg(layout, theme))
            parts.append("</svg>")
            return "\n".join(p for p in parts if p)

        # Render connector lines first, then nodes, then edge labels on top so labels are never occluded
        line_svg: list[str] = []
        label_svg: list[str] = []
        is_crows_foot = layout.is_er and effective_er == "crows_foot"
        for edge_idx, pe in enumerate(layout.edges):
            l_items, t_items = self._render_svg_edge_split(pe, theme, is_crows_foot, edge_idx=edge_idx)
            line_svg.extend(l_items)
            label_svg.extend(t_items)

        if not layout.is_sequence:
            parts.extend(line_svg)

        for pn in layout.nodes.values():
            if layout.is_cnn:
                parts.append(self._render_cnn_svg_node(pn, theme))
            else:
                parts.append(self._render_svg_node(pn, theme))

        if layout.is_sequence:
            parts.extend(line_svg)

        parts.extend(label_svg)
        parts.append("</svg>")
        return "\n".join(p for p in parts if p)

    @staticmethod
    def _subtitle_text(layout: DiagramLayout, er_notation: str, visualization_mode: str) -> str:
        mode_tag = "Academic Vector" if visualization_mode == "academic" else "Exploration"
        if layout.is_er:
            not_lbl = "Chen ER Notation" if er_notation == "chen" else "Crow's Foot Notation"
            return f"{layout.diagram_type} · {not_lbl} · {mode_tag}"
        if layout.is_cnn:
            return f"{layout.diagram_type} · Computed Tensor Shapes · {mode_tag}"
        return f"{layout.diagram_type} · {mode_tag}"

    @staticmethod
    def _svg_markers(theme: dict[str, str]) -> str:
        colors = {
            "arrow": theme["edge"],
            "arrow-pass": "#059669",
            "arrow-fail": "#DC2626",
            "arrow-feedback": "#4F46E5",
            "arrow-skip": theme["accent"],
        }
        markers = []
        for mid, col in colors.items():
            markers.append(
                f'  <marker id="{mid}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
                f'<path d="M 0 1.2 L 9 5 L 0 8.8 z" fill="{col}" /></marker>'
            )
        return "\n".join(markers)

    def _render_svg_edge_split(
        self, pe: PositionedEdge, theme: dict[str, str], is_crows_foot: bool, *, edge_idx: int = 0
    ) -> tuple[list[str], list[str]]:
        if len(pe.points) < 2:
            return [], []
        lines_out: list[str] = []
        labels_out: list[str] = []
        meta = pe.edge.metadata or {}
        btype = meta.get("branch_type", "")
        is_skip = meta.get("connection_type") == "skip" or pe.curve_type == "skip"

        if btype == "pass":
            stroke_col, marker_id = "#059669", "arrow-pass"
        elif btype == "fail":
            stroke_col, marker_id = "#DC2626", "arrow-fail"
        elif btype == "feedback":
            stroke_col, marker_id = "#4F46E5", "arrow-feedback"
        elif is_skip:
            stroke_col, marker_id = theme["accent"], "arrow-skip"
        else:
            stroke_col, marker_id = theme["edge"], "arrow"

        dash = ' stroke-dasharray="6 4"' if (pe.edge.style == "dashed" or is_skip or btype in {"fail", "feedback"}) else ""

        if is_crows_foot:
            marker_end_attr = ""
            marker_start_attr = ""
        else:
            marker_end_attr = f' marker-end="url(#{marker_id})"'
            marker_start_attr = f' marker-start="url(#{marker_id})"' if pe.edge.style == "bidirectional" else ""

        er_edge_open = f'<g data-er-edge="{edge_idx}" style="cursor:pointer">' if is_crows_foot else ""
        er_edge_close = "</g>" if is_crows_foot else ""
        if er_edge_open:
            lines_out.append(er_edge_open)

        if len(pe.points) == 2:
            (x0, y0), (x1, y1) = pe.points
            if is_crows_foot:
                lines_out.append(
                    f'<line x1="{x0:.1f}" y1="{y0:.1f}" x2="{x1:.1f}" y2="{y1:.1f}" '
                    f'stroke="transparent" stroke-width="14" />'
                )
            lines_out.append(
                f'<line x1="{x0:.1f}" y1="{y0:.1f}" x2="{x1:.1f}" y2="{y1:.1f}" '
                f'stroke="{stroke_col}" stroke-width="2.0"{dash}{marker_start_attr}{marker_end_attr} />'
            )
        elif pe.curve_type == "skip" and len(pe.points) == 4:
            p0, p1, p2, p3 = pe.points
            lines_out.append(
                f'<path d="M {p0[0]:.1f} {p0[1]:.1f} C {p1[0]:.1f} {p1[1]:.1f}, {p2[0]:.1f} {p2[1]:.1f}, {p3[0]:.1f} {p3[1]:.1f}" '
                f'fill="none" stroke="{stroke_col}" stroke-width="2.1"{dash}{marker_end_attr} />'
            )
        else:
            pts_str = " ".join(f"{px:.1f},{py:.1f}" for px, py in pe.points)
            if is_crows_foot:
                lines_out.append(
                    f'<polyline points="{pts_str}" fill="none" stroke="transparent" stroke-width="14" stroke-linejoin="round" />'
                )
            lines_out.append(
                f'<polyline points="{pts_str}" fill="none" stroke="{stroke_col}" stroke-width="2.0" '
                f'stroke-linejoin="round"{dash}{marker_start_attr}{marker_end_attr} />'
            )

        if is_crows_foot:
            lines_out.extend(self._render_crows_foot_markers(pe, stroke_col, theme["bg"]))
            lines_out.append(er_edge_close)

        lbl_text = self._edge_display_text(pe.edge, is_crows_foot)
        if lbl_text:
            lx, ly = pe.label_pos
            lbl = html.escape(lbl_text)
            font_sz = 11.5 if is_crows_foot else 11.0
            rect = measure_label_rect(lbl_text, lx, ly, font_size=font_sz)
            pill_stroke = stroke_col if btype in {"pass", "fail", "feedback"} or is_skip else theme["border"]
            lbl_color = stroke_col if btype in {"pass", "fail", "feedback"} or is_skip else theme["text"]
            if is_crows_foot:
                labels_out.append(f'<g data-er-edge="{edge_idx}" style="cursor:pointer">')
            labels_out.append(
                f'<rect x="{rect.x0:.1f}" y="{rect.y0:.1f}" width="{rect.w:.1f}" height="{rect.h:.1f}" rx="6" '
                f'fill="{theme["edge_label_bg"]}" fill-opacity="0.98" stroke="{pill_stroke}" stroke-width="1.2" />'
            )
            labels_out.append(
                f'<text x="{lx:.1f}" y="{ly + 4:.1f}" font-size="{font_sz:.1f}" font-weight="600" text-anchor="middle" '
                f'fill="{lbl_color}">{lbl}</text>'
            )
            if is_crows_foot:
                labels_out.append("</g>")
        return lines_out, labels_out

    @staticmethod
    def _parse_crows_foot_endpoint(spec: str | None, fallback_many: bool, fallback_opt: bool) -> tuple[bool, bool]:
        """Parse explicit endpoint spec ('||', 'O|', '|<', 'O<', '1', '0..1', '1..N', '0..N')."""
        if not spec:
            return fallback_many, fallback_opt
        s = spec.strip().upper()
        if s in {"O<", "0..N", "0..M", "0..*", "ZERO_OR_MANY"}:
            return True, True
        if s in {"|<", "1..N", "1..M", "1..*", "ONE_OR_MANY", "M", "N"}:
            return True, False
        if s in {"O|", "0..1", "ZERO_OR_ONE"}:
            return False, True
        if s in {"||", "1", "1..1", "EXACTLY_ONE"}:
            return False, False
        return fallback_many, fallback_opt

    @classmethod
    def _render_crows_foot_markers(cls, pe: PositionedEdge, color: str, bg_fill: str) -> list[str]:
        """Draw conventional Crow's Foot cardinality & optionality symbols (||, O|, |<, O<)."""
        if len(pe.points) < 2:
            return []
        meta = pe.edge.metadata or {}
        card = str(meta.get("cardinality") or "1:N").upper()
        src_part = str(meta.get("source_participation") or "mandatory").lower()
        dst_part = str(meta.get("target_participation") or "optional").lower()

        src_many, src_opt = cls._parse_crows_foot_endpoint(
            meta.get("source_cardinality"),
            card.startswith("M") or card.startswith("N"),
            src_part == "optional",
        )
        dst_many, dst_opt = cls._parse_crows_foot_endpoint(
            meta.get("target_cardinality"),
            card.endswith("N") or card.endswith("M"),
            dst_part == "optional",
        )

        out: list[str] = []

        def draw_end(pt: tuple[float, float], toward: tuple[float, float], many: bool, optional: bool) -> None:
            dx = toward[0] - pt[0]
            dy = toward[1] - pt[1]
            dist = math.hypot(dx, dy) or 1.0
            ux, uy = dx / dist, dy / dist
            px, py = -uy, ux

            if many:
                # 3-prong crow's foot fanning from base (13px) onto entity boundary (1.5px, +-7.5px)
                base = (pt[0] + ux * 13.0, pt[1] + uy * 13.0)
                tip_off = 1.5
                out.append(
                    f'<line x1="{base[0]:.1f}" y1="{base[1]:.1f}" '
                    f'x2="{pt[0] + ux * tip_off + px * 7.5:.1f}" y2="{pt[1] + uy * tip_off + py * 7.5:.1f}" '
                    f'stroke="{color}" stroke-width="2.0" stroke-linecap="round" />'
                )
                out.append(
                    f'<line x1="{base[0]:.1f}" y1="{base[1]:.1f}" '
                    f'x2="{pt[0] + ux * tip_off - px * 7.5:.1f}" y2="{pt[1] + uy * tip_off - py * 7.5:.1f}" '
                    f'stroke="{color}" stroke-width="2.0" stroke-linecap="round" />'
                )
            else:
                # Inner cardinality bar for One (8px from entity boundary)
                b1 = (pt[0] + ux * 8.0, pt[1] + uy * 8.0)
                out.append(
                    f'<line x1="{b1[0] + px * 7.5:.1f}" y1="{b1[1] + py * 7.5:.1f}" '
                    f'x2="{b1[0] - px * 7.5:.1f}" y2="{b1[1] - py * 7.5:.1f}" '
                    f'stroke="{color}" stroke-width="2.0" stroke-linecap="round" />'
                )

            if optional:
                # Outer zero/optional ring (O) at 19.5px (many) or 18px (one)
                oc_dist = 19.5 if many else 18.0
                oc = (pt[0] + ux * oc_dist, pt[1] + uy * oc_dist)
                out.append(f'<circle cx="{oc[0]:.1f}" cy="{oc[1]:.1f}" r="4.5" fill="{bg_fill}" stroke="{color}" stroke-width="1.9" />')
            else:
                # Outer mandatory bar (|) at 17px (many) or 14.5px (one)
                b2_dist = 17.0 if many else 14.5
                b2 = (pt[0] + ux * b2_dist, pt[1] + uy * b2_dist)
                out.append(
                    f'<line x1="{b2[0] + px * 7.5:.1f}" y1="{b2[1] + py * 7.5:.1f}" '
                    f'x2="{b2[0] - px * 7.5:.1f}" y2="{b2[1] - py * 7.5:.1f}" '
                    f'stroke="{color}" stroke-width="2.0" stroke-linecap="round" />'
                )

        draw_end(pe.points[0], pe.points[1], src_many, src_opt)
        draw_end(pe.points[-1], pe.points[-2], dst_many, dst_opt)
        return out

    # ------------------------------------------------------------------
    # Chen ER Notation Vector Renderer
    # ------------------------------------------------------------------
    def _render_chen_er_svg(self, layout: DiagramLayout, theme: dict[str, str]) -> list[str]:
        out: list[str] = []
        fill_ent, stroke_ent = theme["data_fill"], theme["data_stroke"]

        for pe in layout.edges:
            if len(pe.points) < 2:
                continue
            p0, p1 = pe.points[0], pe.points[-1]
            mx, my = pe.label_pos
            meta = pe.edge.metadata or {}
            rel_name = str(meta.get("relationship_name") or pe.edge.label or "relates")
            card = str(meta.get("cardinality") or "1:N")
            parts_c = card.split(":") if ":" in card else ["1", "N"]
            c_src, c_dst = parts_c[0].strip(), parts_c[1].strip()
            identifying = bool(meta.get("identifying", False))
            src_mand = str(meta.get("source_participation") or "mandatory") == "mandatory"
            dst_mand = str(meta.get("target_participation") or "optional") == "mandatory"

            for pt_a, pt_b, mand in ((p0, (mx, my), src_mand), ((mx, my), p1, dst_mand)):
                if mand:
                    out.append(f'<line x1="{pt_a[0]:.1f}" y1="{pt_a[1]:.1f}" x2="{pt_b[0]:.1f}" y2="{pt_b[1]:.1f}" stroke="{theme["edge"]}" stroke-width="4.5" />')
                    out.append(f'<line x1="{pt_a[0]:.1f}" y1="{pt_a[1]:.1f}" x2="{pt_b[0]:.1f}" y2="{pt_b[1]:.1f}" stroke="{theme["bg"]}" stroke-width="1.6" />')
                else:
                    out.append(f'<line x1="{pt_a[0]:.1f}" y1="{pt_a[1]:.1f}" x2="{pt_b[0]:.1f}" y2="{pt_b[1]:.1f}" stroke="{theme["edge"]}" stroke-width="1.8" />')

            arm1 = (p0[0] * 0.65 + mx * 0.35, p0[1] * 0.65 + my * 0.35 - 10.0)
            arm2 = (p1[0] * 0.65 + mx * 0.35, p1[1] * 0.65 + my * 0.35 - 10.0)
            out.append(f'<text x="{arm1[0]:.1f}" y="{arm1[1]:.1f}" font-size="11.5" font-weight="700" text-anchor="middle" fill="{theme["accent"]}">{html.escape(c_src)}</text>')
            out.append(f'<text x="{arm2[0]:.1f}" y="{arm2[1]:.1f}" font-size="11.5" font-weight="700" text-anchor="middle" fill="{theme["accent"]}">{html.escape(c_dst)}</text>')

            dw, dh = 56.0, 32.0
            d_pts = f"{mx:.1f},{my - dh:.1f} {mx + dw:.1f},{my:.1f} {mx:.1f},{my + dh:.1f} {mx - dw:.1f},{my:.1f}"
            out.append(f'<polygon points="{d_pts}" fill="{theme["decision_fill"]}" stroke="{theme["decision_stroke"]}" stroke-width="1.8" />')
            if identifying:
                dw2, dh2 = 48.0, 26.0
                d_pts2 = f"{mx:.1f},{my - dh2:.1f} {mx + dw2:.1f},{my:.1f} {mx:.1f},{my + dh2:.1f} {mx - dw2:.1f},{my:.1f}"
                out.append(f'<polygon points="{d_pts2}" fill="none" stroke="{theme["decision_stroke"]}" stroke-width="1.3" />')
            out.append(f'<text x="{mx:.1f}" y="{my + 4:.1f}" font-size="11.5" font-weight="700" text-anchor="middle" fill="{theme["text"]}">{html.escape(rel_name)}</text>')

        for pn in layout.nodes.values():
            n = pn.node
            meta = n.metadata or {}
            is_weak = bool(meta.get("weak", False) or n.node_type == "weak_entity")
            attrs_meta = meta.get("attributes_meta")
            if not attrs_meta:
                attrs_meta = self._parse_attributes_meta(n.attributes)

            angles_deg = [-145, -35, 145, 35, -90, 90]
            for a_idx, attr in enumerate(attrs_meta[:6]):
                ang = math.radians(angles_deg[a_idx % len(angles_deg)])
                rx_dist = 136.0
                ry_dist = 98.0
                ax = pn.cx + math.cos(ang) * rx_dist
                ay = pn.cy + math.sin(ang) * ry_dist
                out.append(f'<line x1="{pn.cx:.1f}" y1="{pn.cy:.1f}" x2="{ax:.1f}" y2="{ay:.1f}" stroke="{theme["border"]}" stroke-width="1.4" />')

                aname = str(attr.get("name", "attr"))
                kind = str(attr.get("kind", "normal")).lower()
                disp = f"{aname} (FK)" if kind == "fk" else aname
                erx = max(46.0, len(disp) * 3.9 + 15.0)
                ery = 17.5
                dash = ' stroke-dasharray="4 3"' if kind == "derived" else ""
                out.append(f'<ellipse cx="{ax:.1f}" cy="{ay:.1f}" rx="{erx:.1f}" ry="{ery:.1f}" fill="{theme["surface"]}" stroke="{stroke_ent}" stroke-width="1.5"{dash} />')
                if kind == "multivalued":
                    out.append(f'<ellipse cx="{ax:.1f}" cy="{ay:.1f}" rx="{erx - 4.5:.1f}" ry="{ery - 4.0:.1f}" fill="none" stroke="{stroke_ent}" stroke-width="1.1" />')
                underline = ' text-decoration="underline"' if kind == "pk" else ""
                weight = "700" if kind == "pk" else "500"
                style_it = ' font-style="italic"' if kind == "fk" else ""
                out.append(
                    f'<text x="{ax:.1f}" y="{ay + 4:.1f}" font-size="10.5" font-weight="{weight}"{underline}{style_it} text-anchor="middle" fill="{theme["text"]}">{html.escape(disp)}</text>'
                )

            out.append(
                f'<rect x="{pn.x:.1f}" y="{pn.y:.1f}" width="{pn.w:.1f}" height="{pn.h:.1f}" rx="3" '
                f'fill="{fill_ent}" stroke="{stroke_ent}" stroke-width="2.0" filter="url(#cardShadow)" />'
            )
            if is_weak:
                out.append(
                    f'<rect x="{pn.x + 5:.1f}" y="{pn.y + 5:.1f}" width="{pn.w - 10:.1f}" height="{pn.h - 10:.1f}" rx="2" '
                    f'fill="none" stroke="{stroke_ent}" stroke-width="1.4" />'
                )
            out.append(
                f'<text x="{pn.cx:.1f}" y="{pn.cy + 5:.1f}" font-size="13.5" font-weight="700" text-anchor="middle" fill="{theme["text"]}">{html.escape(n.label)}</text>'
            )

        return out

    @staticmethod
    def _parse_attributes_meta(attrs: list[str]) -> list[dict[str, str]]:
        parsed: list[dict[str, str]] = []
        for raw in attrs:
            parts = raw.strip().split()
            if parts and parts[0].upper() == "PK":
                parsed.append({"name": " ".join(parts[1:]) or "id", "kind": "pk"})
            elif parts and parts[0].upper() == "FK":
                parsed.append({"name": " ".join(parts[1:]) or "fk_id", "kind": "fk"})
            else:
                parsed.append({"name": raw.strip(), "kind": "normal"})
        return parsed

    # ------------------------------------------------------------------
    # CNN Layer Vector SVG Renderer (Feature Maps & Operations)
    # ------------------------------------------------------------------
    def _render_cnn_svg_node(self, pn: PositionedNode, theme: dict[str, str]) -> str:
        n = pn.node
        meta = n.metadata or {}
        ltype = str(meta.get("layer_type") or "conv2d").lower()
        out_str = str(meta.get("output_shape_str") or "")
        x, y, w, h = pn.x, pn.y, pn.w, pn.h

        if ltype in {"maxpool2d", "avgpool2d"}:
            fill, stroke = theme["decision_fill"], theme["decision_stroke"]
        elif ltype in {"input_image", "softmax"}:
            fill, stroke = theme["terminal_fill"], theme["terminal_stroke"]
        elif ltype in {"batchnorm", "relu"}:
            fill, stroke = theme["data_fill"], theme["data_stroke"]
        else:
            fill, stroke = theme["primary_fill"], theme["primary_stroke"]

        out: list[str] = ['<g filter="url(#cardShadow)">']

        if ltype in {"input_image", "conv2d", "resblock"}:
            for offset in (8.0, 4.0):
                out.append(
                    f'<rect x="{x + offset:.1f}" y="{y - offset:.1f}" width="{w:.1f}" height="{h:.1f}" rx="6" '
                    f'fill="{fill}" stroke="{stroke}" stroke-width="1.2" opacity="0.65" />'
                )

        if ltype in {"maxpool2d", "avgpool2d"}:
            pts = f"{x:.1f},{y:.1f} {x + w:.1f},{y + 10:.1f} {x + w:.1f},{y + h - 10:.1f} {x:.1f},{y + h:.1f}"
            out.append(f'<polygon points="{pts}" fill="{fill}" stroke="{stroke}" stroke-width="1.9" />')
        else:
            rx = 16.0 if ltype in {"input_image", "softmax"} else 7.0
            out.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{rx:.1f}" fill="{fill}" stroke="{stroke}" stroke-width="1.9" />')

        out.append(f'<text x="{pn.cx:.1f}" y="{pn.cy - 14:.1f}" font-size="12.5" font-weight="700" text-anchor="middle" fill="{theme["text"]}">{html.escape(n.label)}</text>')
        if out_str:
            out.append(f'<text x="{pn.cx:.1f}" y="{pn.cy + 7:.1f}" font-size="11.5" font-weight="700" text-anchor="middle" fill="{stroke}">{html.escape(out_str)}</text>')

        op_detail = self._cnn_op_detail(meta, ltype)
        if op_detail:
            out.append(f'<text x="{pn.cx:.1f}" y="{pn.cy + 25:.1f}" font-size="10" font-weight="500" text-anchor="middle" fill="{theme["muted_text"]}">{html.escape(op_detail)}</text>')

        out.append("</g>")
        return "\n".join(out)

    @staticmethod
    def _node_colors(node: DiagramNode, theme: dict[str, str]) -> tuple[str, str]:
        if node.role == "terminal":
            return theme["terminal_fill"], theme["terminal_stroke"]
        if node.role == "decision" or node.shape == "diamond":
            return theme["decision_fill"], theme["decision_stroke"]
        if node.role == "data" or node.shape in {"cylinder", "er_entity"}:
            return theme["data_fill"], theme["data_stroke"]
        if node.role in {"actor", "layer"}:
            return theme["primary_fill"], theme["primary_stroke"]
        return theme["node_fill"], theme["node_stroke"]

    def _render_svg_node(self, pn: PositionedNode, theme: dict[str, str]) -> str:
        n = pn.node
        fill, stroke = self._node_colors(n, theme)
        x, y, w, h = pn.x, pn.y, pn.w, pn.h
        out: list[str] = ['<g filter="url(#cardShadow)">']

        if n.shape in {"er_entity", "class_box"}:
            header_h = 38.0
            is_weak = bool((n.metadata or {}).get("weak", False) or n.node_type == "weak_entity")
            if n.shape == "er_entity":
                out = [f'<g filter="url(#cardShadow)" data-er-entity="{html.escape(n.id)}" style="cursor:pointer">']
            out.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="8" fill="{theme["bg"]}" stroke="{stroke}" stroke-width="2.0" />')
            if is_weak:
                out.append(f'<rect x="{x + 3.5:.1f}" y="{y + 3.5:.1f}" width="{w - 7:.1f}" height="{h - 7:.1f}" rx="5.5" fill="none" stroke="{stroke}" stroke-width="1.15" stroke-dasharray="4 2" />')
            # Top-rounded header band with flat bottom border
            r_top = 8.0
            header_path = (
                f"M {x:.1f} {y + r_top:.1f} "
                f"Q {x:.1f} {y:.1f} {x + r_top:.1f} {y:.1f} "
                f"L {x + w - r_top:.1f} {y:.1f} "
                f"Q {x + w:.1f} {y:.1f} {x + w:.1f} {y + r_top:.1f} "
                f"L {x + w:.1f} {y + header_h:.1f} "
                f"L {x:.1f} {y + header_h:.1f} Z"
            )
            out.append(f'<path d="{header_path}" fill="{fill}" stroke="{stroke}" stroke-width="1.6" />')
            out.append(f'<path d="{header_path}" fill="{stroke}" fill-opacity="0.10" />')
            out.append(f'<text x="{pn.cx:.1f}" y="{y + 24.0:.1f}" font-size="13.5" font-weight="700" text-anchor="middle" fill="{theme["text"]}">{html.escape(n.label)}</text>')

            if n.shape == "er_entity":
                rows = self._extract_er_rows(n)
                cy = y + header_h + 18.0
                for r_idx, row in enumerate(rows):
                    if r_idx > 0:
                        out.append(f'<line x1="{x + 8:.1f}" y1="{cy - 14:.1f}" x2="{x + w - 8:.1f}" y2="{cy - 14:.1f}" stroke="{theme["border"]}" stroke-opacity="0.35" stroke-width="0.7" />')
                    cur_x = x + 11.0
                    badges: list[str] = list(row["badges"])  # type: ignore[arg-type]
                    for badge in badges:
                        bw = max(24.0, len(badge) * 6.8 + 8.0)
                        if "PK" in badge:
                            b_fill, b_stroke, b_col = fill, stroke, stroke
                        elif badge == "FK":
                            b_fill, b_stroke, b_col = theme["surface"], theme["accent"], theme["accent"]
                        else:
                            b_fill, b_stroke, b_col = theme["surface"], theme["border"], theme["muted_text"]
                        out.append(f'<rect x="{cur_x:.1f}" y="{cy - 11:.1f}" width="{bw:.1f}" height="15" rx="3.5" fill="{b_fill}" stroke="{b_stroke}" stroke-width="1.0" />')
                        out.append(f'<text x="{cur_x + bw / 2.0:.1f}" y="{cy - 0.5:.1f}" font-size="9.5" font-weight="700" text-anchor="middle" fill="{b_col}">{html.escape(badge)}</text>')
                        cur_x += bw + 6.0

                    has_pk = any("PK" in b for b in badges)
                    has_fk = any("FK" in b for b in badges)
                    name_col = stroke if has_pk else (theme["accent"] if has_fk else theme["text"])
                    name_fw = "700" if has_pk else ("600" if has_fk else "500")
                    out.append(f'<text x="{cur_x:.1f}" y="{cy:.1f}" font-size="12" font-weight="{name_fw}" fill="{name_col}">{html.escape(str(row["name"]))}</text>')

                    right_parts = []
                    if row["data_type"]:
                        right_parts.append(str(row["data_type"]))
                    if row["nullable"]:
                        right_parts.append("NULL")
                    if right_parts:
                        r_txt = " · ".join(right_parts)
                        out.append(f'<text x="{x + w - 11:.1f}" y="{cy:.1f}" font-size="10.2" font-weight="500" text-anchor="end" fill="{theme["muted_text"]}">{html.escape(r_txt)}</text>')
                    cy += 22.0
            else:
                cy = y + header_h + 16.0
                for attr in n.attributes:
                    is_pk = attr.upper().startswith("PK ")
                    is_fk = attr.upper().startswith("FK ")
                    col = stroke if is_pk else (theme["accent"] if is_fk else theme["muted_text"])
                    fw = "700" if (is_pk or is_fk) else "500"
                    out.append(f'<text x="{x + 11:.1f}" y="{cy:.1f}" font-size="11.5" font-weight="{fw}" fill="{col}">{html.escape(attr)}</text>')
                    cy += 20.0
                if n.methods:
                    out.append(f'<line x1="{x:.1f}" y1="{cy - 10:.1f}" x2="{x + w:.1f}" y2="{cy - 10:.1f}" stroke="{theme["border"]}" stroke-width="1" />')
                    cy += 6.0
                    for meth in n.methods[:4]:
                        out.append(f'<text x="{x + 11:.1f}" y="{cy:.1f}" font-size="11.5" fill="{theme["text"]}">{html.escape(meth)}</text>')
                        cy += 20.0
        elif n.shape == "diamond" or n.role == "decision":
            pts = f"{pn.cx:.1f},{y:.1f} {x + w:.1f},{pn.cy:.1f} {pn.cx:.1f},{y + h:.1f} {x:.1f},{pn.cy:.1f}"
            out.append(f'<polygon points="{pts}" fill="{fill}" stroke="{stroke}" stroke-width="1.9" />')
            out.extend(self._svg_text_lines(n.label, pn.cx, pn.cy, theme["text"], max_chars=18))
        elif n.shape == "queue":
            # Horizontal queue / bus shape with subtle left/right channel dividers
            out.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="10" fill="{fill}" stroke="{stroke}" stroke-width="1.9" />')
            out.append(f'<line x1="{x + 14:.1f}" y1="{y + 6:.1f}" x2="{x + 14:.1f}" y2="{y + h - 6:.1f}" stroke="{stroke}" stroke-width="1.4" stroke-opacity="0.55" />')
            out.append(f'<line x1="{x + w - 14:.1f}" y1="{y + 6:.1f}" x2="{x + w - 14:.1f}" y2="{y + h - 6:.1f}" stroke="{stroke}" stroke-width="1.4" stroke-opacity="0.55" />')
            out.extend(self._svg_text_lines(n.label, pn.cx, pn.cy, theme["text"], max_chars=20))
        elif n.shape == "cylinder" or n.role == "data":
            ry = 9.0
            out.append(
                f'<path d="M {x:.1f} {y + ry:.1f} L {x:.1f} {y + h - ry:.1f} '
                f'A {w / 2:.1f} {ry:.1f} 0 0 0 {x + w:.1f} {y + h - ry:.1f} '
                f'L {x + w:.1f} {y + ry:.1f} Z" fill="{fill}" stroke="{stroke}" stroke-width="1.9" />'
            )
            out.append(f'<ellipse cx="{pn.cx:.1f}" cy="{y + ry:.1f}" rx="{w / 2:.1f}" ry="{ry:.1f}" fill="{fill}" stroke="{stroke}" stroke-width="1.9" />')
            out.extend(self._svg_text_lines(n.label, pn.cx, pn.cy + 3.0, theme["text"], max_chars=20))
        else:
            rx = min(h / 2.0, 22.0) if (n.shape == "round" or n.role == "terminal") else 8.0
            out.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{rx:.1f}" fill="{fill}" stroke="{stroke}" stroke-width="1.9" />')
            out.extend(self._svg_text_lines(n.label, pn.cx, pn.cy, theme["text"], max_chars=22))

        out.append("</g>")
        return "\n".join(out)

    @staticmethod
    def _svg_text_lines(label: str, cx: float, cy: float, color: str, max_chars: int = 22) -> list[str]:
        lines = wrap_label(label, max_chars=max_chars)
        line_h = 18.0
        start_y = cy - ((len(lines) - 1) * line_h) / 2.0 + 4.8
        return [
            f'<text x="{cx:.1f}" y="{start_y + i * line_h:.1f}" font-size="13.5" font-weight="600" text-anchor="middle" fill="{color}">{html.escape(line)}</text>'
            for i, line in enumerate(lines)
        ]

    @staticmethod
    def generate_graphviz_dot(
        title: str,
        direction: str,
        nodes: list[DiagramNode],
        edges: list[DiagramEdge],
    ) -> str:
        """Generate Graphviz DOT source for optional Graphviz inspection/export."""
        rankdir = direction if direction in {"TB", "TD", "LR", "BT", "RL"} else "TD"
        if rankdir == "TD":
            rankdir = "TB"
        lines = [
            f'digraph "{title.replace(chr(34), chr(39))}" {{',
            f"  rankdir={rankdir};",
            '  node [fontname="Helvetica", fontsize=11, style="rounded,filled", fillcolor="#F1F5F9", color="#334155"];',
            '  edge [fontname="Helvetica", fontsize=10, color="#475569"];',
        ]
        for n in nodes:
            shape = "diamond" if n.shape == "diamond" else ("cylinder" if n.shape == "cylinder" else "box")
            lbl = n.label.replace('"', "'")
            lines.append(f'  {n.id} [label="{lbl}", shape={shape}];')
        for e in edges:
            lbl = f' [label="{e.label.replace(chr(34), chr(39))}"]' if e.label else ""
            lines.append(f"  {e.source} -> {e.target}{lbl};")
        lines.append("}")
        return "\n".join(lines)
