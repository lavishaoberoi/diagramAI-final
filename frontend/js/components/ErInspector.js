// Professional ER Diagram Inspector (Entities, Attributes, Keys, Cardinalities & Plain-Language Relationship Explanations)
import { h } from "../utils.js";

function parseEndpointSpec(spec, fallbackMany, fallbackOpt) {
  if (!spec) return { many: fallbackMany, opt: fallbackOpt };
  const s = String(spec).trim().toUpperCase();
  if (["O<", "0..N", "0..M", "0..*", "ZERO_OR_MANY"].includes(s)) return { many: true, opt: true };
  if (["|<", "1..N", "1..M", "1..*", "ONE_OR_MANY", "M", "N"].includes(s)) return { many: true, opt: false };
  if (["O|", "0..1", "ZERO_OR_ONE"].includes(s)) return { many: false, opt: true };
  if (["||", "1", "1..1", "EXACTLY_ONE"].includes(s)) return { many: false, opt: false };
  return { many: fallbackMany, opt: fallbackOpt };
}

function describeEndpoint(many, opt) {
  if (many && opt) return { symbol: "O<", label: "Zero or many", part: "Optional" };
  if (many && !opt) return { symbol: "|<", label: "One or many", part: "Mandatory" };
  if (!many && opt) return { symbol: "O|", label: "Zero or one", part: "Optional" };
  return { symbol: "||", label: "Exactly one", part: "Mandatory" };
}

export function describeRelationship(edge, nodeMap) {
  const meta = edge.metadata || {};
  const card = String(meta.cardinality || "1:N").toUpperCase();
  const srcPart = String(meta.source_participation || "mandatory").toLowerCase();
  const dstPart = String(meta.target_participation || "optional").toLowerCase();
  const src = parseEndpointSpec(meta.source_cardinality, card.startsWith("M") || card.startsWith("N"), srcPart === "optional");
  const dst = parseEndpointSpec(meta.target_cardinality, card.endsWith("N") || card.endsWith("M"), dstPart === "optional");

  const srcDesc = describeEndpoint(src.many, src.opt);
  const dstDesc = describeEndpoint(dst.many, dst.opt);
  const srcName = nodeMap[edge.source]?.label || edge.source;
  const dstName = nodeMap[edge.target]?.label || edge.target;
  const relName = meta.relationship_name || edge.label || "relates to";

  const forward = `Each ${srcName} ${relName} ${dstDesc.label.toLowerCase()} ${dstName} (${dstDesc.symbol}).`;
  const backward = `Each ${dstName} belongs to ${srcDesc.label.toLowerCase()} ${srcName} (${srcDesc.symbol}).`;

  return {
    relName,
    card,
    srcName,
    dstName,
    srcDesc,
    dstDesc,
    explanation: `${forward} ${backward}`,
  };
}

function extractRows(node) {
  const metaList = node?.metadata?.attributes_meta;
  if (Array.isArray(metaList) && metaList.length) {
    return metaList.map((item) => {
      const kind = String(item.kind || "normal").toLowerCase();
      const isPk = kind === "pk" || kind === "pk/fk" || kind === "pk_fk" || !!item.is_pk;
      const isFk = kind === "fk" || kind === "pk/fk" || kind === "pk_fk" || !!item.is_fk;
      const badges = [];
      if (isPk && isFk) badges.push("PK/FK");
      else if (isPk) badges.push("PK");
      else if (isFk) badges.push("FK");
      if (item.unique || kind === "unique") badges.push("UQ");
      return {
        badges,
        name: item.name || "attr",
        dataType: item.data_type || "",
        nullable: !!item.nullable,
        description: item.description || "",
      };
    });
  }
  return (node?.attributes || []).map((raw) => {
    const txt = String(raw || "").trim();
    const upper = txt.toUpperCase();
    const badges = [];
    let rest = txt;
    if (upper.startsWith("PK/FK ") || upper.startsWith("PK,FK ")) {
      badges.push("PK/FK");
      rest = txt.slice(6).trim();
    } else if (upper.startsWith("PK ")) {
      badges.push("PK");
      rest = txt.slice(3).trim();
    } else if (upper.startsWith("FK ")) {
      badges.push("FK");
      rest = txt.slice(3).trim();
    } else if (upper.startsWith("UQ ")) {
      badges.push("UQ");
      rest = txt.slice(3).trim();
    }
    let nullable = false;
    if (rest.endsWith("?")) {
      nullable = true;
      rest = rest.slice(0, -1).trim();
    }
    const [name, dataType = ""] = rest.includes(":") ? rest.split(":", 2).map((s) => s.trim()) : [rest, ""];
    return { badges, name, dataType, nullable, description: "" };
  });
}

