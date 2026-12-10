/* The map of Europe: province shapes, unit and centre spots and labels come from the API (GET /maps/{id}/image);
   this file colours them by owner, draws units and orders, and turns clicks into choices among the API's legal
   orders. Order texts are read only to draw them (who goes where), never to judge them: the engine does that. */
"use strict";

const BoardMap = (() => {
  const NS = "http://www.w3.org/2000/svg";
  const R = 12;                                                        // unit size, in map units
  const COLOURS = { AUSTRIA: "#c0392b", ENGLAND: "#5b3fa0", FRANCE: "#2f78c4", GERMANY: "#4d4d4d",
                    ITALY: "#2e8b3e", RUSSIA: "#9aa0a6", TURKEY: "#d4a017" };
  const colour = (power) => COLOURS[power] || "#999";

  function svgEl(tag, attrs = {}, text) {
    const e = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
    if (text !== undefined) e.textContent = text;
    return e;
  }

  /* "A VEN - TRI", "A ROM S A VEN - TRI", "F ION C A TUN - NAP", "A VEN H", "A TRI R ALB", "F NAP B", "A VIE D" */
  function readOrder(text) {
    const t = text.replace(/ VIA$/, "").split(" ");
    const at = (t[1] || "").slice(0, 3);
    if (t[2] === "-" || t[2] === "R") return { kind: "move", from: at, to: (t[3] || "").slice(0, 3) };
    if (t[2] === "S" || t[2] === "C") {
      const whom = (t[4] || "").slice(0, 3), to = t[5] === "-" ? (t[6] || "").slice(0, 3) : null;
      return { kind: t[2] === "S" ? "support" : "convoy", from: at, whom, to };
    }
    if (t[2] === "H") return { kind: "hold", from: at };
    if (t[2] === "B") return { kind: "build", from: at, unit: t[0] };
    if (t[2] === "D") return { kind: "disband", from: at };
    return null;
  }

  function defs(svg) {
    const d = svgEl("defs");
    for (const [name, c] of Object.entries({ ...COLOURS, NONE: "#999", FAILED: "#d32f2f" })) {
      const m = svgEl("marker", { id: `head-${name}`, viewBox: "0 0 10 10", refX: 7, refY: 5, markerWidth: 4, markerHeight: 4, orient: "auto-start-reverse" });
      m.append(svgEl("path", { d: "M0,0 L10,5 L0,10 z", fill: c }));
      d.append(m);
    }
    const shadow = svgEl("filter", { id: "shadow", x: "-50%", y: "-50%", width: "200%", height: "200%" });
    shadow.append(svgEl("feDropShadow", { dx: 1.5, dy: 1.5, stdDeviation: 1.2, "flood-opacity": 0.5 }));
    d.append(shadow);
    svg.append(d);
  }

  /* model: { image, owner: {prov: power}, units: [{unit, power}], arrows: [{order, power, failed}], selected, targets: Set,
              names: {prov: name}, me: power }; on: { unit(loc), province(prov) } */
  function draw(svg, model, on) {
    const img = model.image;
    const spot = (loc) => img.units[loc] || img.units[loc.slice(0, 3)];
    svg.replaceChildren();
    svg.setAttribute("viewBox", img.view_box.join(" "));
    defs(svg);
    const unitAt = Object.fromEntries(model.units.map((u) => [u.unit.slice(2, 5), u]));

    const land = svgEl("g", { class: "shapes" });
    for (const s of img.shapes) {
      const owner = s.province && model.owner[s.province];                 // owner of the province's supply centre
      const u = s.province && unitAt[s.province];
      const tint = owner || (u && s.kind !== "sea" ? u.power : null);       // else: whoever stands there
      const cls = `shape kind-${s.kind}${s.province && model.targets.has(s.province) ? " target" : ""}${owner ? " owned" : tint ? " occupied" : ""}`;
      const p = svgEl("path", { d: s.d, class: cls, ...(tint ? { style: `--owner:${colour(tint)}` } : {}) });
      if (s.province) {
        const centre = s.province in img.centres
          ? `, supply centre ${owner ? "of " + owner : "(unowned)"}; it changes hands after the autumn moves` : "";
        p.append(svgEl("title", {}, `${model.names[s.province] || s.province}${centre}${u ? "; " + u.unit + " of " + u.power : ""}`));
        p.addEventListener("click", () => on.province(s.province));
      }
      land.append(p);
    }
    svg.append(land);

    const labels = svgEl("g", { class: "labels" });
    for (const l of img.labels) labels.append(svgEl("text", { x: l.x, y: l.y, class: l.small ? "label small" : "label" }, l.text));
    svg.append(labels);

    const centres = svgEl("g", { class: "centres" });
    for (const [prov, [x, y]] of Object.entries(img.centres)) {
      const owner = model.owner[prov];
      centres.append(svgEl("circle", { cx: x, cy: y, r: 6, class: "centre", fill: owner ? colour(owner) : "#fff" }));
    }
    svg.append(centres);

    const arrows = svgEl("g", { class: "arrows" });
    const line = (a, b, attrs, cut = R + 4) => {
      const [x1, y1] = spot(a), [x2, y2] = spot(b);
      const d = Math.hypot(x2 - x1, y2 - y1) || 1, ux = (x2 - x1) / d, uy = (y2 - y1) / d;
      arrows.append(svgEl("line", { x1: x1 + ux * R, y1: y1 + uy * R, x2: x2 - ux * cut, y2: y2 - uy * cut, ...attrs }));
    };
    for (const a of model.arrows) {
      const o = readOrder(a.order);
      if (!o || !spot(o.from)) continue;
      const c = a.failed ? "#d32f2f" : colour(a.power), head = `url(#head-${a.failed ? "FAILED" : COLOURS[a.power] ? a.power : "NONE"})`;
      const base = { stroke: c, "stroke-linecap": "round", class: a.failed ? "failed" : "" };
      if (o.kind === "move" && spot(o.to)) line(o.from, o.to, { ...base, "stroke-width": 6, "marker-end": head });
      else if (o.kind === "support" && o.to && spot(o.to)) line(o.from, o.to, { ...base, "stroke-width": 4, "stroke-dasharray": "10 7", "marker-end": head });
      else if (o.kind === "support" && spot(o.whom)) line(o.from, o.whom, { ...base, "stroke-width": 4, "stroke-dasharray": "10 7" }, R + 8);
      else if (o.kind === "convoy" && spot(o.whom)) line(o.from, o.whom, { ...base, "stroke-width": 4, "stroke-dasharray": "2 8" }, R + 8);
      else if (["hold", "build", "disband"].includes(o.kind)) {
        const [x, y] = spot(o.from);
        arrows.append(svgEl("circle", { cx: x, cy: y, r: R + 7, fill: "none", stroke: c, "stroke-width": 4,
          "stroke-dasharray": o.kind === "disband" ? "4 4" : o.kind === "build" ? "12 5" : "none" }));
      }
    }
    svg.append(arrows);

    const units = svgEl("g", { class: "units" });
    for (const u of model.units) {
      const at = spot(u.unit.slice(2));
      if (!at) continue;
      const [x, y] = at, loc = u.unit.slice(2, 5), fleet = u.unit[0] === "F";
      const g = svgEl("g", { class: `unit${u.power === model.me ? " mine" : ""}${model.selected === loc ? " selected" : ""}`,
                             transform: `translate(${x},${y})`, filter: "url(#shadow)" });
      g.append(fleet ? svgEl("path", { d: `M${-R - 3},${-R * 0.55} L${R + 3},${-R * 0.55} L${R - 2},${R * 0.75} L${-R + 2},${R * 0.75} z`, fill: colour(u.power) })
                     : svgEl("circle", { r: R, fill: colour(u.power) }));
      g.append(svgEl("text", { y: 5, class: "unit-letter" }, fleet ? "F" : "A"));
      g.append(svgEl("title", {}, `${u.unit} (${u.power})`));
      g.addEventListener("click", (ev) => { ev.stopPropagation(); on.unit(loc); });
      units.append(g);
    }
    svg.append(units);
  }

  function legend(box) {
    box.replaceChildren(...Object.entries(COLOURS).map(([p, c]) => {
      const s = document.createElement("span");
      s.className = "swatch";
      s.style.setProperty("--c", c);
      s.textContent = p.charAt(0) + p.slice(1).toLowerCase();
      return s;
    }));
  }

  return { draw, legend, readOrder, colour };
})();
