/* Voyage interface: the Symbols, AST and DAG tabs (Phase 4), each showing its final
 * result only.
 *
 * Symbols: one table per scope with the Lecture 10 attributes (name, type, type
 * expression, size, scope, address, lines of declaration and usage); click a row to find
 * the declaration. AST: the lecture-style syntax tree drawn top-down. DAG: the finished
 * DAG of every expression (shaded nodes are shared; dashed arrows point to symbol-table
 * entries).
 */
"use strict";

(function (Voy) {
  const u = Voy.util;
  const el = u.el;
  const SYMBOL_COLUMNS = ["Name", "Type", "Type expression", "Size", "Scope", "Address",
                          "Line of declaration", "Lines of usage"];

  function jump(line, col) { Voy.editor.jumpTo(line, col); }

  function notRun(panel, what) {
    panel.appendChild(el("p", {class: "empty", text: "No " + what + ": an earlier phase " +
                                                     "reported errors (see the Errors tab)."}));
  }

  // --- symbols ----------------------------------------------------------------------------
  function scopesInOrder(scope, list) {
    list.push(scope);
    scope.children.forEach(function (child) { scopesInOrder(child, list); });
    return list;
  }

  function renderSymbols(panel, result) {
    if (result.symbols === null) { notRun(panel, "symbol tables"); return; }
    scopesInOrder(result.symbols, []).forEach(function (scope) {
      panel.appendChild(el("h4", {text: scope.title}));
      if (scope.symbols.length === 0) {
        panel.appendChild(el("p", {class: "empty", text: "(no names)"}));
        return;
      }
      panel.appendChild(u.table(SYMBOL_COLUMNS, scope.symbols.map(function (s) {
        return SYMBOL_COLUMNS.map(function (column) { return s.entry[column]; });
      }), function (i) {
        const s = scope.symbols[i];
        return s.line > 0 ? {class: "clickable", onclick: function () { jump(s.line, 1); }} : {};
      }));
    });
  }

  // --- AST --------------------------------------------------------------------------------
  function lectureTree(node) {
    return {label: node.label, cls: "lecture " + node.kind, children: node.children.map(lectureTree)};
  }

  function renderAst(panel, result) {
    if (result.syntax_tree === null) { notRun(panel, "syntax tree"); return; }
    const drawing = Voy.graph.tree(lectureTree(result.syntax_tree), 12);
    panel.appendChild(u.zoomBox(drawing.svg, drawing.width, drawing.height));
  }

  // --- DAG --------------------------------------------------------------------------------
  function renderDags(panel, result) {
    if (result.dags === null) { notRun(panel, "DAGs"); return; }
    if (result.dags.length === 0) {
      panel.appendChild(el("p", {class: "empty", text: "No expressions with operators."}));
      return;
    }
    result.dags.forEach(function (dag) {
      const drawing = Voy.graph.dag(dag);
      panel.appendChild(el("h4", {text: dag.heading}));
      panel.appendChild(u.zoomBox(drawing.svg, drawing.width, drawing.height));
    });
  }

  Voy.views = Voy.views || {};
  Voy.views.symbols = renderSymbols;
  Voy.views.ast = renderAst;
  Voy.views.dag = renderDags;
})(window.Voy);
