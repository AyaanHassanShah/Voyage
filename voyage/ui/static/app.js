/* Voyage interface: starts the page and connects the editor, the buttons and the tabs.
 *
 * Run and Compile send the program to POST /compile (Compile skips the VM run) and keep
 * the JSON answer as `current`. A tab is drawn only when it is shown, and only once per
 * answer, so large programs stay fast: switching tabs reuses what was drawn. The Errors
 * tab shows a count; error lines are marked in the editor's gutter. The examples list
 * comes from GET /examples and fills both the editor and the input box.
 */
"use strict";

(function (Voy) {
  const u = Voy.util;
  const el = u.el;
  const TABS = [
    ["output", "Output"], ["errors", "Errors"], ["tokens", "Tokens"], ["parse", "Parse"],
    ["ast", "AST"], ["symbols", "Symbols"], ["dag", "DAG"], ["sdt", "SDT"], ["tac", "TAC"],
    ["optimization", "Optimization"], ["asm", "Target code"], ["tables", "Tables"]];
  const STARTER = "-- Write a Voyage program here, or pick an example above.\n" +
                  "launch\n  int n.\n  listen n.\n  beam 'square of', n, 'is', n * n.\nhalt\n";

  let current = null;         // the last /compile answer
  let version = 0;            // increases with every answer
  const drawn = {};           // tab name -> the version it was drawn for
  const panels = {};
  const buttons = {};
  let active = "output";

  function byId(id) { return document.getElementById(id); }

  function setStatus(text, cls) {
    const status = byId("status");
    status.textContent = text;
    status.className = "status " + (cls || "");
  }

  function show(name) {
    active = name;
    TABS.forEach(function (tab) {
      const isActive = tab[0] === name;
      panels[tab[0]].classList.toggle("hidden", !isActive);
      buttons[tab[0]].classList.toggle("active", isActive);
      buttons[tab[0]].setAttribute("aria-selected", isActive ? "true" : "false");
    });
    draw(name);
  }

  function draw(name) {
    const panel = panels[name];
    if (name === "tables") { Voy.tables.render(panel); return; }
    if (drawn[name] === version) return;
    drawn[name] = version;
    u.clear(panel);
    if (current === null) {
      panel.appendChild(el("p", {class: "empty", text: "Press Run (or Ctrl+Enter in the editor) to compile the program."}));
      return;
    }
    Voy.views[name](panel, current);
  }

  function updateBadge() {
    const count = current === null ? 0 : current.diagnostics.length;
    buttons.errors.textContent = count > 0 ? "Errors (" + count + ")" : "Errors";
    buttons.errors.classList.toggle("has-errors", count > 0);
  }

  function compile(run) {
    const body = {source: Voy.editor.getText(), input: byId("input").value,
                  regs: Number(byId("regs").value), optimize: byId("optimize").checked, run: run};
    setStatus(run ? "compiling and running…" : "compiling…", "busy");
    byId("run").disabled = true;
    byId("compile").disabled = true;
    const started = Date.now();
    u.postJson("/compile", body).then(function (reply) {
      byId("run").disabled = false;
      byId("compile").disabled = false;
      if (!reply.ok) {
        setStatus("error: " + reply.data.error, "bad");
        return;
      }
      current = reply.data;
      version += 1;
      const seconds = ((Date.now() - started) / 1000).toFixed(2);
      const good = current.status === "ok";
      setStatus(current.status + ", exit code " + current.exit_code + " (" + seconds + " s)",
                good ? "good" : "bad");
      Voy.editor.setErrorLines(current.diagnostics.map(function (d) { return d.line; }));
      updateBadge();
      let next = active;
      if (!good && current.status === "compile error") next = "errors";
      else if (run && (active === "errors" || active === "tables")) next = "output";
      show(next);
      if (!good && current.diagnostics.length > 0) {
        const first = current.diagnostics[0];
        Voy.editor.jumpTo(first.line, first.col);
      }
    });
  }

  function loadExamples() {
    const select = byId("examples");
    u.getJson("/examples").then(function (reply) {
      if (!reply.ok) { setStatus(reply.data.error, "bad"); return; }
      const examples = reply.data.examples;
      examples.forEach(function (example, index) {
        select.appendChild(el("option", {value: index, text: example.name}));
      });
      select.addEventListener("change", function () {
        if (select.value === "") return;
        const example = examples[Number(select.value)];
        Voy.editor.setText(example.source);
        byId("input").value = example.input;
        setStatus("loaded " + example.name, "");
      });
    });
  }

  function buildTabs() {
    const bar = byId("tabs");
    const area = byId("panels");
    TABS.forEach(function (tab) {
      buttons[tab[0]] = el("button", {class: "tab", role: "tab", text: tab[1],
                                      onclick: function () { show(tab[0]); }});
      panels[tab[0]] = el("div", {class: "panel hidden", role: "tabpanel"});
      bar.appendChild(buttons[tab[0]]);
      area.appendChild(panels[tab[0]]);
    });
  }

  function start() {
    const regs = byId("regs");
    for (let n = 2; n <= 8; n += 1) {
      regs.appendChild(el("option", {value: n, text: String(n), selected: n === 4 ? true : null}));
    }
    Voy.editor.init(byId("editor"), function () { compile(true); });
    Voy.editor.setText(STARTER);
    byId("input").value = "7\n";
    byId("run").addEventListener("click", function () { compile(true); });
    byId("compile").addEventListener("click", function () { compile(false); });
    buildTabs();
    show("output");
    loadExamples();
  }

  document.addEventListener("DOMContentLoaded", start);
})(window.Voy);