export function ErInspector({ diagram, selectedEntityId, selectedEdgeIdx, onSelectEntity, onSelectEdge, onClear }) {
  if (!diagram || diagram.diagram_type !== "Entity Relationship Diagram") return null;
  const nodes = diagram.nodes || [];
  const edges = diagram.edges || [];
  const nodeMap = Object.fromEntries(nodes.map((n) => [n.id, n]));

  const selectedEntity = selectedEntityId ? nodeMap[selectedEntityId] : null;
  const selectedEdge =
    selectedEdgeIdx !== null && selectedEdgeIdx !== undefined && edges[selectedEdgeIdx]
      ? edges[selectedEdgeIdx]
      : null;

  const connectedEdges = selectedEntity
    ? edges
        .map((e, idx) => ({ e, idx }))
        .filter(({ e }) => e.source === selectedEntity.id || e.target === selectedEntity.id)
    : [];

  return h(
    "div",
    { className: "card er-inspector-card", style: { marginTop: "12px", background: "var(--bg-subtle)" } },
    h(
      "div",
      { style: { display: "flex", justifyContent: "space-between", alignItems: "center", gap: "8px", flexWrap: "wrap", marginBottom: "10px" } },
      h("div", null,
        h("strong", { style: { fontSize: "0.9rem" } }, "ER Schema & Relationship Inspector"),
        h("div", { style: { fontSize: "0.74rem", color: "var(--text-muted)" } }, "Click any entity or relationship in the diagram or select below to inspect keys, types, and cardinalities.")
      ),
      (selectedEntity || selectedEdge) &&
        h("button", { className: "btn btn-sm", onClick: onClear }, "Clear Selection")
    ),

    // Quick-select chips
    h(
      "div",
      { style: { display: "flex", gap: "6px", flexWrap: "wrap", marginBottom: selectedEntity || selectedEdge ? "12px" : "0" } },
      nodes.map((n) =>
        h(
          "button",
          {
            key: n.id,
            className: `chip ${selectedEntityId === n.id ? "active" : ""}`,
            style: { fontSize: "0.73rem", padding: "4px 9px" },
            onClick: () => {
              onSelectEdge(null);
              onSelectEntity(n.id);
            },
          },
          `Entity: ${n.label}`
        )
      ),
      edges.map((e, idx) =>
        h(
          "button",
          {
            key: `rel-${idx}`,
            className: `chip ${selectedEdgeIdx === idx ? "active" : ""}`,
            style: { fontSize: "0.73rem", padding: "4px 9px" },
            onClick: () => {
              onSelectEntity(null);
              onSelectEdge(idx);
            },
          },
          `${nodeMap[e.source]?.label || e.source} → ${nodeMap[e.target]?.label || e.target} (${e.metadata?.relationship_name || e.label})`
        )
      )
    ),

    // Entity Inspection View
    selectedEntity &&
      (() => {
        const rows = extractRows(selectedEntity);
        const pkList = rows.filter((r) => r.badges.some((b) => b.includes("PK"))).map((r) => r.name);
        const fkList = rows.filter((r) => r.badges.some((b) => b.includes("FK"))).map((r) => r.name);
        return h(
          "div",
          { style: { display: "flex", flexDirection: "column", gap: "10px" } },
          h(
            "div",
            { style: { display: "flex", gap: "8px", alignItems: "center", flexWrap: "wrap" } },
            h("strong", { style: { fontSize: "0.95rem" } }, selectedEntity.label),
            h("span", { className: "badge badge-accent" }, selectedEntity.metadata?.weak ? "Weak Entity" : "Strong Entity"),
            pkList.length > 0 && h("span", { className: "badge" }, `PK: ${pkList.join(", ")}`),
            fkList.length > 0 && h("span", { className: "badge" }, `FK: ${fkList.join(", ")}`)
          ),
          h(
            "div",
            { style: { overflowX: "auto" } },
            h(
              "table",
              { className: "er-attr-table" },
              h("thead", null,
                h("tr", null,
                  h("th", null, "Key"),
                  h("th", null, "Attribute"),
                  h("th", null, "Type"),
                  h("th", null, "Nullability"),
                  h("th", null, "Description")
                )
              ),
              h(
                "tbody",
                null,
                rows.map((r, i) =>
                  h(
                    "tr",
                    { key: i },
                    h("td", null, r.badges.length ? r.badges.join(", ") : "—"),
                    h("td", { style: { fontWeight: r.badges.length ? 700 : 500 } }, r.name),
                    h("td", { style: { fontFamily: "var(--font-mono)", fontSize: "0.75rem" } }, r.dataType || "—"),
                    h("td", null, r.nullable ? "NULL" : "NOT NULL"),
                    h("td", { style: { color: "var(--text-secondary)" } }, r.description || "—")
                  )
                )
              )
            )
          ),
          connectedEdges.length > 0 &&
            h(
              "div",
              null,
              h("div", { style: { fontSize: "0.76rem", fontWeight: 700, marginBottom: "6px" } }, "Connected Entities & Cardinalities"),
              h(
                "div",
                { style: { display: "flex", gap: "6px", flexWrap: "wrap" } },
                connectedEdges.map(({ e, idx }) => {
                  const info = describeRelationship(e, nodeMap);
                  const otherId = e.source === selectedEntity.id ? e.target : e.source;
                  const otherName = nodeMap[otherId]?.label || otherId;
                  return h(
                    "button",
                    {
                      key: idx,
                      className: "btn btn-sm",
                      onClick: () => {
                        onSelectEntity(null);
                        onSelectEdge(idx);
                      },
                    },
                    `${info.srcDesc.symbol} ${info.relName} ${info.dstDesc.symbol} · ${otherName} (${info.card})`
                  );
                })
              )
            )
        );
      })(),

    // Relationship Inspection View
    selectedEdge &&
      (() => {
        const info = describeRelationship(selectedEdge, nodeMap);
        return h(
          "div",
          { style: { display: "flex", flexDirection: "column", gap: "8px" } },
          h(
            "div",
            { style: { display: "flex", gap: "8px", alignItems: "center", flexWrap: "wrap" } },
            h("strong", { style: { fontSize: "0.95rem" } }, `Relationship: ${info.relName}`),
            h("span", { className: "badge badge-accent" }, info.card)
          ),
          h(
            "div",
            { style: { display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))", gap: "8px", fontSize: "0.8rem" } },
            h("div", null, h("strong", null, "Source Entity: "), info.srcName),
            h("div", null, h("strong", null, "Source Endpoint: "), `${info.srcDesc.symbol} · ${info.srcDesc.label} (${info.srcDesc.part})`),
            h("div", null, h("strong", null, "Target Entity: "), info.dstName),
            h("div", null, h("strong", null, "Target Endpoint: "), `${info.dstDesc.symbol} · ${info.dstDesc.label} (${info.dstDesc.part})`)
          ),
          h("p", { style: { margin: 0, fontSize: "0.82rem", color: "var(--text-secondary)" } }, info.explanation)
        );
      })()
  );
}
