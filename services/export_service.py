"""High-resolution PNG, vector SVG, PDF, Mermaid (.mmd), and TikZ (.tex) export service."""

from __future__ import annotations

import io
import os
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from database.models import DiagramModel
from services.layout_service import DiagramLayout, LayoutService, PositionedNode
from utils.config import GENERATED_DIR, THEMES
from utils.helpers import sanitize_id, wrap_label


class ExportService:
    """Exports actual generated diagrams into PNG, SVG, PDF, .mmd, and .tex."""

    def __init__(self, output_dir: str | Path | None = None) -> None:
        requested = Path(output_dir) if output_dir else GENERATED_DIR
        try:
            if output_dir is None and (os.environ.get("VERCEL") or os.environ.get("VERCEL_ENV")):
                raise OSError("Hosted Vercel environment uses /tmp")
            requested.mkdir(parents=True, exist_ok=True)
            self.output_dir = requested
        except OSError:
            self.output_dir = Path(tempfile.gettempdir()) / "diagramai_generated"
            try:
                self.output_dir.mkdir(parents=True, exist_ok=True)
            except OSError:
                pass
        self.layout_service = LayoutService()

    def export_svg(self, diagram: DiagramModel, theme_name: str = "Academic Slate", transparent: bool = False) -> bytes:
        layout = self.layout_service.compute_layout(
            diagram.title,
            diagram.diagram_type,
            diagram.direction,
            diagram.nodes,
            diagram.edges,
            er_notation=diagram.er_notation,
            visualization_mode=diagram.visualization_mode,
        )
        svg = self.layout_service.render_svg(
            layout,
            theme_name=theme_name,
            transparent=transparent,
            er_notation=diagram.er_notation,
            visualization_mode=diagram.visualization_mode,
        )
        return svg.encode("utf-8")

    def export_png(
        self,
        diagram: DiagramModel,
        theme_name: str = "Academic Slate",
        dpi: int = 220,
        transparent: bool = False,
    ) -> bytes:
        img = self._render_pillow_image(diagram, theme_name=theme_name, dpi=dpi, transparent=transparent)
        buf = io.BytesIO()
        img.save(buf, format="PNG", dpi=(dpi, dpi))
        return buf.getvalue()

    def export_pdf(
        self,
        diagram: DiagramModel,
        theme_name: str = "Academic Slate",
        dpi: int = 220,
    ) -> bytes:
        # Render onto opaque theme background for standard PDF compatibility
        img = self._render_pillow_image(diagram, theme_name=theme_name, dpi=dpi, transparent=False).convert("RGB")
        buf = io.BytesIO()
        img.save(buf, format="PDF", resolution=float(dpi))
        return buf.getvalue()

    @staticmethod
    def export_mermaid(diagram: DiagramModel) -> bytes:
        return (diagram.mermaid_code or "").encode("utf-8")

    @staticmethod
    def export_tikz(diagram: DiagramModel) -> bytes:
        return (diagram.tikz_code or "").encode("utf-8")

    def save_export_file(self, project_name: str, fmt: str, payload: bytes) -> Path:
        slug = sanitize_id(project_name or "diagram").lower()
        ext = fmt.lower().lstrip(".")
        target = self.output_dir / f"{slug}.{ext}"
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(payload)
        except OSError:
            pass
        return target

    def _render_pillow_image(
        self,
        diagram: DiagramModel,
        *,
        theme_name: str,
        dpi: int,
        transparent: bool,
    ) -> Image.Image:
        layout: DiagramLayout = self.layout_service.compute_layout(
            diagram.title,
            diagram.diagram_type,
            diagram.direction,
            diagram.nodes,
            diagram.edges,
            er_notation=diagram.er_notation,
            visualization_mode=diagram.visualization_mode,
        )
        scale = max(1.5, min(3.5, dpi / 96.0))
        # Render via CairoSVG when available for specialized vector notations (Chen ER, CNN volumes)
        if (layout.is_er or layout.is_cnn) and not transparent:
            try:
                import cairosvg  # type: ignore

                svg_bytes = self.export_svg(diagram, theme_name=theme_name, transparent=transparent)
                png_bytes = cairosvg.svg2png(bytestring=svg_bytes, scale=scale)
                return Image.open(io.BytesIO(png_bytes)).convert("RGBA")
            except Exception:
                pass
        resolved_theme_name = (
            "Academic Slate"
            if (diagram.visualization_mode == "academic" and theme_name == "Midnight Research")
            else theme_name
        )
        theme = THEMES.get(resolved_theme_name, THEMES["Academic Slate"])
        w = max(200, int(layout.width * scale))
        h = max(160, int(layout.height * scale))

        bg_rgba = (0, 0, 0, 0) if transparent else self._hex_to_rgba(theme["bg"], 255)
        img = Image.new("RGBA", (w, h), bg_rgba)
        draw = ImageDraw.Draw(img, "RGBA")

        font_title = self._load_font(int(16 * scale), bold=True)
        font_sub = self._load_font(int(11 * scale), bold=False)
        font_node = self._load_font(int(13.5 * scale), bold=True)
        font_small = self._load_font(int(10.5 * scale), bold=False)

        draw.text((28 * scale, 18 * scale), diagram.title, fill=self._hex_to_rgba(theme["text"]), font=font_title)
        draw.text((28 * scale, 40 * scale), diagram.diagram_type, fill=self._hex_to_rgba(theme["muted_text"]), font=font_sub)

        if layout.is_sequence:
            for pn in layout.nodes.values():
                x = pn.cx * scale
                y0 = (pn.y + pn.h) * scale
                y1 = layout.lifeline_bottom * scale
                self._draw_dashed_line(draw, x, y0, x, y1, self._hex_to_rgba(theme["border"]), width=max(1, int(1.6 * scale)))

        if not layout.is_sequence:
            self._draw_edge_lines(draw, layout, theme, scale)

        for pn in layout.nodes.values():
            self._draw_node(draw, pn, theme, scale, font_node, font_small)

        if layout.is_sequence:
            self._draw_edge_lines(draw, layout, theme, scale)

        self._draw_edge_labels(draw, layout, theme, scale, font_small)

        return img

    def _edge_stroke_hex(self, pe, theme: dict[str, str]) -> str:
        meta = pe.edge.metadata or {}
        btype = meta.get("branch_type", "")
        if btype == "pass":
            return "#059669"
        if btype == "fail":
            return "#DC2626"
        if btype == "feedback":
            return "#4F46E5"
        if meta.get("connection_type") == "skip" or pe.curve_type == "skip":
            return theme.get("accent", "#0EA5E9")
        return theme["edge"]

    def _draw_edge_lines(
        self,
        draw: ImageDraw.ImageDraw,
        layout: DiagramLayout,
        theme: dict[str, str],
        scale: float,
    ) -> None:
        stroke_w = max(1, int(1.9 * scale))

        for pe in layout.edges:
            if len(pe.points) < 2:
                continue
            edge_hex = self._edge_stroke_hex(pe, theme)
            edge_color = self._hex_to_rgba(edge_hex)
            e_meta = pe.edge.metadata or {}
            pts = [(px * scale, py * scale) for px, py in pe.points]
            for i in range(len(pts) - 1):
                x0, y0 = pts[i]
                x1, y1 = pts[i + 1]
                if pe.edge.style == "dashed" or e_meta.get("connection_type") == "skip":
                    self._draw_dashed_line(draw, x0, y0, x1, y1, edge_color, width=stroke_w)
                else:
                    draw.line([(x0, y0), (x1, y1)], fill=edge_color, width=stroke_w)

            if layout.is_er and layout.er_notation == "crows_foot":
                card = str(e_meta.get("cardinality") or "1:N").upper()
                src_part = str(e_meta.get("source_participation") or "mandatory").lower()
                dst_part = str(e_meta.get("target_participation") or "optional").lower()
                src_many, src_opt = self.layout_service._parse_crows_foot_endpoint(
                    e_meta.get("source_cardinality"),
                    card.startswith("M") or card.startswith("N"),
                    src_part == "optional",
                )
                dst_many, dst_opt = self.layout_service._parse_crows_foot_endpoint(
                    e_meta.get("target_cardinality"),
                    card.endswith("N") or card.endswith("M"),
                    dst_part == "optional",
                )
                bg_rgba = self._hex_to_rgba(theme["bg"], 255)
                self._draw_crows_foot_marker(draw, pts[0], pts[1], src_many, src_opt, edge_color, bg_rgba, scale)
                self._draw_crows_foot_marker(draw, pts[-1], pts[-2], dst_many, dst_opt, edge_color, bg_rgba, scale)
            elif not (layout.is_er and layout.er_notation == "chen"):
                self._draw_arrowhead(draw, pts[-2], pts[-1], edge_color, size=8.5 * scale)
                if pe.edge.style == "bidirectional":
                    self._draw_arrowhead(draw, pts[1], pts[0], edge_color, size=8.5 * scale)

    def _draw_edge_labels(
        self,
        draw: ImageDraw.ImageDraw,
        layout: DiagramLayout,
        theme: dict[str, str],
        scale: float,
        font_small: ImageFont.ImageFont,
    ) -> None:
        label_bg = self._hex_to_rgba(theme["edge_label_bg"], 248)
        border_default = theme["border"]

        for pe in layout.edges:
            if len(pe.points) < 2:
                continue
            e_meta = pe.edge.metadata or {}
            if layout.is_er and e_meta.get("relationship_name"):
                if layout.er_notation == "chen":
                    lbl_text = str(e_meta.get("cardinality", "")).strip()
                else:
                    lbl_text = f"{e_meta.get('cardinality', '1:N')} {e_meta.get('relationship_name')}".strip()
            else:
                lbl_text = pe.edge.label
            if not lbl_text:
                continue

            edge_hex = self._edge_stroke_hex(pe, theme)
            is_branch = bool(e_meta.get("branch_type"))
            outline_col = self._hex_to_rgba(edge_hex if is_branch else border_default)
            text_col = self._hex_to_rgba(edge_hex if is_branch else theme["muted_text"])

            lx, ly = pe.label_pos[0] * scale, pe.label_pos[1] * scale
            bbox = draw.textbbox((0, 0), lbl_text, font=font_small)
            tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
            pad_x, pad_y = 7 * scale, 4 * scale
            draw.rounded_rectangle(
                [lx - tw / 2 - pad_x, ly - th / 2 - pad_y, lx + tw / 2 + pad_x, ly + th / 2 + pad_y],
                radius=5 * scale,
                fill=label_bg,
                outline=outline_col,
                width=max(1, int(scale)),
            )
            draw.text((lx - tw / 2, ly - th / 2 - 1), lbl_text, fill=text_col, font=font_small)

    @staticmethod
    def _draw_crows_foot_marker(
        draw: ImageDraw.ImageDraw,
        endpoint: tuple[float, float],
        toward: tuple[float, float],
        is_many: bool,
        optional: bool,
        color: tuple[int, int, int, int],
        bg_rgba: tuple[int, int, int, int],
        scale: float,
    ) -> None:
        import math

        dx = toward[0] - endpoint[0]
        dy = toward[1] - endpoint[1]
        dist = max(1e-6, math.hypot(dx, dy))
        ux, uy = dx / dist, dy / dist
        nx, ny = -uy, ux
        w = max(1, int(2.0 * scale))
        s75 = 7.5 * scale

        if is_many:
            base = (endpoint[0] + ux * 13.0 * scale, endpoint[1] + uy * 13.0 * scale)
            tip_off = 1.5 * scale
            draw.line([base, (endpoint[0] + ux * tip_off + nx * s75, endpoint[1] + uy * tip_off + ny * s75)], fill=color, width=w)
            draw.line([base, (endpoint[0] + ux * tip_off - nx * s75, endpoint[1] + uy * tip_off - ny * s75)], fill=color, width=w)
        else:
            b1 = (endpoint[0] + ux * 8.0 * scale, endpoint[1] + uy * 8.0 * scale)
            draw.line([(b1[0] + nx * s75, b1[1] + ny * s75), (b1[0] - nx * s75, b1[1] - ny * s75)], fill=color, width=w)

        if optional:
            oc_dist = (19.5 if is_many else 18.0) * scale
            cx = endpoint[0] + ux * oc_dist
            cy = endpoint[1] + uy * oc_dist
            r = 4.5 * scale
            draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=bg_rgba, outline=color, width=w)
        else:
            b2_dist = (17.0 if is_many else 14.5) * scale
            cx = endpoint[0] + ux * b2_dist
            cy = endpoint[1] + uy * b2_dist
            draw.line([(cx + nx * s75, cy + ny * s75), (cx - nx * s75, cy - ny * s75)], fill=color, width=w)

    def _draw_node(
        self,
        draw: ImageDraw.ImageDraw,
        pn: PositionedNode,
        theme: dict[str, str],
        scale: float,
        font_node: ImageFont.ImageFont,
        font_small: ImageFont.ImageFont,
    ) -> None:
        n = pn.node
        fill_hex, stroke_hex = self.layout_service._node_colors(n, theme)
        fill = self._hex_to_rgba(fill_hex)
        stroke = self._hex_to_rgba(stroke_hex)
        text_col = self._hex_to_rgba(theme["text"])
        muted_col = self._hex_to_rgba(theme["muted_text"])
        border_col = self._hex_to_rgba(theme["border"])
        sw = max(1, int(1.8 * scale))

        x, y, w, h = pn.x * scale, pn.y * scale, pn.w * scale, pn.h * scale
        cx, cy = pn.cx * scale, pn.cy * scale
        meta = n.metadata or {}

        if meta.get("layer_type"):
            draw.rounded_rectangle([x, y, x + w, y + h], radius=8 * scale, fill=fill, outline=stroke, width=sw)
            shape_str = str(meta.get("output_shape_str") or "")
            if shape_str:
                self._draw_wrapped_text(draw, n.label, cx, cy - 9 * scale, text_col, font_node, scale, max_chars=22)
                s_bbox = draw.textbbox((0, 0), shape_str, font=font_small)
                draw.text(
                    (cx - (s_bbox[2] - s_bbox[0]) / 2, y + h - 22 * scale),
                    shape_str,
                    fill=stroke,
                    font=font_small,
                )
            else:
                self._draw_wrapped_text(draw, n.label, cx, cy, text_col, font_node, scale, max_chars=22)
        elif n.shape == "ellipse":
            draw.ellipse([x, y, x + w, y + h], fill=fill, outline=stroke, width=sw)
            if meta.get("multivalued"):
                ins = 4 * scale
                draw.ellipse([x + ins, y + ins, x + w - ins, y + h - ins], outline=stroke, width=max(1, int(scale)))
            bbox = draw.textbbox((0, 0), n.label, font=font_small)
            tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
            draw.text((cx - tw / 2, cy - th / 2), n.label, fill=text_col, font=font_small)
            if meta.get("is_pk"):
                draw.line([(cx - tw / 2, cy + th / 2 + 2), (cx + tw / 2, cy + th / 2 + 2)], fill=text_col, width=max(1, int(scale)))
        elif n.shape in {"er_entity", "class_box"}:
            hh = 38.0 * scale
            draw.rounded_rectangle([x, y, x + w, y + h], radius=8 * scale, fill=self._hex_to_rgba(theme["bg"]), outline=stroke, width=sw)
            draw.rounded_rectangle([x, y, x + w, y + hh], radius=8 * scale, fill=fill, outline=stroke, width=sw)
            draw.rectangle([x, y + hh - 8 * scale, x + w, y + hh], fill=fill, outline=stroke, width=max(1, int(scale)))
            bbox = draw.textbbox((0, 0), n.label, font=font_node)
            draw.text((cx - (bbox[2] - bbox[0]) / 2, y + hh / 2 - (bbox[3] - bbox[1]) / 2), n.label, fill=text_col, font=font_node)
            if n.shape == "er_entity":
                rows = self.layout_service._extract_er_rows(n)
                cy_txt = y + hh + 9 * scale
                accent_col = self._hex_to_rgba(theme["accent"])
                for row in rows:
                    badges: list[str] = list(row["badges"])  # type: ignore[arg-type]
                    badge_prefix = f"[{'/'.join(badges)}] " if badges else ""
                    has_pk = any("PK" in b for b in badges)
                    has_fk = any("FK" in b for b in badges)
                    row_col = stroke if has_pk else (accent_col if has_fk else text_col)
                    row_lbl = f"{badge_prefix}{row['name']}"
                    draw.text((x + 11 * scale, cy_txt), row_lbl, fill=row_col, font=font_small)
                    if row["data_type"]:
                        dt_txt = f"{row['data_type']}{' · NULL' if row['nullable'] else ''}"
                        dt_bbox = draw.textbbox((0, 0), dt_txt, font=font_small)
                        draw.text((x + w - 11 * scale - (dt_bbox[2] - dt_bbox[0]), cy_txt), dt_txt, fill=muted_col, font=font_small)
                    cy_txt += 22 * scale
            else:
                cy_txt = y + hh + 8 * scale
                for attr in n.attributes:
                    draw.text((x + 10 * scale, cy_txt), attr, fill=muted_col, font=font_small)
                    cy_txt += 19 * scale
                if n.methods:
                    draw.line([(x, cy_txt - 2 * scale), (x + w, cy_txt - 2 * scale)], fill=border_col, width=max(1, int(scale)))
                    cy_txt += 4 * scale
                    for meth in n.methods[:4]:
                        draw.text((x + 10 * scale, cy_txt), meth, fill=text_col, font=font_small)
                        cy_txt += 19 * scale
        elif n.shape == "diamond" or n.role == "decision":
            poly = [(cx, y), (x + w, cy), (cx, y + h), (x, cy)]
            draw.polygon(poly, fill=fill, outline=stroke, width=sw)
            self._draw_wrapped_text(draw, n.label, cx, cy, text_col, font_node, scale, max_chars=17)
        elif n.shape == "queue":
            draw.rounded_rectangle([x, y, x + w, y + h], radius=10 * scale, fill=fill, outline=stroke, width=sw)
            pad_q = 14 * scale
            draw.line([(x + pad_q, y + 6 * scale), (x + pad_q, y + h - 6 * scale)], fill=stroke, width=max(1, int(scale)))
            draw.line([(x + w - pad_q, y + 6 * scale), (x + w - pad_q, y + h - 6 * scale)], fill=stroke, width=max(1, int(scale)))
            self._draw_wrapped_text(draw, n.label, cx, cy, text_col, font_node, scale, max_chars=19)
        elif n.shape == "cylinder" or n.role == "data":
            ry = 9.0 * scale
            draw.rectangle([x, y + ry, x + w, y + h - ry], fill=fill)
            draw.ellipse([x, y + h - 2 * ry, x + w, y + h], fill=fill, outline=stroke, width=sw)
            draw.line([(x, y + ry), (x, y + h - ry)], fill=stroke, width=sw)
            draw.line([(x + w, y + ry), (x + w, y + h - ry)], fill=stroke, width=sw)
            draw.ellipse([x, y, x + w, y + 2 * ry], fill=fill, outline=stroke, width=sw)
            self._draw_wrapped_text(draw, n.label, cx, cy + 3 * scale, text_col, font_node, scale, max_chars=19)
        else:
            radius = min(h / 2.0, 22.0 * scale) if (n.shape == "round" or n.role == "terminal") else 8.0 * scale
            draw.rounded_rectangle([x, y, x + w, y + h], radius=radius, fill=fill, outline=stroke, width=sw)
            self._draw_wrapped_text(draw, n.label, cx, cy, text_col, font_node, scale, max_chars=20)

    @staticmethod
    def _draw_wrapped_text(
        draw: ImageDraw.ImageDraw,
        text: str,
        cx: float,
        cy: float,
        color: tuple[int, int, int, int],
        font: ImageFont.ImageFont,
        scale: float,
        max_chars: int = 20,
    ) -> None:
        lines = wrap_label(text, max_chars=max_chars)
        line_h = 18.0 * scale
        start_y = cy - ((len(lines) - 1) * line_h) / 2.0
        for idx, line in enumerate(lines):
            bbox = draw.textbbox((0, 0), line, font=font)
            tw = bbox[2] - bbox[0]
            th = bbox[3] - bbox[1]
            draw.text((cx - tw / 2, start_y + idx * line_h - th / 2), line, fill=color, font=font)

    @staticmethod
    def _draw_dashed_line(
        draw: ImageDraw.ImageDraw,
        x0: float,
        y0: float,
        x1: float,
        y1: float,
        color: tuple[int, int, int, int],
        width: int = 2,
        dash: float = 8.0,
    ) -> None:
        import math

        dx, dy = x1 - x0, y1 - y0
        dist = math.hypot(dx, dy)
        if dist == 0:
            return
        ux, uy = dx / dist, dy / dist
        pos = 0.0
        while pos < dist:
            end = min(dist, pos + dash)
            draw.line([(x0 + ux * pos, y0 + uy * pos), (x0 + ux * end, y0 + uy * end)], fill=color, width=width)
            pos += dash * 1.8

    @staticmethod
    def _draw_arrowhead(
        draw: ImageDraw.ImageDraw,
        p_from: tuple[float, float],
        p_to: tuple[float, float],
        color: tuple[int, int, int, int],
        size: float = 12.0,
    ) -> None:
        import math

        dx = p_to[0] - p_from[0]
        dy = p_to[1] - p_from[1]
        angle = math.atan2(dy, dx)
        a1 = angle + math.pi * 0.82
        a2 = angle - math.pi * 0.82
        p1 = (p_to[0] + size * math.cos(a1), p_to[1] + size * math.sin(a1))
        p2 = (p_to[0] + size * math.cos(a2), p_to[1] + size * math.sin(a2))
        draw.polygon([p_to, p1, p2], fill=color)

    @staticmethod
    def _hex_to_rgba(hex_color: str, alpha: int = 255) -> tuple[int, int, int, int]:
        h = hex_color.lstrip("#")
        return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), alpha)

    @staticmethod
    def _load_font(size: int, bold: bool = False) -> ImageFont.ImageFont:
        candidates = (
            ["C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf", "DejaVuSans-Bold.ttf"]
            if bold
            else ["C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arial.ttf", "DejaVuSans.ttf"]
        )
        for path in candidates:
            try:
                return ImageFont.truetype(path, size=max(10, size))
            except OSError:
                continue
        return ImageFont.load_default()
