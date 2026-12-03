/* Voyage interface: small helpers shared by every other script.
 *
 * Every script adds its part to the global object `Voy` (no modules, no libraries, so
 * the page works offline from the files in this folder). Here: building HTML and SVG
 * elements, tables, JSON requests, text width for drawings, and a zoom/scroll box.
 */
"use strict";
window.Voy = window.Voy || {};

(function (Voy) {
  const SVG_NS = "http://www.w3.org/2000/svg";
  const CHAR_WIDTH = 7.2;   // 12px monospace, the font of every drawing

  // el("td", {class: "x", text: "hi", onclick: f}, [child, ...])
  function el(tag, attrs, children) {
    const node = document.createElement(tag);
    applyAttrs(node, attrs || {});
    (children || []).forEach(function (child) {
      if (child === null || child === undefined) return;
      node.appendChild(typeof child === "string" ? document.createTextNode(child) : child);
    });
    return node;
  }

  function applyAttrs(node, attrs) {
    Object.keys(attrs).forEach(function (key) {
      const value = attrs[key];
      if (value === null || value === undefined || value === false) return;
      if (key === "text") node.textContent = value;
      else if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
      else node.setAttribute(key, value === true ? "" : String(value));
    });
  }

  function svg(tag, attrs, children) {
    const node = document.createElementNS(SVG_NS, tag);
    applyAttrs(node, attrs || {});
    (children || []).forEach(function (child) { if (child) node.appendChild(child); });
    return node;
  }

  function clear(node) {
    while (node.firstChild) node.removeChild(node.firstChild);
    return node;
  }

  // A table; each cell is a string, a Node, or {text, class} for a styled cell.
  function table(headers, rows, rowAttrs) {
    const head = el("tr", {}, headers.map(function (h) { return el("th", {text: h}); }));
    const body = rows.map(function (row, index) {
      const attrs = rowAttrs ? rowAttrs(index) : {};
      return el("tr", attrs, row.map(function (cell) {
        if (cell instanceof Node) return el("td", {}, [cell]);
        if (cell !== null && typeof cell === "object") {
          return el("td", {class: cell.class, title: cell.title, text: cell.text});
        }
        return el("td", {text: cell === null || cell === undefined ? "" : String(cell)});
      }));
    });
    return el("div", {class: "table-wrap"},
              [el("table", {class: "grid"}, [el("thead", {}, [head]), el("tbody", {}, body)])]);
  }

  // POST a JSON body; resolves to {ok, status, data}. Network failures become ok=false.
  function postJson(url, body) {
    return fetch(url, {method: "POST", headers: {"Content-Type": "application/json"},
                       body: JSON.stringify(body)})
      .then(readJson)
      .catch(function (error) { return networkFailure(error); });
  }

  function getJson(url) {
    return fetch(url).then(readJson).catch(function (error) { return networkFailure(error); });
  }

  function readJson(response) {
    return response.json().then(function (data) {
      return {ok: response.ok, status: response.status, data: data};
    });
  }

  function networkFailure(error) {
    return {ok: false, status: 0,
            data: {error: "cannot reach the Voyage server (is `python voy.py --ui` still " +
                          "running?): " + error}};
  }

  function textWidth(text) {
    return String(text).length * CHAR_WIDTH;
  }

  // A scrollable box around an SVG drawing with zoom buttons. The SVG keeps its
  // viewBox; zooming changes its width and height, so the browser scrolls it.
  function zoomBox(drawing, naturalWidth, naturalHeight) {
    let scale = 1;
    const view = el("div", {class: "zoom-view"}, [drawing]);
    function apply() {
      drawing.setAttribute("width", Math.max(1, naturalWidth * scale));
      drawing.setAttribute("height", Math.max(1, naturalHeight * scale));
      label.textContent = Math.round(scale * 100) + "%";
    }
    function zoom(factor) {
      scale = Math.min(4, Math.max(0.1, scale * factor));
      apply();
    }
    function fit() {
      const available = view.clientWidth - 16;
      scale = available > 0 ? Math.min(1, available / naturalWidth) : 1;
      apply();
    }
    const label = el("span", {class: "zoom-label"});
    const bar = el("div", {class: "zoom-bar"}, [
      el("button", {text: "−", title: "zoom out", onclick: function () { zoom(1 / 1.25); }}),
      label,
      el("button", {text: "+", title: "zoom in", onclick: function () { zoom(1.25); }}),
      el("button", {text: "fit", title: "fit the width", onclick: fit}),
      el("button", {text: "100%", onclick: function () { scale = 1; apply(); }}),
    ]);
    apply();
    return el("div", {class: "zoom-box"}, [bar, view]);
  }

  // A collapsible section: <details><summary>title</summary>content</details>
  function section(title, content, open) {
    return el("details", {class: "section", open: open ? true : null},
              [el("summary", {text: title})].concat(content));
  }

  // Buttons that show one of several views; choices = [[button text, element], ...].
  function switcher(panel, choices) {
    const views = choices.map(function (choice) { return choice[1]; });
    const bar = el("div", {class: "toggle"});
    choices.forEach(function (choice, index) {
      bar.appendChild(el("button", {text: choice[0], class: index === 0 ? "on" : null,
        onclick: function (event) {
          views.forEach(function (view) { view.classList.toggle("hidden", view !== choice[1]); });
          Array.prototype.forEach.call(bar.children, function (b) {
            b.classList.toggle("on", b === event.target);
          });
        }}));
      if (index > 0) choice[1].classList.add("hidden");
    });
    panel.appendChild(bar);
    views.forEach(function (view) { panel.appendChild(view); });
  }

  function pre(lines, cls) {
    return el("pre", {class: cls || "code", text: lines.join("\n")});
  }

  Voy.util = {el: el, svg: svg, clear: clear, table: table, postJson: postJson,
              getJson: getJson, textWidth: textWidth, zoomBox: zoomBox,
              section: section, pre: pre, switcher: switcher, CHAR_WIDTH: CHAR_WIDTH};
})(window.Voy);
