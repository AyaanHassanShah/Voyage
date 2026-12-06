// Screenshots of the real Voyage browser interface (python voy.py --ui), at 2x pixel density
// so the video can zoom in without blur. demo.voy for every phase; dag.voy (a common
// subexpression, b * -c twice) for the DAG tab. Drawings are fitted with the UI's own
// "fit" button where they are wider than the panel.
const fs = require("fs");
const path = require("path");
const puppeteer = require("puppeteer-core");

const CHROME = "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const OUT = path.join(__dirname, "shots");
const pause = (ms) => new Promise((r) => setTimeout(r, ms));

async function clickButton(page, selector, label) {
  await page.evaluate((sel, text) => {
    const panel = Array.from(document.querySelectorAll(".panel")).find((p) => !p.classList.contains("hidden"));
    const scope = sel === "button.tab" ? document : panel;
    const button = Array.from(scope.querySelectorAll(sel)).find((b) => b.textContent.trim() === text);
    if (button) button.click();
  }, selector, label);
  await pause(600);
}

async function run(page, file, input) {
  const source = fs.readFileSync(path.join(__dirname, file), "utf8");
  await page.evaluate((src, inp) => { Voy.editor.setText(src); document.getElementById("input").value = inp; },
                      source, input);
  await page.evaluate(() => { document.getElementById("status").textContent = ""; });
  await page.click("#run");
  await page.waitForFunction(() => document.getElementById("status").textContent.includes("exit code"), { timeout: 30000 });
  await pause(800);
  return page.$eval("#status", (e) => e.textContent);
}

async function shoot(page, shots) {
  for (const [tab, file, button] of shots) {
    await clickButton(page, "button.tab", tab);
    if (button) await clickButton(page, "button", button);
    await page.screenshot({ path: path.join(OUT, file + ".png") });
  }
}

(async () => {
  fs.mkdirSync(OUT, { recursive: true });
  const browser = await puppeteer.launch({ executablePath: CHROME, headless: "new",
    args: ["--force-color-profile=srgb", "--hide-scrollbars"] });
  const page = await browser.newPage();
  await page.emulateMediaFeatures([{ name: "prefers-color-scheme", value: "dark" }]);
  await page.setViewport({ width: 1920, height: 1080, deviceScaleFactor: 2 });
  await page.goto("http://127.0.0.1:8765/", { waitUntil: "networkidle0" });
  console.log("demo.voy:", await run(page, "demo.voy", "5\n"));
  await shoot(page, [
    ["Output", "ui_output", null], ["Tokens", "ui_tokens", null], ["Parse", "ui_parse", "fit"],
    ["AST", "ui_ast", null], ["Symbols", "ui_symbols", null], ["TAC", "ui_quads", "Quadruples"],
    ["Optimization", "ui_opt", null], ["Target code", "ui_asm", null],
  ]);
  console.log("dag.voy:", await run(page, "dag.voy", "3\n2\n"));
  await shoot(page, [["DAG", "ui_dag", null]]);
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
