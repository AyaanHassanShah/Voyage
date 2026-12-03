/* Voyage interface: the source editor with line numbers and syntax highlighting.
 *
 * A transparent <textarea> lies exactly on top of a <pre> that shows the same text in
 * colour; both use the same font, padding and line height, and the <pre> follows the
 * textarea's scrolling. The colouring follows Voyage's lexical rules (SPEC section 3):
 * `--` comments, 'strings', `characters`, numbers (3.14 is real, 5. is 5 then a dot),
 * keywords, the five type names, on/off and the built-in size. Errors mark their lines
 * in the gutter; jumping to a diagnostic selects its position and highlights the line.
 */
"use strict";

(function (Voy) {
  const el = Voy.util.el;
  const KEYWORDS = new Set([
    "launch", "halt", "mission", "land", "if", "then", "elif", "else", "end", "orbit",
    "from", "to", "by", "while", "again", "times", "eject", "skip", "aim", "hit", "miss",
    "beam", "listen", "and", "or", "not", "in", "on", "off", "int", "real", "chr", "str",
    "bit", "swap"]);
  const TYPES = new Set(["int", "real", "chr", "str", "bit"]);
  const LITERALS = new Set(["on", "off"]);
  const LINE_HEIGHT = 20;   // must equal --line-height in style.css
  const PADDING = 8;        // must equal the editor padding in style.css

  let textarea, highlight, codePre, mark, gutter;
  let errorLines = new Set();
  let onRun = function () {};

  function escapeHtml(text) {
    return text.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  }

  function isDigit(ch) { return ch >= "0" && ch <= "9"; }
  function isWordStart(ch) { return /[A-Za-z_]/.test(ch); }
  function isWordChar(ch) { return /[A-Za-z0-9_]/.test(ch); }

  function endOfLine(text, i) {
    const newline = text.indexOf("\n", i);
    return newline < 0 ? text.length : newline;
  }

  // A literal ends at its closing quote, or (unterminated) at the end of the line.
  function endOfQuoted(text, i, quote) {
    let j = i + 1;
    while (j < text.length && text[j] !== "\n") {
      if (text[j] === "\\" && j + 1 < text.length && text[j + 1] !== "\n") j += 2;
      else if (text[j] === quote) return j + 1;
      else j += 1;
    }
    return j;
  }

  function endOfNumber(text, i) {
    let j = i;
    while (j < text.length && isDigit(text[j])) j += 1;
    if (text[j] === "." && isDigit(text[j + 1] || "")) {
      j += 1;
      while (j < text.length && isDigit(text[j])) j += 1;
    }
    return j;
  }

  function wordClass(word) {
    if (TYPES.has(word)) return "tk-type";
    if (LITERALS.has(word)) return "tk-literal";
    if (KEYWORDS.has(word)) return "tk-keyword";
    if (word === "size") return "tk-builtin";
    return "";
  }

  // The text as HTML with <span class="tk-..."> around every coloured piece.
  function highlightHtml(text) {
    let html = "";
    let i = 0;
    while (i < text.length) {
      const ch = text[i];
      let j = i + 1;
      let cls = "";
      if (ch === "-" && text[i + 1] === "-") {
        j = endOfLine(text, i);
        cls = "tk-comment";
      } else if (ch === "'" || ch === "`") {
        j = endOfQuoted(text, i, ch);
        cls = ch === "'" ? "tk-string" : "tk-char";
      } else if (isDigit(ch)) {
        j = endOfNumber(text, i);
        cls = "tk-number";
      } else if (isWordStart(ch)) {
        while (j < text.length && isWordChar(text[j])) j += 1;
        cls = wordClass(text.slice(i, j));
      }
      const piece = escapeHtml(text.slice(i, j));
      html += cls ? '<span class="' + cls + '">' + piece + "</span>" : piece;
      i = j;
    }
    // A final newline needs a character after it, or the <pre> is one line short.
    return html + " ";
  }

  function render() {
    const text = textarea.value;
    codePre.innerHTML = highlightHtml(text);
    const count = text.split("\n").length;
    let numbers = "";
    for (let line = 1; line <= count; line += 1) {
      const cls = errorLines.has(line) ? ' class="error-line"' : "";
      numbers += "<span" + cls + ">" + line + "</span>\n";
    }
    gutter.innerHTML = numbers;
    syncScroll();
  }

  function syncScroll() {
    highlight.scrollTop = textarea.scrollTop;
    highlight.scrollLeft = textarea.scrollLeft;
    gutter.scrollTop = textarea.scrollTop;
  }

  function onKeyDown(event) {
    if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
      event.preventDefault();
      onRun();
    } else if (event.key === "Tab" && !event.shiftKey) {
      event.preventDefault();   // two spaces, the indentation of the examples
      textarea.setRangeText("  ", textarea.selectionStart, textarea.selectionEnd, "end");
      render();
    }
  }

  function init(container, runCallback) {
    onRun = runCallback;
    gutter = el("pre", {class: "gutter", "aria-hidden": "true"});
    codePre = el("pre", {class: "hl-pre"});
    mark = el("div", {class: "line-mark hidden"});
    highlight = el("div", {class: "highlight", "aria-hidden": "true"}, [mark, codePre]);
    textarea = el("textarea", {class: "source", spellcheck: "false", wrap: "off",
                               autocapitalize: "off", autocomplete: "off",
                               "aria-label": "Voyage source"});
    textarea.addEventListener("input", function () { hideMark(); render(); });
    textarea.addEventListener("scroll", syncScroll);
    textarea.addEventListener("keydown", onKeyDown);
    container.appendChild(gutter);
    container.appendChild(el("div", {class: "code-area"}, [highlight, textarea]));
    render();
  }

  function hideMark() { mark.classList.add("hidden"); }

  function setText(text) {
    textarea.value = text;
    errorLines = new Set();
    hideMark();
    textarea.scrollTop = 0;
    render();
  }

  function getText() { return textarea.value; }

  function setErrorLines(lines) {
    errorLines = new Set(lines.filter(function (line) { return line > 0; }));
    render();
  }

  // Put the caret at line:col, highlight that line and scroll it into the middle.
  function jumpTo(line, col) {
    if (!line || line < 1) return;
    const lines = textarea.value.split("\n");
    const target = Math.min(line, lines.length);
    let offset = 0;
    for (let index = 0; index < target - 1; index += 1) offset += lines[index].length + 1;
    const column = Math.max(1, Math.min(col || 1, lines[target - 1].length + 1));
    textarea.focus();
    textarea.setSelectionRange(offset + column - 1, offset + column - 1);
    mark.style.top = (PADDING + (target - 1) * LINE_HEIGHT) + "px";
    mark.classList.remove("hidden");
    textarea.scrollTop = Math.max(0, (target - 1) * LINE_HEIGHT - textarea.clientHeight / 2);
    syncScroll();
  }

  Voy.editor = {init: init, getText: getText, setText: setText,
                setErrorLines: setErrorLines, jumpTo: jumpTo, highlightHtml: highlightHtml};
})(window.Voy);
