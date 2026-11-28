// Interactive Pan & Zoom 2D Vector SVG Viewport (supports horizontal & vertical scrolling)
import { h } from "../utils.js";

const { useEffect, useRef, useState } = window.React;

export function SvgViewer({
  svgContent,
  height = 530,
  scrollable = false,
  selectedEntityId = null,
  selectedEdgeIdx = null,
  onSelectEntity = null,
  onSelectEdge = null,
}) {
  const stageRef = useRef(null);
  const areaRef = useRef(null);
  const userZoomedRef = useRef(false);
  const [scale, setScale] = useState(1.0);
  const [svgSize, setSvgSize] = useState({ w: 800, h: 500 });
  const [offset, setOffset] = useState({ x: 0, y: 0 });
  const dragRef = useRef({ active: false, startX: 0, startY: 0, scrollLeft: 0, scrollTop: 0 });

  const measureSvg = () => {
    const stage = stageRef.current;
    if (!stage) return null;
    const svg = stage.querySelector("svg");
    if (!svg) return null;
    const vb = svg.viewBox && svg.viewBox.baseVal;
    const sw = (vb && vb.width) ? vb.width : parseFloat(svg.getAttribute("width") || "800");
    const sh = (vb && vb.height) ? vb.height : parseFloat(svg.getAttribute("height") || "500");
    setSvgSize({ w: sw, h: sh });
    return { svg, sw, sh };
  };

  const centerScroll = () => {
    const area = areaRef.current;
    if (!scrollable || !area) return;
    requestAnimationFrame(() => {
      if (!areaRef.current) return;
      areaRef.current.scrollLeft = Math.max(0, (areaRef.current.scrollWidth - areaRef.current.clientWidth) / 2);
      areaRef.current.scrollTop = Math.max(0, (areaRef.current.scrollHeight - areaRef.current.clientHeight) / 2);
    });
  };

  const fitInitial = () => {
    const area = areaRef.current;
    const measured = measureSvg();
    if (!area || !measured) return;
    const { sw, sh } = measured;
    const vw = Math.max(220, area.clientWidth - 28);
    const vh = Math.max(180, area.clientHeight - 28);
    userZoomedRef.current = false;
    const fitted = Math.max(scrollable ? 0.42 : 0.35, Math.min(1.0, vw / sw, vh / sh));
    setScale(fitted);
    setOffset({ x: 0, y: 0 });
    centerScroll();
  };

  useEffect(() => {
    userZoomedRef.current = false;
    const t = setTimeout(fitInitial, 40);
    return () => clearTimeout(t);
  }, [svgContent, scrollable]);

  useEffect(() => {
    const area = areaRef.current;
    if (!area || typeof ResizeObserver === "undefined") return undefined;
    const ro = new ResizeObserver(() => {
      if (!userZoomedRef.current) {
        fitInitial();
      }
    });
    ro.observe(area);
    return () => ro.disconnect();
  }, [svgContent, scrollable]);

  useEffect(() => {
    if (!scrollable || !stageRef.current) return;
    const svg = stageRef.current.querySelector("svg");
    if (!svg) return;
    svg.style.width = `${Math.round(svgSize.w * scale)}px`;
    svg.style.height = `${Math.round(svgSize.h * scale)}px`;
  }, [scale, svgSize, svgContent, scrollable]);

  const zoomBy = (factor) => {
    userZoomedRef.current = true;
    setScale((s) => Math.min(3.5, Math.max(0.25, s * factor)));
  };

  const setActualSize = () => {
    userZoomedRef.current = true;
    setScale(1.0);
    setOffset({ x: 0, y: 0 });
    centerScroll();
  };

  const onWheel = (e) => {
    if (scrollable) {
      if (e.ctrlKey || e.metaKey) {
        e.preventDefault();
        zoomBy(e.deltaY < 0 ? 1.12 : 0.89);
      }
      return;
    }
    e.preventDefault();
    zoomBy(e.deltaY < 0 ? 1.12 : 0.89);
  };

  const onMouseDown = (e) => {
    const area = areaRef.current;
    dragRef.current = {
      active: true,
      startX: e.clientX - offset.x,
      startY: e.clientY - offset.y,
      rawX: e.clientX,
      rawY: e.clientY,
      scrollLeft: area ? area.scrollLeft : 0,
      scrollTop: area ? area.scrollTop : 0,
    };
  };

  useEffect(() => {
    const onMove = (e) => {
      if (!dragRef.current.active) return;
      if (scrollable && areaRef.current) {
        areaRef.current.scrollLeft = dragRef.current.scrollLeft - (e.clientX - dragRef.current.rawX);
        areaRef.current.scrollTop = dragRef.current.scrollTop - (e.clientY - dragRef.current.rawY);
      } else {
        setOffset({ x: e.clientX - dragRef.current.startX, y: e.clientY - dragRef.current.startY });
      }
    };
    const onUp = (e) => {
      const wasActive = dragRef.current.active;
      const moved = wasActive ? Math.hypot((e?.clientX || 0) - dragRef.current.rawX, (e?.clientY || 0) - dragRef.current.rawY) : 99;
      dragRef.current.active = false;
      if (wasActive && moved <= 5 && e?.target && (onSelectEntity || onSelectEdge)) {
        const entityEl = e.target.closest?.("[data-er-entity]");
        if (entityEl && onSelectEntity) {
          onSelectEdge?.(null);
          onSelectEntity(entityEl.getAttribute("data-er-entity"));
          return;
        }
        const edgeEl = e.target.closest?.("[data-er-edge]");
        if (edgeEl && onSelectEdge) {
          onSelectEntity?.(null);
          onSelectEdge(parseInt(edgeEl.getAttribute("data-er-edge"), 10));
        }
      }
    };
    window.addEventListener("mousemove", onMove);
    window.addEventListener("mouseup", onUp);
    return () => {
      window.removeEventListener("mousemove", onMove);
      window.removeEventListener("mouseup", onUp);
    };
  }, [scrollable, onSelectEntity, onSelectEdge]);

  useEffect(() => {
    const stage = stageRef.current;
    if (!stage) return;
    stage.querySelectorAll("[data-er-entity]").forEach((el) => {
      const isSel = selectedEntityId && el.getAttribute("data-er-entity") === selectedEntityId;
      el.classList.toggle("er-svg-selected-entity", !!isSel);
    });
    stage.querySelectorAll("[data-er-edge]").forEach((el) => {
      const isSel = selectedEdgeIdx !== null && selectedEdgeIdx !== undefined && parseInt(el.getAttribute("data-er-edge"), 10) === selectedEdgeIdx;
      el.classList.toggle("er-svg-selected-edge", !!isSel);
    });
  }, [svgContent, selectedEntityId, selectedEdgeIdx]);

  return h(
    "div",
    { className: "svg-viewport-wrap" },
    h(
      "div",
      { className: "svg-toolbar" },
      h(
        "span",
        { style: { fontWeight: 600 } },
        scrollable
          ? "Interactive Vector Canvas · Scroll / Drag to pan horizontally & vertically · Ctrl+Scroll or ＋/－ to zoom"
          : "Interactive Vector Canvas · Drag to pan · Scroll to zoom"
      ),
      h(
        "div",
        { style: { display: "flex", gap: "6px", alignItems: "center" } },
        h("button", { className: "btn btn-sm", onClick: () => zoomBy(0.85) }, "－"),
        h("span", { style: { minWidth: "48px", textAlign: "center", fontWeight: 700 } }, `${Math.round(scale * 100)}%`),
        h("button", { className: "btn btn-sm", onClick: () => zoomBy(1.18) }, "＋"),
        h("button", { className: "btn btn-sm", onClick: setActualSize }, "100%"),
        h("button", { className: "btn btn-sm", onClick: fitInitial }, "Fit / Reset")
      )
    ),
    h(
      "div",
      {
        ref: areaRef,
        className: scrollable ? "svg-stage-area svg-stage-scrollable" : "svg-stage-area",
        style: { height: `${height}px` },
        onWheel,
        onMouseDown,
      },
      h("div", {
        ref: stageRef,
        className: "svg-stage-inner",
        style: scrollable
          ? {
              minWidth: `${Math.round(svgSize.w * scale)}px`,
              minHeight: `${Math.round(svgSize.h * scale)}px`,
              userSelect: "none",
            }
          : {
              transform: `translate(${offset.x}px, ${offset.y}px) scale(${scale})`,
              transformOrigin: "center center",
              transition: "transform 0.04s ease-out",
              userSelect: "none",
            },
        dangerouslySetInnerHTML: {
          __html: svgContent || "<svg xmlns='http://www.w3.org/2000/svg' width='400' height='160'></svg>",
        },
      })
    )
  );
}
