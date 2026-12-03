/* Voyage interface: drawings made of SVG: trees (AST, parse tree), DAGs and CFGs.
 *
 * Trees are drawn top-down: leaves are placed left to right, a parent is centred over
 * its first and last child, and a subtree is pushed right if it would overlap its left
 * neighbour on some level. DAGs are drawn in layers by the longest path from a root,
 * so an operand is always below every operator that uses it. A CFG is a column of
 * basic blocks in order: fall-through edges go straight down, jumps forward bend out to
 * the right, and back edges (loops) bend out to the left in red, labelled "back".
 * Every function returns {svg, width, height}; Voy.util.zoomBox adds zoom and scroll.
 */
"use strict";

(function (Voy) {
  const u = Voy.util;
  const NODE_HEIGHT = 24;
  const LEVEL = 56;
  const GAP = 14;
  const MARGIN = 16;
  let markerCount = 0;

  function arrowMarker(defs, cls) {
    markerCount += 1;
    const id = "voy-arrow-" + markerCount;
    defs.appendChild(u.svg("marker", {id: id, viewBox: "0 0 10 10", refX: 10, refY: 5,
                                      markerWidth: 7, markerHeight: 7, orient: "auto"},
                           [u.svg("path", {d: "M 0 0 L 10 5 L 0 10 z", class: cls})]));
    return "url(#" + id + ")";
  }

  function box(x, y, width, height, label, cls, title, radius) {
    const group = u.svg("g", {class: "node " + (cls || "")});
    if (title) group.appendChild(u.svg("title", {text: title}));
    group.appendChild(u.svg("rect", {x: x, y: y, width: width, height: height,
                                     rx: radius || 4}));
    group.appendChild(u.svg("text", {x: x + width / 2, y: y + height / 2 + 4,
                                     "text-anchor": "middle", text: label}));
    return group;
  }

  // --- trees ------------------------------------------------------------------------
  // `roots`: nodes {label, children, cls, title}. Several roots are drawn side by side;
  // `radius` rounds the boxes (12 for the lecture-style syntax trees).
  function forest(roots, radius) {
    const placed = [];
    const nextFree = [];   // per depth: the leftmost x where the next box may start
    let cursor = MARGIN;
    let deepest = 0;

    function shift(entry, dx) {
      entry.x += dx;
      entry.kids.forEach(function (kid) { shift(kid, dx); });
      nextFree[entry.depth] = Math.max(nextFree[entry.depth] || MARGIN,
                                       entry.x + entry.width / 2 + GAP);
    }

    function place(node, depth) {
      const entry = {node: node, depth: depth, width: u.textWidth(node.label) + 16,
                     x: 0, kids: []};
      placed.push(entry);
      deepest = Math.max(deepest, depth);
      const free = nextFree[depth] || MARGIN;
      if (!node.children || node.children.length === 0) {
        entry.x = Math.max(cursor, free) + entry.width / 2;
        cursor = entry.x + entry.width / 2 + GAP;
      } else {
        entry.kids = node.children.map(function (child) { return place(child, depth + 1); });
        entry.x = (entry.kids[0].x + entry.kids[entry.kids.length - 1].x) / 2;
        const lowest = free + entry.width / 2;
        if (entry.x < lowest) shift(entry, lowest - entry.x);
        cursor = Math.max(cursor, entry.x + entry.width / 2 + GAP);
      }
      nextFree[depth] = Math.max(nextFree[depth] || MARGIN, entry.x + entry.width / 2 + GAP);
      return entry;
    }

    roots.forEach(function (root) { place(root, 0); });
    let width = MARGIN;
    placed.forEach(function (entry) { width = Math.max(width, entry.x + entry.width / 2); });
    width += MARGIN;
    const height = MARGIN * 2 + deepest * LEVEL + NODE_HEIGHT;
    const drawing = u.svg("svg", {class: "drawing", viewBox: "0 0 " + width + " " + height});
    const edges = u.svg("g", {class: "edges"});
    const nodes = u.svg("g");
    placed.forEach(function (entry) {
      const top = MARGIN + entry.depth * LEVEL;
      entry.kids.forEach(function (kid) {
        edges.appendChild(u.svg("line", {x1: entry.x, y1: top + NODE_HEIGHT, x2: kid.x,
                                         y2: MARGIN + kid.depth * LEVEL, class: "edge"}));
      });
      nodes.appendChild(box(entry.x - entry.width / 2, top, entry.width, NODE_HEIGHT,
                            entry.node.label, entry.node.cls, entry.node.title, radius));
    });
    drawing.appendChild(edges);
    drawing.appendChild(nodes);
    return {svg: drawing, width: width, height: height};
  }

  // --- DAGs -------------------------------------------------------------------------
  function dag(data) {
    const depth = {};
    data.nodes.forEach(function (node) { depth[node.id] = 0; });
    // Longest path from a root: relax every edge until nothing changes (a DAG has no
    // cycles, so this stops after at most one round per node).
    for (let round = 0; round < data.nodes.length; round += 1) {
      let changed = false;
      data.edges.forEach(function (edge) {
        if (depth[edge.target] < depth[edge.source] + 1) {
          depth[edge.target] = depth[edge.source] + 1;
          changed = true;
        }
      });
      if (!changed) break;
    }
    const layers = [];
    data.nodes.forEach(function (node) {
      const layer = depth[node.id];
      (layers[layer] = layers[layer] || []).push(node);
    });
    const where = {};
    let width = 0;
    layers.forEach(function (layer, index) {
      let x = MARGIN;
      layer.forEach(function (node) {
        // Leaves are records `id | a` / `num | 4` (Lecture 10); others show the operator.
        const label = node.leaf_kind ? node.leaf_kind + " | " + node.leaf_value : node.operator;
        const w = u.textWidth(label) + 16;
        where[node.id] = {x: x, y: MARGIN + index * LEVEL, width: w, label: label, node: node};
        x += w + GAP * 2;
      });
      width = Math.max(width, x - GAP * 2 + MARGIN);
    });
    // The symbol-table entries that id leaves and [] nodes point to, in a row below.
    const entries = [];
    data.nodes.forEach(function (node) {
      const name = node.leaf_kind === "id" ? node.leaf_value : node.entry;
      if (name && entries.indexOf(name) < 0) entries.push(name);
    });
    const entryY = MARGIN + layers.length * LEVEL + 12;
    const entryAt = {};
    let entryX = MARGIN;
    entries.forEach(function (name) {
      const label = "entry " + name;
      entryAt[name] = {x: entryX, width: u.textWidth(label) + 16, label: label};
      entryX += entryAt[name].width + GAP * 2;
    });
    width = Math.max(width, entryX - GAP * 2 + MARGIN);
    const height = entries.length > 0 ? entryY + NODE_HEIGHT + MARGIN
                                      : MARGIN * 2 + (layers.length - 1) * LEVEL + NODE_HEIGHT;
    const drawing = u.svg("svg", {class: "drawing", viewBox: "0 0 " + width + " " + height});
    const defs = u.svg("defs");
    drawing.appendChild(defs);
    const marker = arrowMarker(defs, "arrow");
    const entryMarker = arrowMarker(defs, "arrow entry");
    data.nodes.forEach(function (node) {
      const name = node.leaf_kind === "id" ? node.leaf_value : node.entry;
      if (!name) return;
      const from = where[node.id];
      const to = entryAt[name];
      const x1 = from.x + from.width / 2;
      const y1 = from.y + NODE_HEIGHT;
      const x2 = to.x + to.width / 2;
      drawing.appendChild(u.svg("line", {x1: x1, y1: y1, x2: x2, y2: entryY, class: "edge entry",
                                         "marker-end": entryMarker}));
      drawing.appendChild(u.svg("text", {x: (x1 + x2) / 2 + 4, y: (y1 + entryY) / 2,
                                         class: "edge-label entry",
                                         text: "to entry for " + name}));
    });
    entries.forEach(function (name) {
      const place = entryAt[name];
      drawing.appendChild(box(place.x, entryY, place.width, NODE_HEIGHT, place.label, "entry",
                              "symbol-table entry of " + name));
    });
    const childCount = {};
    data.edges.forEach(function (e) { childCount[e.source] = (childCount[e.source] || 0) + 1; });
    data.edges.forEach(function (edge) {
      const from = where[edge.source];
      const to = where[edge.target];
      const x1 = from.x + from.width / 2;
      const y1 = from.y + NODE_HEIGHT;
      const x2 = to.x + to.width / 2;
      const y2 = to.y;
      drawing.appendChild(u.svg("line", {x1: x1, y1: y1, x2: x2, y2: y2, class: "edge",
                                         "marker-end": marker}));
      if (childCount[edge.source] > 1) {   // operand order matters for - / % < ...
        drawing.appendChild(u.svg("text", {x: (x1 * 2 + x2) / 3 + 4, y: (y1 * 2 + y2) / 3,
                                           class: "edge-label",
                                           text: String(edge.position + 1)}));
      }
    });
    Object.keys(where).forEach(function (id) {
      const place = where[id];
      let cls = place.node.shared ? "shared" : "";
      if (place.node.root) cls += " root";
      if (place.node.leaf_kind) cls += " record";
      const title = "node " + place.node.number + ": " + place.node.parents + " parent(s)" +
                    (place.node.shared ? ", shared" : "");
      drawing.appendChild(box(place.x, place.y, place.width, NODE_HEIGHT, place.label, cls,
                              title));
    });
    return {svg: drawing, width: width, height: height};
  }

  // --- control-flow graphs ------------------------------------------------------------
  function cfg(func) {
    const LINE = 16;
    const LANE = 14;
    const index = {};
    func.blocks.forEach(function (block, i) { index[block.name] = i; });
    let boxWidth = 0;
    const lines = func.blocks.map(function (block) {
      const text = [block.name + (block.reachable ? "" : "  (unreachable)")].concat(
        block.instructions.map(function (row) { return String(row.n).padStart(4) + "  " + row.text; }));
      text.forEach(function (line) { boxWidth = Math.max(boxWidth, u.textWidth(line) + 16); });
      return text;
    });
    const jumps = func.edges.filter(function (e) {
      return e.back || index[e.target] !== index[e.source] + 1;
    });
    const backCount = jumps.filter(function (e) { return e.back || index[e.target] <= index[e.source]; }).length;
    const forwardCount = jumps.length - backCount;
    const left = MARGIN + 20 + LANE * backCount;
    const tops = [];
    let y = MARGIN;
    lines.forEach(function (text) {
      tops.push(y);
      y += text.length * LINE + 12 + 36;
    });
    const width = left + boxWidth + 20 + LANE * forwardCount + MARGIN + 30;
    const height = y - 36 + MARGIN;
    const drawing = u.svg("svg", {class: "drawing", viewBox: "0 0 " + width + " " + height});
    const defs = u.svg("defs");
    drawing.appendChild(defs);
    const marker = arrowMarker(defs, "arrow");
    const backMarker = arrowMarker(defs, "arrow back");
    const boxHeight = function (i) { return lines[i].length * LINE + 12; };
    let backLane = 0;
    let forwardLane = 0;
    func.edges.forEach(function (edge) {
      const s = index[edge.source];
      const t = index[edge.target];
      const centre = left + boxWidth / 2;
      if (!edge.back && t === s + 1) {
        drawing.appendChild(u.svg("line", {x1: centre, y1: tops[s] + boxHeight(s), x2: centre,
                                           y2: tops[t], class: "edge", "marker-end": marker}));
        return;
      }
      const goesBack = edge.back || t <= s;
      const y1 = tops[s] + boxHeight(s) / 2;
      const y2 = tops[t] + 10;
      let path;
      let labelX;
      if (goesBack) {
        backLane += 1;
        const x = left - 20 - LANE * backLane;
        path = "M " + left + " " + y1 + " C " + x + " " + y1 + ", " + x + " " + y2 + ", " +
               left + " " + y2;
        labelX = x - 2;
      } else {
        forwardLane += 1;
        const edgeX = left + boxWidth;
        const x = edgeX + 20 + LANE * forwardLane;
        path = "M " + edgeX + " " + y1 + " C " + x + " " + y1 + ", " + x + " " + y2 + ", " +
               edgeX + " " + y2;
        labelX = x + 2;
      }
      drawing.appendChild(u.svg("path", {d: path, class: goesBack ? "edge back" : "edge",
                                         "marker-end": goesBack ? backMarker : marker}));
      if (edge.back) {
        drawing.appendChild(u.svg("text", {x: labelX, y: (y1 + y2) / 2, class: "edge-label back",
                                           "text-anchor": "middle", text: "back"}));
      }
    });
    func.blocks.forEach(function (block, i) {
      const group = u.svg("g", {class: "block" + (block.reachable ? "" : " unreachable")});
      group.appendChild(u.svg("rect", {x: left, y: tops[i], width: boxWidth,
                                       height: boxHeight(i), rx: 4}));
      lines[i].forEach(function (line, row) {
        group.appendChild(u.svg("text", {x: left + 8, y: tops[i] + 18 + row * LINE,
                                         class: row === 0 ? "block-name" : "", text: line}));
      });
      drawing.appendChild(group);
    });
    return {svg: drawing, width: width, height: height};
  }

  Voy.graph = {forest: forest, tree: function (root, radius) { return forest([root], radius); },
               dag: dag, cfg: cfg};
})(window.Voy);
