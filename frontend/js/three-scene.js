// 3D Diagram Visualizer using Three.js (+ pure-Canvas 3D isometric fallback if offline)
import { h } from "./utils.js";

const { useEffect, useRef, useState } = window.React;

const SCALE = 0.028;

function getNodePalette(node, theme) {
  if (!theme) {
    return { fill: "#F1F5F9", stroke: "#334155", text: "#0F172A", muted: "#475569", bg: "#FFFFFF", accent: "#2563EB" };
  }
  const meta = node.metadata || {};
  const ltype = String(meta.layer_type || "").toLowerCase();
  if (ltype) {
    if (ltype === "maxpool2d" || ltype === "avgpool2d") {
      return { fill: theme.decision_fill, stroke: theme.decision_stroke, text: theme.text, muted: theme.muted_text, bg: theme.bg, accent: theme.accent };
    }
    if (ltype === "input_image" || ltype === "softmax") {
      return { fill: theme.terminal_fill, stroke: theme.terminal_stroke, text: theme.text, muted: theme.muted_text, bg: theme.bg, accent: theme.accent };
    }
    if (ltype === "batchnorm" || ltype === "relu") {
      return { fill: theme.data_fill, stroke: theme.data_stroke, text: theme.text, muted: theme.muted_text, bg: theme.bg, accent: theme.accent };
    }
    return { fill: theme.primary_fill, stroke: theme.primary_stroke, text: theme.text, muted: theme.muted_text, bg: theme.bg, accent: theme.accent };
  }
  if (node.role === "terminal") {
    return { fill: theme.terminal_fill, stroke: theme.terminal_stroke, text: theme.text, muted: theme.muted_text, bg: theme.bg, accent: theme.accent };
  }
  if (node.role === "decision" || node.shape === "diamond") {
    return { fill: theme.decision_fill, stroke: theme.decision_stroke, text: theme.text, muted: theme.muted_text, bg: theme.bg, accent: theme.accent };
  }
  if (node.role === "data" || node.shape === "cylinder" || node.shape === "er_entity") {
    return { fill: theme.data_fill, stroke: theme.data_stroke, text: theme.text, muted: theme.muted_text, bg: theme.bg, accent: theme.accent };
  }
  if (node.role === "actor" || node.role === "layer") {
    return { fill: theme.primary_fill, stroke: theme.primary_stroke, text: theme.text, muted: theme.muted_text, bg: theme.bg, accent: theme.accent };
  }
  return { fill: theme.node_fill, stroke: theme.node_stroke, text: theme.text, muted: theme.muted_text, bg: theme.bg, accent: theme.accent };
}

function getEdgeColor(edge, theme) {
  const meta = edge.metadata || {};
  const btype = meta.branch_type || "";
  if (btype === "pass") return "#059669";
  if (btype === "fail") return "#DC2626";
  if (btype === "feedback") return "#4F46E5";
  if (meta.connection_type === "skip") return theme?.accent || "#0EA5E9";
  return theme?.edge || "#475569";
}

function wrapTextLines(ctx, text, maxWidth) {
  const words = String(text || "").split(/\s+/).filter(Boolean);
  if (!words.length) return ["Node"];
  const lines = [];
  let cur = words[0];
  for (let i = 1; i < words.length; i++) {
    const test = cur + " " + words[i];
    if (ctx.measureText(test).width <= maxWidth) {
      cur = test;
    } else {
      lines.push(cur);
      cur = words[i];
    }
  }
  lines.push(cur);
  return lines.slice(0, 4);
}

