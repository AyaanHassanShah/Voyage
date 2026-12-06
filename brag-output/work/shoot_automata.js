// Screenshots of the real LR automata drawn by the interface's Tables tab (python voy.py --ui),
// at 2x: the LR(0) automaton of G1 (the expression grammar) and the canonical LR(1) and
// LALR(1) automata of G5. Also prints the summary lines the tab shows (states, merges).
const fs = require("fs");
const path = require("path");
const puppeteer = require("puppeteer-core");

const CHROME = "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const OUT = path.join(__dirname, "shots");
const pause = (ms) => new Promise((r) => setTimeout(r, ms));

async function build(page, grammar, method) {
  await page.evaluate((g, m) => {
    const panel = Array.from(document.querySelectorAll(".panel")).find((p) => !p.classList.contains("hidden"));
    const [grammarSelect, methodSelect] = panel.querySelectorAll(".grammar-controls select");
    grammarSelect.value = g;
    methodSelect.value = m;
    methodSelect.dispatchEvent(new Event("change"));
  }, grammar, method);
  await pause(1500);
}

async function shootAutomaton(page, file) {
  // The automaton's zoom box is the one inside the LR section, under "Automaton".
  const info = await page.evaluate(() => {
    const heading = Array.from(document.querySelectorAll("h4")).find((h) => h.textContent.startsWith("Automaton"));
    const box = heading.nextElementSibling;
    box.scrollIntoView({ block: "start" });
    const section = heading.closest("details");
    const notes = Array.from(section.querySelectorAll("p.summary, p.note")).slice(0, 2).map((p) => p.textContent);
    const svg = box.querySelector("svg");
    return { notes, width: svg.getAttribute("width"), height: svg.getAttribute("height") };
  });
  await pause(400);
  const box = await page.evaluateHandle(() =>
    Array.from(document.querySelectorAll("h4")).find((h) => h.textContent.startsWith("Automaton")).nextElementSibling);
  await box.screenshot({ path: path.join(OUT, file + ".png") });
  console.log(file, JSON.stringify(info));
}

(async () => {
  const browser = await puppeteer.launch({ executablePath: CHROME, headless: "new",
    args: ["--force-color-profile=srgb", "--hide-scrollbars"] });
  const page = await browser.newPage();
  await page.emulateMediaFeatures([{ name: "prefers-color-scheme", value: "dark" }]);
  await page.setViewport({ width: 1920, height: 1080, deviceScaleFactor: 2 });
  await page.goto("http://127.0.0.1:8765/", { waitUntil: "networkidle0" });
  await page.evaluate(() => Array.from(document.querySelectorAll("button.tab")).find((b) => b.textContent.trim() === "Tables").click());
  await pause(1500);
  for (const [grammar, method, file] of [["G1", "lr0", "auto_g1_lr0"], ["G5", "clr", "auto_g5_clr"],
                                         ["G5", "lalr", "auto_g5_lalr"]]) {
    await build(page, grammar, method);
    // Fit the drawing to the panel width with the interface's own button.
    await page.evaluate(() => {
      const heading = Array.from(document.querySelectorAll("h4")).find((h) => h.textContent.startsWith("Automaton"));
      const fit = Array.from(heading.nextElementSibling.querySelectorAll("button")).find((b) => b.textContent === "fit");
      if (fit) fit.click();
    });
    await pause(500);
    await shootAutomaton(page, file);
  }
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
