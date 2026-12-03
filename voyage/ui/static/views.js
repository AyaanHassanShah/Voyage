/* Voyage interface: the tabs that show one compilation (Symbols, AST and DAG are in
 * views_front.js; the grammar toolkit is in tables.js).
 *
 * Every tab shows the final result of its phase directly: the token table, the parse
 * tree, the annotated syntax trees, the TAC and its tables, the original and optimized
 * TAC side by side with the final flow graph, and the final target code. The steps that
 * lead there stay in the command-line flags and the report. Each `render(panel, result)`
 * fills a tab from the JSON object of `voyage/ui/export.py`; a key that is null means
 * its phase did not run (an earlier phase had errors), and the tab says so.
 */
"use strict";

(function (Voy) {
  const u = Voy.util;
  const el = u.el;

  function jump(line, col) { Voy.editor.jumpTo(line, col); }

  function notRun(panel, what) {
    panel.appendChild(el("p", {class: "empty", text: "No " + what + ": an earlier phase " +
                                                     "reported errors (see the Errors tab)."}));
  }

  function zoomed(drawing) {
    return u.zoomBox(drawing.svg, drawing.width, drawing.height);
  }

  // --- output and errors ------------------------------------------------------------------
  function diagnosticItem(d) {
    const where = d.line > 0 ? "line " + d.line + (d.col > 0 ? ", col " + d.col : "") : "no position";
    return el("li", {class: "diagnostic", tabindex: 0,
                     onclick: function () { jump(d.line, d.col); },
                     onkeydown: function (e) { if (e.key === "Enter") jump(d.line, d.col); }},
              [el("span", {class: "code", text: d.code}), el("span", {class: "where", text: where}),
               el("span", {class: "message", text: d.message}),
               el("span", {class: "phase", text: d.phase})]);
  }

  function renderOutput(panel, result) {
    const run = result.run;
    if (run === null) {
      const why = result.phases.indexOf("code generation") >= 0
        ? "compiled without errors (press Run to execute it)"
        : "not run: " + result.status + " (see the Errors tab)";
      panel.appendChild(el("p", {class: "summary " + result.status.replace(/ /g, "-"), text: why}));
      return;
    }
    panel.appendChild(el("pre", {class: "output", text: run.output === "" ? "(no output)" : run.output}));
    if (run.truncated) {
      panel.appendChild(el("p", {class: "note", text: "The output was cut after 200,000 characters."}));
    }
    panel.appendChild(el("p", {class: "summary " + result.status.replace(/ /g, "-"),
                               text: "exit code " + result.exit_code}));
  }

  function renderErrors(panel, result) {
    if (result.diagnostics.length === 0) {
      panel.appendChild(el("p", {class: "empty", text: "No errors."}));
      return;
    }
    panel.appendChild(el("ul", {class: "diagnostics"}, result.diagnostics.map(diagnosticItem)));
  }

  // --- tokens and parse tree --------------------------------------------------------------
  function renderTokens(panel, result) {
    if (result.tokens === null) { notRun(panel, "token table"); return; }
    const rows = result.tokens.map(function (t, i) {
      const value = t.value === null ? "" : JSON.stringify(t.value);
      return [i + 1, t.kind, t.lexeme, value, t.line, t.col];
    });
    panel.appendChild(u.table(["#", "kind", "lexeme", "value", "line", "col"], rows, function (i) {
      const t = result.tokens[i];
      return {class: "clickable", onclick: function () { jump(t.line, t.col); }};
    }));
  }

  function parseNode(node) {
    let cls = node.children.length === 0 ? "leaf" : "inner";
    if (node.label === "eps" && node.children.length === 0) cls += " eps";
    return {label: node.label, cls: cls, children: node.children.map(parseNode)};
  }

  function renderParse(panel, result) {
    if (result.parse_tree === null) { notRun(panel, "parse tree"); return; }
    panel.appendChild(zoomed(Voy.graph.tree(parseNode(result.parse_tree))));
  }

  // --- SDT and TAC ------------------------------------------------------------------------
  // Each node shows its attributes, as in the lecture's annotated tree:
  // `E ①  E.place = T1   E.code = "T1 = b + c"` (terminals show the token only).
  function sdtTree(node) {
    return {label: node.title, cls: "lecture", children: node.children.map(sdtTree)};
  }

  function renderSdt(panel, result) {
    if (result.tac === null) { notRun(panel, "annotated syntax trees"); return; }
    let shown = 0;
    result.tac.sdt.forEach(function (group) {
      group.items.forEach(function (item) {
        if (item.tree === null) return;
        shown += 1;
        panel.appendChild(el("h4", {text: group.title + " " + item.heading}));
        panel.appendChild(zoomed(Voy.graph.tree(sdtTree(item.tree), 12)));
      });
    });
    if (shown === 0) panel.appendChild(el("p", {class: "empty", text: "No assignments to annotate."}));
  }

  function tableView(tables, key, headers) {
    const content = [];
    tables.forEach(function (part) {
      content.push(el("h4", {text: part.title}));
      content.push(u.table(headers, part[key].map(function (row) {
        return row.map(function (cell) { return {text: cell, class: "mono"}; });
      })));
    });
    return el("div", {}, content);
  }

  function renderTac(panel, result) {
    if (result.tac === null) { notRun(panel, "three-address code"); return; }
    const tac = result.tac;
    u.switcher(panel, [
      ["Listing", u.pre(tac.listing)],
      ["Quadruples", tableView(tac.tables, "quadruples", ["", "Operator", "Opr1", "Opr2", "Result"])],
      ["Triples", tableView(tac.tables, "triples", ["Statement No", "Operator", "Arg 1", "Arg 2"])],
      ["Indirect triples", tableView(tac.tables, "indirect",
        ["Sequence", "Statement No", "", "Statement No", "Operator", "Arg 1", "Arg 2"])]]);
  }

  // --- optimization -----------------------------------------------------------------------
  // Original and optimized TAC side by side, the same statement on the same row: removed
  // statements struck through on the left, new or changed ones highlighted on the right.
  function comparisonTable(func) {
    return u.table(["Original TAC", "Optimized TAC"], func.rows.map(function (row) {
      const left = row.kind === "removed" ? "mono removed" : "mono";
      const right = row.kind === "added" || row.kind === "changed" ? "mono " + row.kind : "mono";
      return [{text: row.before_text, class: left}, {text: row.after_text, class: right}];
    }));
  }

  function savedLine(before, after) {
    return before + " → " + after + " (saved " + (before - after) + ")";
  }

  function renderOptimization(panel, result) {
    const opt = result.optimization;
    if (opt === null) {
      const why = result.tac === null ? "an earlier phase reported errors" : "the optimizer is switched off";
      panel.appendChild(el("p", {class: "empty", text: "No optimization: " + why + "."}));
      return;
    }
    const total = opt.statistics.total;
    let summary = total.before + " → " + total.after + " statements (saved " +
                  (total.before - total.after) + ")";
    const executed = opt.statistics.executed;
    if (executed && executed.before !== null && executed.after !== null) {
      summary += "; executed on this input: " + savedLine(executed.before, executed.after);
    }
    panel.appendChild(el("p", {class: "summary", text: summary}));
    if (!opt.comparison) {
      // A server started before this page version sends no side-by-side rows.
      panel.appendChild(el("p", {class: "empty", text: "The server sent no side-by-side " +
        "code: stop it (Ctrl+C) and start it again with python voy.py --ui."}));
      return;
    }
    const graphs = {};
    (result.cfg || []).forEach(function (func) { graphs[func.name] = func; });
    opt.comparison.forEach(function (func) {
      panel.appendChild(el("h3", {text: func.header}));
      panel.appendChild(comparisonTable(func));
      if (graphs[func.name]) panel.appendChild(zoomed(Voy.graph.cfg(graphs[func.name])));
    });
  }

  // --- target code ------------------------------------------------------------------------
  function asmTable(func) {
    // The `%` comments: the statement an instruction starts (bold), or what it does.
    return u.table(["instruction", "cost", "% comment"], func.instructions.map(function (i) {
      const comment = {text: i.comment ? "% " + i.comment : "", class: i.source || i.label ? "mono bold" : "mono"};
      if (i.label) return [{text: i.text, class: "mono bold"}, "", comment];
      return [{text: "    " + i.text, class: "mono"}, i.cost, comment];
    }));
  }

  function renderAsm(panel, result) {
    const asm = result.asm;
    if (asm === null) { notRun(panel, "target code"); return; }
    panel.appendChild(el("p", {class: "summary", text: "Total cost: " + asm.after.total}));
    asm.after.functions.forEach(function (func) {
      panel.appendChild(el("h4", {text: func.name}));
      panel.appendChild(asmTable(func));
    });
  }

  // Symbols, AST and DAG are added by views_front.js, which is loaded after this file.
  Voy.views = {output: renderOutput, errors: renderErrors, tokens: renderTokens,
               parse: renderParse, sdt: renderSdt, tac: renderTac,
               optimization: renderOptimization, asm: renderAsm};
})(window.Voy);