function createNodeTexture(THREE, node, palette, isDark) {
  const canvas = document.createElement("canvas");
  const isCard = node.shape === "er_entity" || node.shape === "class_box";
  canvas.width = 768;
  canvas.height = isCard ? 576 : 384;
  const ctx = canvas.getContext("2d");

  ctx.fillStyle = isCard ? palette.bg : palette.fill;
  ctx.fillRect(0, 0, canvas.width, canvas.height);

  // Crisp border (double line for weak ER entities)
  ctx.strokeStyle = palette.stroke;
  ctx.lineWidth = 14;
  ctx.strokeRect(7, 7, canvas.width - 14, canvas.height - 14);
  if (node.metadata?.weak || node.node_type === "weak_entity") {
    ctx.lineWidth = 5;
    ctx.strokeRect(22, 22, canvas.width - 44, canvas.height - 44);
  }

  if (isCard) {
    ctx.fillStyle = palette.fill;
    ctx.fillRect(14, 14, canvas.width - 28, 108);
    ctx.beginPath();
    ctx.moveTo(14, 122);
    ctx.lineTo(canvas.width - 14, 122);
    ctx.strokeStyle = palette.stroke;
    ctx.lineWidth = 5;
    ctx.stroke();

    ctx.fillStyle = palette.text;
    ctx.font = "bold 46px Inter, Segoe UI, sans-serif";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(node.label, canvas.width / 2, 68, canvas.width - 60);

    let y = 166;
    ctx.textAlign = "left";
    (node.attributes || []).slice(0, 6).forEach((attr) => {
      const upper = attr.toUpperCase();
      const isPk = upper.startsWith("PK ");
      const isFk = upper.startsWith("FK ");
      if (isPk) {
        ctx.fillStyle = "#D97706";
        ctx.font = "bold 32px JetBrains Mono, Consolas, monospace";
      } else if (isFk) {
        ctx.fillStyle = palette.accent || "#2563EB";
        ctx.font = "bold 32px JetBrains Mono, Consolas, monospace";
      } else {
        ctx.fillStyle = palette.muted;
        ctx.font = "500 32px JetBrains Mono, Consolas, monospace";
      }
      ctx.fillText(attr, 36, y, canvas.width - 72);
      y += 52;
    });

    if ((node.methods || []).length) {
      ctx.beginPath();
      ctx.moveTo(24, y - 18);
      ctx.lineTo(canvas.width - 24, y - 18);
      ctx.strokeStyle = isDark ? "rgba(148,163,184,0.4)" : "#CBD5E1";
      ctx.lineWidth = 3;
      ctx.stroke();
      y += 20;
      ctx.fillStyle = palette.text;
      ctx.font = "500 30px JetBrains Mono, Consolas, monospace";
      node.methods.slice(0, 4).forEach((m) => {
        ctx.fillText(m, 36, y, canvas.width - 72);
        y += 48;
      });
    }
  } else {
    const meta = node.metadata || {};
    const tagText = meta.output_shape_str
      ? String(meta.display_type || meta.layer_type || "LAYER").toUpperCase()
      : (node.role || "process").toUpperCase();

    ctx.fillStyle = palette.stroke;
    ctx.globalAlpha = 0.16;
    ctx.beginPath();
    ctx.roundRect(36, 28, 230, 46, 12);
    ctx.fill();
    ctx.globalAlpha = 1;
    ctx.fillStyle = palette.stroke;
    ctx.font = "bold 24px Inter, Segoe UI, sans-serif";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(tagText, 151, 51, 210);

    ctx.fillStyle = palette.text;
    ctx.font = "bold 52px Inter, Segoe UI, sans-serif";
    const lines = wrapTextLines(ctx, node.label, canvas.width - 96);
    const lh = 62;
    const baseCenter = meta.output_shape_str ? canvas.height * 0.48 : canvas.height * 0.56;
    const startY = baseCenter - ((lines.length - 1) * lh) / 2;
    lines.forEach((ln, idx) => {
      ctx.fillText(ln, canvas.width / 2, startY + idx * lh, canvas.width - 80);
    });

    if (meta.output_shape_str) {
      ctx.fillStyle = palette.stroke;
      ctx.font = "bold 38px JetBrains Mono, Consolas, monospace";
      ctx.fillText(meta.output_shape_str, canvas.width / 2, canvas.height - 54, canvas.width - 80);
    }
  }

  const tex = new THREE.CanvasTexture(canvas);
  tex.anisotropy = 8;
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

function createFloatingLabelSprite(THREE, title, subtitle, palette, maxWorldWidth = 3.2) {
  const canvas = document.createElement("canvas");
  const measureCtx = canvas.getContext("2d");
  measureCtx.font = "bold 32px Inter, Segoe UI, sans-serif";
  const titleW = measureCtx.measureText(String(title || "")).width;
  let subW = 0;
  if (subtitle) {
    measureCtx.font = "bold 24px JetBrains Mono, Consolas, monospace";
    subW = measureCtx.measureText(String(subtitle)).width;
  }
  const innerW = Math.min(580, Math.max(240, Math.max(titleW, subW) + 64));
  canvas.width = Math.ceil(innerW + 24);
  canvas.height = subtitle ? 136 : 96;
  const ctx = canvas.getContext("2d");

  ctx.fillStyle = palette.bg;
  ctx.strokeStyle = palette.stroke;
  ctx.lineWidth = 5;
  ctx.beginPath();
  ctx.roundRect(10, 10, canvas.width - 20, canvas.height - 20, 22);
  ctx.fill();
  ctx.stroke();

  ctx.fillStyle = palette.text;
  ctx.font = "bold 32px Inter, Segoe UI, sans-serif";
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText(title, canvas.width / 2, subtitle ? 48 : canvas.height / 2, canvas.width - 52);

  if (subtitle) {
    ctx.fillStyle = palette.stroke;
    ctx.font = "bold 24px JetBrains Mono, Consolas, monospace";
    ctx.fillText(subtitle, canvas.width / 2, 92, canvas.width - 52);
  }

  const tex = new THREE.CanvasTexture(canvas);
  tex.anisotropy = 4;
  tex.colorSpace = THREE.SRGBColorSpace;
  const mat = new THREE.SpriteMaterial({
    map: tex,
    transparent: true,
    depthTest: true,
    depthWrite: false,
  });
  const sprite = new THREE.Sprite(mat);
  const targetW = Math.min(Math.max(2.1, maxWorldWidth), canvas.width / 155);
  const targetH = targetW * (canvas.height / canvas.width);
  sprite.scale.set(targetW, targetH, 1);
  sprite.renderOrder = 14;
  return sprite;
}

function createEdgeLabelSprite(THREE, text, theme, accentColor) {
  const canvas = document.createElement("canvas");
  const mctx = canvas.getContext("2d");
  mctx.font = "bold 28px Inter, Segoe UI, sans-serif";
  const measured = Math.min(500, Math.max(120, mctx.measureText(String(text || "")).width + 54));
  canvas.width = Math.ceil(measured + 24);
  canvas.height = 92;
  const ctx = canvas.getContext("2d");

  ctx.fillStyle = theme?.edge_label_bg || "#FFFFFF";
  ctx.strokeStyle = accentColor || theme?.border || "#CBD5E1";
  ctx.lineWidth = 4;
  ctx.beginPath();
  ctx.roundRect(10, 12, canvas.width - 20, canvas.height - 24, 18);
  ctx.fill();
  ctx.stroke();

  ctx.fillStyle = accentColor || theme?.text || "#0F172A";
  ctx.font = "bold 28px Inter, Segoe UI, sans-serif";
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText(text, canvas.width / 2, canvas.height / 2, canvas.width - 42);

  const tex = new THREE.CanvasTexture(canvas);
  tex.anisotropy = 4;
  tex.colorSpace = THREE.SRGBColorSpace;
  const mat = new THREE.SpriteMaterial({
    map: tex,
    transparent: true,
    depthTest: true,
    depthWrite: false,
  });
  const sprite = new THREE.Sprite(mat);
  const worldW = Math.min(3.3, Math.max(1.15, canvas.width / 165));
  const worldH = worldW * (canvas.height / canvas.width);
  sprite.scale.set(worldW, worldH, 1);
  sprite.renderOrder = 12;
  return sprite;
}

function makeRoundedRectShape(w, h, r) {
  const shape = new window.__THREE.Shape();
  const x = -w / 2;
  const y = -h / 2;
  const radius = Math.min(r, w / 2, h / 2);
  shape.moveTo(x + radius, y);
  shape.lineTo(x + w - radius, y);
  shape.quadraticCurveTo(x + w, y, x + w, y + radius);
  shape.lineTo(x + w, y + h - radius);
  shape.quadraticCurveTo(x + w, y + h, x + w - radius, y + h);
  shape.lineTo(x + radius, y + h);
  shape.quadraticCurveTo(x, y + h, x, y + h - radius);
  shape.lineTo(x, y + radius);
  shape.quadraticCurveTo(x, y, x + radius, y);
  return shape;
}

function makeDiamondShape(w, h) {
  const shape = new window.__THREE.Shape();
  shape.moveTo(0, h / 2);
  shape.lineTo(w / 2, 0);
  shape.lineTo(0, -h / 2);
  shape.lineTo(-w / 2, 0);
  shape.closePath();
  return shape;
}

function disposeThreeScene(scene, renderer) {
  try {
    scene?.traverse((obj) => {
      if (obj.geometry) obj.geometry.dispose();
      if (obj.material) {
        const mats = Array.isArray(obj.material) ? obj.material : [obj.material];
        mats.forEach((m) => {
          if (m.map) m.map.dispose();
          m.dispose();
        });
      }
    });
    renderer?.dispose();
  } catch {
    // ignore disposal error
  }
}

export function Diagram3DViewer({
  diagram,
  theme,
  uiTheme,
  selectedNodeId,
  onSelectNode,
  onQuickEditNode,
  onSnapshotExport,
  scrollable = false,
}) {
  const mountRef = useRef(null);
  const scrollWrapRef = useRef(null);
  const stateRef = useRef({
    camera: null,
    controls: null,
    renderer: null,
    scene: null,
    fitCamera: null,
    zoomBy: null,
  });

  const [autoOrbit, setAutoOrbit] = useState(false);
  const [showFlow, setShowFlow] = useState(true);
  const [depthScale, setDepthScale] = useState(1.0);
  const [modeNote, setModeNote] = useState("WebGL 3D");
  const [hoveredId, setHoveredId] = useState(null);

  const autoOrbitRef = useRef(autoOrbit);
  const showFlowRef = useRef(showFlow);
  const selectedNodeIdRef = useRef(selectedNodeId);
  autoOrbitRef.current = autoOrbit;
  showFlowRef.current = showFlow;
  selectedNodeIdRef.current = selectedNodeId;

  const selectedNode = (diagram?.nodes || []).find((n) => n.id === selectedNodeId) || null;
  const [editLabel, setEditLabel] = useState("");
  const [editShape, setEditShape] = useState("rect");
  const [editRole, setEditRole] = useState("process");

  useEffect(() => {
    if (selectedNode) {
      setEditLabel(selectedNode.label || "");
      setEditShape(selectedNode.shape || "rect");
      setEditRole(selectedNode.role || "process");
    }
  }, [selectedNodeId, diagram]);

  useEffect(() => {
    const container = mountRef.current;
    if (!container || !diagram || !diagram.layout) return;

    let disposed = false;
    let animId = 0;
    let cleanupFn = null;

    async function initThree() {
      let THREE, OrbitControls;
      try {
        THREE = await import("three");
        window.__THREE = THREE;
        const ctrlMod = await import("three/addons/controls/OrbitControls.js");
        OrbitControls = ctrlMod.OrbitControls;
      } catch (err) {
        if (!disposed) {
          setModeNote("3D Isometric Canvas");
          cleanupFn = initFallbackIsometric3D(container, diagram, theme, uiTheme, onSelectNode);
        }
        return;
      }
      if (disposed) return;
      setModeNote("Three.js WebGL 3D");

      const layout = diagram.layout;
      const isDark = uiTheme === "Dark" || diagram.theme === "Midnight Research";
      const width = container.clientWidth || 800;
      const height = container.clientHeight || 580;

      const scene = new THREE.Scene();
      scene.background = new THREE.Color(isDark ? "#080d1a" : "#eef3fa");
      scene.fog = new THREE.FogExp2(isDark ? "#080d1a" : "#eef3fa", 0.008);

      const camera = new THREE.PerspectiveCamera(42, width / height, 0.1, 500);
      const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
      renderer.setSize(width, height);
      renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
      renderer.shadowMap.enabled = true;
      renderer.shadowMap.type = THREE.PCFSoftShadowMap;
      container.innerHTML = "";
      container.appendChild(renderer.domElement);

      const controls = new OrbitControls(camera, renderer.domElement);
      controls.enableDamping = true;
      controls.dampingFactor = 0.07;
      controls.maxPolarAngle = Math.PI * 0.48;
      controls.minDistance = 4;
      controls.maxDistance = 160;
      controls.enableZoom = !scrollable;

      // Studio lighting
      const hemi = new THREE.HemisphereLight(isDark ? 0xdbeafe : 0xffffff, isDark ? 0x1e293b : 0xcbd5e1, 1.1);
      scene.add(hemi);

      const dirLight = new THREE.DirectionalLight(0xffffff, 1.25);
      dirLight.position.set(14, 26, 18);
      dirLight.castShadow = true;
      dirLight.shadow.mapSize.width = 2048;
      dirLight.shadow.mapSize.height = 2048;
      dirLight.shadow.camera.near = 2;
      dirLight.shadow.camera.far = 100;
      const d = 30;
      dirLight.shadow.camera.left = -d;
      dirLight.shadow.camera.right = d;
      dirLight.shadow.camera.top = d;
      dirLight.shadow.camera.bottom = -d;
      scene.add(dirLight);

      const rimLight = new THREE.PointLight(theme?.accent || "#38bdf8", 1.1, 70);
      rimLight.position.set(-14, 12, -14);
      scene.add(rimLight);

      // Architectural stage plane + grid
      const stageW = Math.max(24, layout.width * SCALE + 10);
      const stageH = Math.max(18, layout.height * SCALE + 10);
      const groundGeo = new THREE.BoxGeometry(stageW, 0.22, stageH);
      const groundMat = new THREE.MeshStandardMaterial({
        color: isDark ? "#0f172a" : "#ffffff",
        roughness: 0.72,
        metalness: 0.08,
      });
      const ground = new THREE.Mesh(groundGeo, groundMat);
      ground.position.y = -0.14;
      ground.receiveShadow = true;
      scene.add(ground);

      const gridSize = Math.ceil(Math.max(stageW, stageH));
      const grid = new THREE.GridHelper(
        gridSize,
        Math.min(56, Math.max(16, Math.round(gridSize))),
        isDark ? 0x334155 : 0xcbd5e1,
        isDark ? 0x1e293b : 0xe2e8f0
      );
      grid.position.y = -0.02;
      scene.add(grid);

      const to3D = (px, py) => [
        (px - layout.width / 2) * SCALE,
        (py - layout.height / 2) * SCALE,
      ];

      // Build 3D Nodes
      const nodeMeshes = [];
      const nodeGroupMap = new Map();
      const baseDepth = 0.65 * depthScale;

      layout.nodes.forEach((ln, nodeIdx) => {
        const [x, z] = to3D(ln.cx, ln.cy);
        const nw = Math.max(2.0, ln.w * SCALE);
        const nh = Math.max(1.3, ln.h * SCALE);
        const palette = getNodePalette(ln, theme);
        const meta = ln.metadata || {};
        const ltype = String(meta.layer_type || "").toLowerCase();
        const group = new THREE.Group();
        group.position.set(x, 0, z);
        group.userData = { nodeId: ln.id };

        const tex = createNodeTexture(THREE, ln, palette, isDark);
        const bodyMat = new THREE.MeshStandardMaterial({
          color: new THREE.Color(palette.stroke),
          roughness: 0.36,
          metalness: 0.18,
        });
        const faceMat = new THREE.MeshStandardMaterial({
          map: tex,
          roughness: 0.42,
          metalness: 0.05,
        });

        let mesh;
        let topHeight = baseDepth + 0.12;

        // 1. CNN Volumetric Feature-Map Layer Geometry
        if (ltype) {
          const outShape = meta.output_shape || [112, 112, 64];
          const chCount = Number(outShape[2] || 64);
          const spatial = Math.max(Number(outShape[0] || 64), Number(outShape[1] || 64));
          const volH = Math.max(0.75, Math.min(2.6, (spatial / 224) * 1.9 + 0.65)) * depthScale;

          if (ltype === "input_image") {
            // 3 RGB stacked planes
            const rgbColors = ["#ef4444", "#22c55e", "#3b82f6"];
            rgbColors.forEach((col, sIdx) => {
              const pGeo = new THREE.BoxGeometry(nw * 0.88, 0.18 * depthScale, nh * 0.88);
              const pMat = new THREE.MeshStandardMaterial({
                color: new THREE.Color(col),
                transparent: true,
                opacity: 0.82,
                roughness: 0.3,
              });
              const pMesh = new THREE.Mesh(pGeo, pMat);
              pMesh.position.y = 0.14 + sIdx * 0.24 * depthScale;
              pMesh.castShadow = true;
              pMesh.receiveShadow = true;
              mesh = pMesh;
              group.add(pMesh);
            });
            topHeight = 0.14 + 3 * 0.24 * depthScale + 0.3;
          } else if (ltype === "maxpool2d" || ltype === "avgpool2d") {
            // Tapered downsampling frustum
            const cylGeo = new THREE.CylinderGeometry(nw * 0.34, nw * 0.5, volH * 0.85, 4);
            cylGeo.rotateY(Math.PI / 4);
            mesh = new THREE.Mesh(cylGeo, bodyMat);
            mesh.position.y = volH * 0.425 + 0.05;
            topHeight = volH * 0.85 + 0.2;
          } else if (ltype === "batchnorm" || ltype === "relu") {
            // Sleek activation/norm wafer stack
            const waferGeo = new THREE.BoxGeometry(nw * 0.8, 0.36 * depthScale, nh * 0.8);
            mesh = new THREE.Mesh(waferGeo, bodyMat);
            mesh.position.y = 0.22 * depthScale;
            topHeight = 0.44 * depthScale + 0.15;
          } else if (ltype === "dense" || ltype === "softmax") {
            // Vertical neuron columns / probability bars
            const bars = ltype === "softmax" ? 5 : 4;
            for (let b = 0; b < bars; b++) {
              const barH = ltype === "softmax"
                ? (0.55 + ((b === 2 ? 1.1 : (b % 2) * 0.4))) * depthScale
                : 1.2 * depthScale;
              const barGeo = new THREE.CylinderGeometry(0.16, 0.16, barH, 16);
              const barMat = new THREE.MeshStandardMaterial({
                color: new THREE.Color(b === 2 && ltype === "softmax" ? palette.accent : palette.stroke),
                roughness: 0.3,
              });
              const bMesh = new THREE.Mesh(barGeo, barMat);
              const bx = (b - (bars - 1) / 2) * 0.44;
              bMesh.position.set(bx, barH / 2 + 0.06, 0);
              bMesh.castShadow = true;
              mesh = bMesh;
              group.add(bMesh);
            }
            topHeight = 1.65 * depthScale;
          } else {
            // Conv2D / Residual Block / Flatten / GAP: multi-slice volumetric feature maps
            const slices = Math.max(2, Math.min(6, Math.round(Math.log2(Math.max(4, chCount)) - 2)));
            const sliceDepth = (nh * 0.78) / slices;
            for (let s = 0; s < slices; s++) {
              const boxGeo = new THREE.BoxGeometry(nw * 0.86, volH, sliceDepth * 0.72);
              const sMat = new THREE.MeshStandardMaterial({
                color: new THREE.Color(s === slices - 1 ? palette.stroke : palette.fill),
                roughness: 0.35,
                metalness: 0.12,
                transparent: true,
                opacity: s === slices - 1 ? 0.96 : 0.78,
              });
              const sMesh = new THREE.Mesh(boxGeo, sMat);
              sMesh.position.set(0, volH / 2 + 0.05, (s - (slices - 1) / 2) * sliceDepth * 0.82);
              sMesh.castShadow = true;
              sMesh.receiveShadow = true;
              mesh = sMesh;
              group.add(sMesh);
            }
            topHeight = volH + 0.25;
          }

          // Floating readable CNN billboard label above volume (staggered vertically to prevent neighbor collision)
          const cnnLabelMaxW = Math.min(3.5, Math.max(2.4, nw * 1.05));
          const sprite = createFloatingLabelSprite(THREE, ln.label, meta.output_shape_str || "", palette, cnnLabelMaxW);
          const staggerY = (nodeIdx % 2) * 0.42;
          sprite.position.set(0, topHeight + 0.68 + staggerY, 0);
          group.add(sprite);
        }
        // 2. ER Entity: ALWAYS consistent 3D rectangular monolith card (never cylinder!)
        else if (ln.shape === "er_entity" || ln.shape === "class_box") {
          const depth = baseDepth * 1.15;
          const shape = makeRoundedRectShape(nw, nh, 0.14);
          const geo = new THREE.ExtrudeGeometry(shape, {
            depth,
            bevelEnabled: true,
            bevelThickness: 0.06,
            bevelSize: 0.04,
            bevelSegments: 2,
          });
          geo.rotateX(-Math.PI / 2);
          mesh = new THREE.Mesh(geo, bodyMat);
          mesh.position.y = 0.04;

          const topGeo = new THREE.PlaneGeometry(nw * 0.95, nh * 0.92);
          const topPlane = new THREE.Mesh(topGeo, new THREE.MeshBasicMaterial({ map: tex }));
          topPlane.rotation.x = -Math.PI / 2;
          topPlane.position.y = depth + 0.11;
          group.add(topPlane);
          topHeight = depth + 0.16;

          const badge = createFloatingLabelSprite(
            THREE,
            ln.label,
            meta.weak ? "Weak Entity" : "Entity",
            palette
          );
          badge.position.set(0, topHeight + 0.52, 0);
          group.add(badge);
        }
        // 3. Storage Cylinders (non-ER data stores)
        else if (ln.shape === "cylinder" || ln.role === "data") {
          const depth = baseDepth;
          const rx = nw * 0.45;
          const cylGeo = new THREE.CylinderGeometry(rx, rx, depth * 1.45, 36);
          mesh = new THREE.Mesh(cylGeo, [bodyMat, faceMat, bodyMat]);
          mesh.position.y = depth * 0.725 + 0.04;

          const ringGeo = new THREE.TorusGeometry(rx + 0.03, 0.035, 10, 40);
          const ringMat = new THREE.MeshStandardMaterial({
            color: new THREE.Color(palette.stroke),
            emissive: new THREE.Color(palette.stroke),
            emissiveIntensity: 0.25,
          });
          const ring = new THREE.Mesh(ringGeo, ringMat);
          ring.rotation.x = Math.PI / 2;
          ring.position.y = depth * 1.15;
          group.add(ring);
          topHeight = depth * 1.45 + 0.12;

          const badge = createFloatingLabelSprite(THREE, ln.label, "", palette);
          badge.position.set(0, topHeight + 0.48, 0);
          group.add(badge);
        }
        // 4. Decision Diamond
        else if (ln.shape === "diamond" || ln.role === "decision") {
          const depth = baseDepth;
          const shape = makeDiamondShape(nw, nh);
          const geo = new THREE.ExtrudeGeometry(shape, {
            depth,
            bevelEnabled: true,
            bevelThickness: 0.08,
            bevelSize: 0.06,
            bevelSegments: 3,
          });
          geo.rotateX(-Math.PI / 2);
          mesh = new THREE.Mesh(geo, bodyMat);
          mesh.position.y = 0.04;

          const topPlateGeo = new THREE.PlaneGeometry(nw * 0.62, nh * 0.62);
          const topPlate = new THREE.Mesh(topPlateGeo, new THREE.MeshBasicMaterial({ map: tex }));
          topPlate.rotation.x = -Math.PI / 2;
          topPlate.position.y = depth + 0.13;
          group.add(topPlate);
          topHeight = depth + 0.18;

          const sub = meta.active_condition ? String(meta.active_condition) : "Decision Gate";
          const badge = createFloatingLabelSprite(THREE, ln.label, sub, palette);
          badge.position.set(0, topHeight + 0.56, 0);
          group.add(badge);
        }
        // 5. Standard / Rounded / Terminal Slabs
        else {
          const depth = baseDepth;
          const cornerR = ln.shape === "round" || ln.role === "terminal" ? Math.min(nw, nh) * 0.42 : 0.18;
          const shape = makeRoundedRectShape(nw, nh, cornerR);
          const geo = new THREE.ExtrudeGeometry(shape, {
            depth,
            bevelEnabled: true,
            bevelThickness: 0.07,
            bevelSize: 0.05,
            bevelSegments: 3,
          });
          geo.rotateX(-Math.PI / 2);
          mesh = new THREE.Mesh(geo, bodyMat);
          mesh.position.y = 0.04;

          const topGeo = new THREE.PlaneGeometry(nw * 0.94, nh * 0.9);
          const topPlane = new THREE.Mesh(topGeo, new THREE.MeshBasicMaterial({ map: tex }));
          topPlane.rotation.x = -Math.PI / 2;
          topPlane.position.y = depth + 0.12;
          group.add(topPlane);
          topHeight = depth + 0.16;

          const badge = createFloatingLabelSprite(THREE, ln.label, "", palette);
          badge.position.set(0, topHeight + 0.48, 0);
          group.add(badge);
        }

        if (mesh) {
          mesh.castShadow = true;
          mesh.receiveShadow = true;
          mesh.userData = { nodeId: ln.id };
          if (mesh.parent !== group) group.add(mesh);
        }

        // Selection halo ring
        const haloGeo = new THREE.RingGeometry(Math.max(nw, nh) * 0.56, Math.max(nw, nh) * 0.64, 36);
        const haloMat = new THREE.MeshBasicMaterial({
          color: new THREE.Color(theme?.accent || "#2563eb"),
          side: THREE.DoubleSide,
          transparent: true,
          opacity: 0.9,
        });
        const halo = new THREE.Mesh(haloGeo, haloMat);
        halo.rotation.x = -Math.PI / 2;
        halo.position.y = 0.03;
        halo.visible = selectedNodeIdRef.current === ln.id;
        group.userData.halo = halo;
        group.add(halo);

        // Sequence lifelines
        if (layout.is_sequence) {
          const [lx, lzTop] = to3D(ln.cx, ln.y + ln.h);
          const [, lzBot] = to3D(ln.cx, layout.lifeline_bottom);
          const lifeLen = Math.max(0.5, lzBot - lzTop);
          const lifeGeo = new THREE.CylinderGeometry(0.035, 0.035, lifeLen, 8);
          const lifeMat = new THREE.MeshStandardMaterial({
            color: new THREE.Color(theme?.border || "#94a3b8"),
            transparent: true,
            opacity: 0.75,
          });
          const life = new THREE.Mesh(lifeGeo, lifeMat);
          life.rotation.x = Math.PI / 2;
          life.position.set(lx, 0.18, (lzTop + lzBot) / 2);
          scene.add(life);
        }

        group.traverse((obj) => {
          obj.userData.nodeId = ln.id;
        });

        scene.add(group);
        nodeMeshes.push(group);
        nodeGroupMap.set(ln.id, group);
      });

      // Build 3D Edges & Semantic Flow Particles
      const edgeFlows = [];
      const packetGeo = new THREE.SphereGeometry(0.11, 14, 14);

      layout.edges.forEach((pe, idx) => {
        if (!pe.points || pe.points.length < 2) return;
        const eMeta = pe.metadata || {};
        const isSkip = eMeta.connection_type === "skip" || pe.curve_type === "skip";
        const colHex = getEdgeColor(pe, theme);
        const edgeMat = new THREE.MeshStandardMaterial({
          color: new THREE.Color(colHex),
          roughness: 0.35,
          metalness: 0.2,
        });

        const pts3 = pe.points.map((pt, pIdx) => {
          const [ex, ez] = to3D(pt[0], pt[1]);
          let arch = pIdx === 0 || pIdx === pe.points.length - 1 ? 0.35 : 0.65;
          if (isSkip) arch = pIdx === 0 || pIdx === pe.points.length - 1 ? 0.8 : 2.15;
          return new THREE.Vector3(ex, arch, ez);
        });

        if (pts3.length === 2) {
          const mid = new THREE.Vector3().addVectors(pts3[0], pts3[1]).multiplyScalar(0.5);
          mid.y = isSkip ? 2.15 : 0.62 + (idx % 3) * 0.08;
          pts3.splice(1, 0, mid);
        }

        const curve = new THREE.CatmullRomCurve3(pts3);
        if (pe.style === "dashed" || isSkip) {
          const segs = 16;
          for (let s = 0; s < segs; s += 2) {
            const pA = curve.getPoint(s / segs);
            const pB = curve.getPoint(Math.min(1, (s + 1) / segs));
            const segCurve = new THREE.LineCurve3(pA, pB);
            const segGeo = new THREE.TubeGeometry(segCurve, 2, 0.042, 8, false);
            scene.add(new THREE.Mesh(segGeo, edgeMat));
          }
        } else {
          const tubeGeo = new THREE.TubeGeometry(curve, 32, 0.048, 8, false);
          scene.add(new THREE.Mesh(tubeGeo, edgeMat));
        }

        const tip = curve.getPoint(0.98);
        const tangent = curve.getTangent(0.98).normalize();
        const coneGeo = new THREE.ConeGeometry(0.14, 0.34, 12);
        const cone = new THREE.Mesh(coneGeo, edgeMat);
        cone.position.copy(tip);
        cone.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), tangent);
        scene.add(cone);

        if (pe.style === "bidirectional") {
          const startPt = curve.getPoint(0.02);
          const startTan = curve.getTangent(0.02).normalize().negate();
          const cone2 = new THREE.Mesh(coneGeo, edgeMat);
          cone2.position.copy(startPt);
          cone2.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), startTan);
          scene.add(cone2);
        }

        const lblTxt = eMeta.relationship_name
          ? `${eMeta.cardinality || "1:N"} ${eMeta.relationship_name}`
          : pe.label;
        if (lblTxt) {
          const [lx, lz] = to3D(pe.label_pos[0], pe.label_pos[1]);
          const sprite = createEdgeLabelSprite(THREE, lblTxt, theme, colHex);
          const edgeElevation = isSkip ? 2.48 : 1.02 + (idx % 2) * 0.14;
          sprite.position.set(lx, edgeElevation, lz);
          scene.add(sprite);
        }

        const packetMat = new THREE.MeshStandardMaterial({
          color: new THREE.Color(colHex),
          emissive: new THREE.Color(colHex),
          emissiveIntensity: 0.9,
        });
        const packet = new THREE.Mesh(packetGeo, packetMat);
        scene.add(packet);
        edgeFlows.push({ curve, packet, phase: (idx * 0.27) % 1 });
      });

      const fitCamera = (preset = "iso") => {
        const diagW = Math.max(8, layout.width * SCALE + 2.5);
        const diagH = Math.max(6, layout.height * SCALE + 2.5);
        const halfFov = (camera.fov * Math.PI) / 360;
        const aspect = Math.max(0.6, camera.aspect || 1.4);
        const distV = (diagH / 2 + 1.8 * depthScale) / Math.tan(halfFov);
        const distH = (diagW / 2) / (Math.tan(halfFov) * aspect);
        const span = Math.max(distV, distH, 10) * 1.16;
        controls.maxDistance = Math.max(160, span * 3.5);
        controls.target.set(0, 0.45, 0);
        if (preset === "top") {
          camera.position.set(0, span * 1.12, 0.01);
        } else if (preset === "front") {
          camera.position.set(0, span * 0.34, span * 1.05);
        } else {
          camera.position.set(span * 0.48, span * 0.66, span * 0.86);
        }
        controls.update();
      };

      const zoomBy = (factor) => {
        const offset = new THREE.Vector3().subVectors(camera.position, controls.target);
        const nextLen = Math.min(controls.maxDistance, Math.max(controls.minDistance, offset.length() * factor));
        offset.setLength(nextLen);
        camera.position.copy(controls.target).add(offset);
        controls.update();
      };

      fitCamera("iso");
      stateRef.current = { camera, controls, renderer, scene, fitCamera, zoomBy };

      if (scrollable && scrollWrapRef.current) {
        const sw = scrollWrapRef.current;
        requestAnimationFrame(() => {
          sw.scrollLeft = Math.max(0, (sw.scrollWidth - sw.clientWidth) / 2);
          sw.scrollTop = Math.max(0, (sw.scrollHeight - sw.clientHeight) / 2);
        });
      }

      // Raycasting
      const raycaster = new THREE.Raycaster();
      const pointer = new THREE.Vector2();
      let downPos = { x: 0, y: 0 };

      const onPointerDown = (e) => {
        downPos = { x: e.clientX, y: e.clientY };
      };

      const getHitNodeId = (e) => {
        const rect = renderer.domElement.getBoundingClientRect();
        pointer.x = ((e.clientX - rect.left) / rect.width) * 2 - 1;
        pointer.y = -((e.clientY - rect.top) / rect.height) * 2 + 1;
        raycaster.setFromCamera(pointer, camera);
        const hits = raycaster.intersectObjects(nodeMeshes, true);
        return hits.length ? hits[0].object.userData?.nodeId || null : null;
      };

      const onPointerMove = (e) => {
        const hitId = getHitNodeId(e);
        setHoveredId(hitId);
        renderer.domElement.style.cursor = hitId ? "pointer" : "grab";
      };

      const onPointerUp = (e) => {
        const moved = Math.hypot(e.clientX - downPos.x, e.clientY - downPos.y);
        if (moved > 5) return;
        const hitId = getHitNodeId(e);
        if (onSelectNode) onSelectNode(hitId);
      };

      renderer.domElement.addEventListener("pointerdown", onPointerDown);
      renderer.domElement.addEventListener("pointermove", onPointerMove);
      renderer.domElement.addEventListener("pointerup", onPointerUp);

      const handleResize = () => {
        if (!container) return;
        const w = container.clientWidth || 800;
        const hgt = container.clientHeight || 580;
        camera.aspect = w / hgt;
        camera.updateProjectionMatrix();
        renderer.setSize(w, hgt);
      };
      window.addEventListener("resize", handleResize);
      let resizeObs = null;
      if (typeof ResizeObserver !== "undefined" && container) {
        resizeObs = new ResizeObserver(handleResize);
        resizeObs.observe(container);
      }

      const clock = new THREE.Clock();
      const animate = () => {
        if (disposed) return;
        animId = requestAnimationFrame(animate);
        const dt = clock.getDelta();
        const elapsed = clock.getElapsedTime();

        controls.autoRotate = autoOrbitRef.current;
        controls.autoRotateSpeed = 1.4;
        controls.update();

        nodeGroupMap.forEach((grp, id) => {
          const isSel = id === selectedNodeIdRef.current;
          const targetY = isSel ? 0.18 : 0;
          grp.position.y += (targetY - grp.position.y) * Math.min(1, dt * 8);
          if (grp.userData.halo) {
            grp.userData.halo.visible = isSel;
          }
        });

        edgeFlows.forEach((ef) => {
          ef.packet.visible = showFlowRef.current;
          if (showFlowRef.current) {
            const t = (elapsed * 0.34 + ef.phase) % 1;
            ef.packet.position.copy(ef.curve.getPoint(t));
          }
        });

        renderer.render(scene, camera);
      };
      animate();

      cleanupFn = () => {
        cancelAnimationFrame(animId);
        window.removeEventListener("resize", handleResize);
        if (resizeObs) resizeObs.disconnect();
        renderer.domElement.removeEventListener("pointerdown", onPointerDown);
        renderer.domElement.removeEventListener("pointermove", onPointerMove);
        renderer.domElement.removeEventListener("pointerup", onPointerUp);
        controls.dispose();
        disposeThreeScene(scene, renderer);
      };
    }

    initThree();

    return () => {
      disposed = true;
      cancelAnimationFrame(animId);
      if (cleanupFn) cleanupFn();
    };
  }, [diagram, theme, uiTheme, depthScale, scrollable]);

  const handleSnapshot = () => {
    const renderer = stateRef.current.renderer;
    if (!renderer) return;
    const url = renderer.domElement.toDataURL("image/png");
    const filename = `${(diagram?.title || "diagram").toLowerCase().replace(/\s+/g, "_")}_3d.png`;
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    a.click();
    onSnapshotExport?.(filename);
  };

  const canvasW = scrollable && diagram?.layout
    ? Math.max(1220, Math.round(diagram.layout.width * 1.15))
    : null;
  const canvasH = scrollable && diagram?.layout
    ? Math.max(760, Math.round(diagram.layout.height * 1.45))
    : null;

  const selMeta = selectedNode?.metadata || {};
  const isSelectedCnn = !!selMeta.layer_type;

  return h(
    "div",
    { className: "viewport-3d-wrap" },
    h(
      "div",
      {
        ref: scrollWrapRef,
        className: scrollable ? "viewport-3d-scroll" : "viewport-3d-static",
      },
      h("div", {
        ref: mountRef,
        className: "viewport-3d-canvas",
        style: scrollable
          ? { width: `${canvasW}px`, height: `${canvasH}px` }
          : { width: "100%", height: "100%" },
      })
    ),

    // Top 3D Controls HUD
    h(
      "div",
      { className: "hud-top-bar" },
      h(
        "div",
        { className: "hud-group" },
        h("span", { className: "badge badge-accent" }, `🧊 ${modeNote}`),
        h("button", { className: "btn btn-sm", onClick: () => stateRef.current.fitCamera?.("iso") }, "Isometric"),
        h("button", { className: "btn btn-sm", onClick: () => stateRef.current.fitCamera?.("top") }, "Top-Down"),
        h("button", { className: "btn btn-sm", onClick: () => stateRef.current.fitCamera?.("front") }, "Elevation"),
        h("button", { className: "btn btn-sm", title: "Zoom out", onClick: () => stateRef.current.zoomBy?.(1.18) }, "－"),
        h("button", { className: "btn btn-sm", title: "Zoom in", onClick: () => stateRef.current.zoomBy?.(0.84) }, "＋")
      ),
      h(
        "div",
        { className: "hud-group" },
        h(
          "button",
          {
            className: `btn btn-sm ${autoOrbit ? "btn-primary" : ""}`,
            onClick: () => setAutoOrbit((v) => !v),
          },
          autoOrbit ? "⏸ Auto-Orbit" : "▶ Auto-Orbit"
        ),
        h(
          "button",
          {
            className: `btn btn-sm ${showFlow ? "btn-primary" : ""}`,
            onClick: () => setShowFlow((v) => !v),
          },
          showFlow ? "⚡ Flow On" : "⚡ Flow Off"
        ),
        h(
          "label",
          { style: { display: "flex", alignItems: "center", gap: "6px", fontSize: "0.75rem", fontWeight: 600, padding: "0 4px" } },
          "Depth",
          h("input", {
            type: "range",
            min: "0.4",
            max: "2.0",
            step: "0.2",
            value: depthScale,
            onChange: (e) => setDepthScale(parseFloat(e.target.value)),
            style: { width: "68px" },
          })
        ),
        h("button", { className: "btn btn-sm", onClick: handleSnapshot }, "📸 3D PNG")
      )
    ),

    // Bottom Left Controls Hint
    h(
      "div",
      { className: "hud-bottom-hint", style: scrollable ? { bottom: "18px" } : undefined },
      hoveredId
        ? `Hovering ${hoveredId} · Click to inspect details`
        : scrollable
        ? "Scrollbars / Wheel: Scroll Horizontally & Vertically · Drag: Orbit 3D · ＋/－: Zoom · Click node to inspect"
        : "Left-drag: Orbit 3D · Right-drag: Pan · Scroll: Zoom · Click any 3D node to inspect"
    ),

    // Selected Node / CNN Layer / ER Entity Inspector HUD
    selectedNode &&
      h(
        "div",
        { className: "hud-inspector" },
        h(
          "div",
          { style: { display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "8px" } },
          h("strong", { style: { fontSize: "0.88rem" } }, isSelectedCnn ? `${selectedNode.label} (${selectedNode.id})` : `Node ${selectedNode.id}`),
          h(
            "button",
            {
              className: "btn btn-sm",
              style: { padding: "2px 8px" },
              onClick: () => onSelectNode && onSelectNode(null),
            },
            "✕"
          )
        ),

        isSelectedCnn
          ? h(
              "div",
              { style: { display: "flex", flexDirection: "column", gap: "6px", fontSize: "0.78rem" } },
              h("div", null, h("strong", null, "Layer Type: "), selMeta.display_type || selMeta.layer_type),
              h("div", null, h("strong", null, "Input Tensor: "), selMeta.input_shape_str),
              h("div", null, h("strong", null, "Output Tensor: "), selMeta.output_shape_str),
              h("div", null, h("strong", null, "Parameters: "), Number(selMeta.params_count || 0).toLocaleString()),
              selMeta.kernel_size && h("div", null, h("strong", null, "Kernel / Stride: "), `${selMeta.kernel_size}×${selMeta.kernel_size}, s=${selMeta.stride ?? 1}, pad=${selMeta.padding ?? "same"}`),
              selMeta.activation && selMeta.activation !== "None" && h("div", null, h("strong", null, "Activation: "), selMeta.activation),
              h("div", null, h("strong", null, "Operation: "), selMeta.operation),
              h("div", { style: { color: "var(--text-secondary)", lineHeight: 1.4, marginTop: "2px" } }, selMeta.explanation)
            )
          : h(
              "div",
              { style: { display: "flex", flexDirection: "column", gap: "8px" } },
              h("div", null,
                h("label", { className: "label" }, "Label"),
                h("input", {
                  className: "input",
                  value: editLabel,
                  onChange: (e) => setEditLabel(e.target.value),
                })
              ),
              !selectedNode.shape?.startsWith("er_") &&
                h(
                  "div",
                  { style: { display: "grid", gridTemplateColumns: "1fr 1fr", gap: "6px" } },
                  h("div", null,
                    h("label", { className: "label" }, "Shape"),
                    h(
                      "select",
                      { className: "select", value: editShape, onChange: (e) => setEditShape(e.target.value) },
                      ["rect", "round", "diamond", "cylinder", "er_entity", "class_box", "actor", "layer"].map((s) =>
                        h("option", { key: s, value: s }, s)
                      )
                    )
                  ),
                  h("div", null,
                    h("label", { className: "label" }, "Role"),
                    h(
                      "select",
                      { className: "select", value: editRole, onChange: (e) => setEditRole(e.target.value) },
                      ["process", "terminal", "decision", "data", "actor", "layer"].map((r) =>
                        h("option", { key: r, value: r }, r)
                      )
                    )
                  )
                ),
              selectedNode.attributes?.length > 0 &&
                h(
                  "div",
                  { style: { fontSize: "0.75rem", color: "var(--text-secondary)", lineHeight: 1.45 } },
                  h("strong", null, "Attributes: "),
                  selectedNode.attributes.join(", ")
                ),
              selMeta.conditions?.length > 0 &&
                h(
                  "div",
                  { style: { fontSize: "0.75rem", color: "var(--text-secondary)" } },
                  h("strong", null, "Active Gate Condition: "),
                  selMeta.active_condition
                ),
              onQuickEditNode &&
                h(
                  "button",
                  {
                    className: "btn btn-primary btn-sm",
                    onClick: () =>
                      onQuickEditNode(selectedNode.id, {
                        label: editLabel.trim() || selectedNode.label,
                        shape: editShape,
                        role: editRole,
                      }),
                  },
                  "Apply to 3D & Code"
                )
            )
      )
  );
}

