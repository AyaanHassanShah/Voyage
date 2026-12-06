// Stills of the composition at given times (seconds), for checking before the full render.
// Usage: node stills.js 1.0 3.6 3.75 ...
const path = require("path");
const fs = require("fs");
const puppeteer = require("puppeteer-core");
const { start } = require("./server");

const CHROME = "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";

(async () => {
  const server = await start();
  const browser = await puppeteer.launch({ executablePath: CHROME, headless: "new",
    args: ["--force-color-profile=srgb", "--hide-scrollbars"] });
  const page = await browser.newPage();
  await page.setViewport({ width: 1920, height: 1080, deviceScaleFactor: 1 });
  await page.goto("http://localhost:8790/composition.html", { waitUntil: "networkidle0" });
  await page.evaluate(() => window.composition.ready());
  const out = path.join(__dirname, "stills");
  fs.mkdirSync(out, { recursive: true });
  for (const arg of process.argv.slice(2)) {
    const t = Number(arg);
    await page.evaluate((time) => window.composition.render(time), t);
    await page.screenshot({ path: path.join(out, `t${t.toFixed(3)}.png`) });
  }
  await browser.close();
  server.close();
})().catch((e) => { console.error(e); process.exit(1); });