// Pure-Canvas 3D Isometric Fallback (activates only if Three.js CDN is unreachable offline)
function initFallbackIsometric3D(container, diagram, theme, uiTheme, onSelectNode) {
  const canvas = document.createElement("canvas");
  container.innerHTML = "";
  container.appendChild(canvas);
  const ctx = canvas.getContext("2d");
  const layout = diagram.layout;
  const isDark = uiTheme === "Dark";

  let yaw = 0.65;
  let pitch = 0.58;
  let zoom = 1.0;
  let dragging = false;
  let lastX = 0;
  let lastY = 0;
  let anim = 0;

  const resize = () => {
    canvas.width = container.clientWidth || 800;
    canvas.height = container.clientHeight || 580;
  };
  resize();

  const project = (x, y, z) => {
    const cx = x * Math.cos(yaw) - z * Math.sin(yaw);
    const cz = x * Math.sin(yaw) + z * Math.cos(yaw);
    const cy = y * Math.cos(pitch) - cz * Math.sin(pitch);
    const scale = Math.min(canvas.width, canvas.height) / 30 * zoom;
    return [canvas.width / 2 + cx * scale, canvas.height / 2 - cy * scale, cz];
  };

  const render = (t) => {
    ctx.fillStyle = isDark ? "#080d1a" : "#eef3fa";
    ctx.fillRect(0, 0, canvas.width, canvas.height);

    const nodes3D = layout.nodes.map((n) => {
      const wx = (n.cx - layout.width / 2) * SCALE;
      const wz = (n.cy - layout.height / 2) * SCALE;
      const [sx, sy, depth] = project(wx, 0.4, wz);
      return { n, wx, wz, sx, sy, depth };
    });
    nodes3D.sort((a, b) => a.depth - b.depth);

    layout.edges.forEach((e, idx) => {
      if (!e.points || e.points.length < 2) return;
      ctx.strokeStyle = getEdgeColor(e, theme);
      ctx.lineWidth = 2;
      ctx.beginPath();
      e.points.forEach((pt, i) => {
        const wx = (pt[0] - layout.width / 2) * SCALE;
        const wz = (pt[1] - layout.height / 2) * SCALE;
        const [sx, sy] = project(wx, 0.4, wz);
        if (i === 0) ctx.moveTo(sx, sy);
        else ctx.lineTo(sx, sy);
      });
      ctx.stroke();

      const p0 = e.points[0];
      const p1 = e.points[e.points.length - 1];
      const f = ((t * 0.0004) + idx * 0.25) % 1;
      const mx = (p0[0] + (p1[0] - p0[0]) * f - layout.width / 2) * SCALE;
      const mz = (p0[1] + (p1[1] - p0[1]) * f - layout.height / 2) * SCALE;
      const [fx, fy] = project(mx, 0.45, mz);
      ctx.fillStyle = theme?.accent || "#38bdf8";
      ctx.beginPath();
      ctx.arc(fx, fy, 4, 0, Math.PI * 2);
      ctx.fill();
    });

    nodes3D.forEach(({ n, wx, wz }) => {
      const pal = getNodePalette(n, theme);
      const hw = Math.max(0.8, (n.w * SCALE) / 2);
      const hh = Math.max(0.5, (n.h * SCALE) / 2);
      const topPts = [
        project(wx - hw, 0.65, wz - hh),
        project(wx + hw, 0.65, wz - hh),
        project(wx + hw, 0.65, wz + hh),
        project(wx - hw, 0.65, wz + hh),
      ];
      const botPts = [
        project(wx - hw, 0, wz - hh),
        project(wx + hw, 0, wz - hh),
        project(wx + hw, 0, wz + hh),
        project(wx - hw, 0, wz + hh),
      ];

      ctx.fillStyle = pal.stroke;
      for (let i = 0; i < 4; i++) {
        const j = (i + 1) % 4;
        ctx.beginPath();
        ctx.moveTo(topPts[i][0], topPts[i][1]);
        ctx.lineTo(topPts[j][0], topPts[j][1]);
        ctx.lineTo(botPts[j][0], botPts[j][1]);
        ctx.lineTo(botPts[i][0], botPts[i][1]);
        ctx.closePath();
        ctx.fill();
      }

      ctx.fillStyle = pal.fill;
      ctx.strokeStyle = pal.stroke;
      ctx.lineWidth = 2;
      ctx.beginPath();
      topPts.forEach((p, i) => (i === 0 ? ctx.moveTo(p[0], p[1]) : ctx.lineTo(p[0], p[1])));
      ctx.closePath();
      ctx.fill();
      ctx.stroke();

      const [cx, cy] = project(wx, 0.68, wz);
      ctx.fillStyle = pal.text;
      ctx.font = "bold 12px Inter, sans-serif";
      ctx.textAlign = "center";
      ctx.fillText(n.label, cx, cy);
    });

    anim = requestAnimationFrame(render);
  };
  anim = requestAnimationFrame(render);

  canvas.addEventListener("pointerdown", (e) => { dragging = true; lastX = e.clientX; lastY = e.clientY; });
  window.addEventListener("pointermove", (e) => {
    if (!dragging) return;
    yaw += (e.clientX - lastX) * 0.008;
    pitch = Math.max(0.2, Math.min(1.4, pitch + (e.clientY - lastY) * 0.008));
    lastX = e.clientX; lastY = e.clientY;
  });
  window.addEventListener("pointerup", () => { dragging = false; });
  canvas.addEventListener("wheel", (e) => {
    e.preventDefault();
    zoom = Math.max(0.4, Math.min(2.5, zoom * (e.deltaY < 0 ? 1.1 : 0.9)));
  }, { passive: false });
  window.addEventListener("resize", resize);

  return () => {
    cancelAnimationFrame(anim);
    window.removeEventListener("resize", resize);
  };
}
