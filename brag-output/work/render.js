// Renders the composition frame by frame in headless Chrome and encodes brag.mp4 (WebCodecs).
// Frame 0 is the poster frame (POSTER_TIME), replacing the first frame so the thumbnail is
// the strongest settled frame while the duration and audio sync stay the same.
const fs = require("fs");
const path = require("path");
const puppeteer = require("puppeteer-core");
const { start } = require("./server");

const CHROME = "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const OUT_DIR = path.resolve(__dirname, "..");
const FPS = 30, DURATION = 64, POSTER_TIME = 14.4;

(async () => {
  const server = await start();
  const browser = await puppeteer.launch({ executablePath: CHROME, headless: "new",
    args: ["--force-color-profile=srgb", "--hide-scrollbars", "--disable-background-timer-throttling",
           "--disable-renderer-backgrounding", "--disable-backgrounding-occluded-windows"],
    protocolTimeout: 120000 });
  const page = await browser.newPage();
  await page.setViewport({ width: 1920, height: 1080, deviceScaleFactor: 1 });
  await page.goto("http://localhost:8790/composition.html", { waitUntil: "networkidle0" });
  await page.evaluate(() => window.composition.ready());
  const encoder = await browser.newPage();
  await encoder.goto("http://localhost:8790/encode.html", { waitUntil: "load" });
  const codecs = await encoder.evaluate(() => window.encoder.init());
  console.log("codecs:", JSON.stringify(codecs));
  await page.bringToFront();   // a background tab is not painted, so screenshots would wait

  // The poster: a settled frame of the full pipeline.
  await page.evaluate((t) => window.composition.render(t), POSTER_TIME);
  await page.screenshot({ path: path.join(OUT_DIR, "brag.jpg"), type: "jpeg", quality: 95 });

  const total = FPS * DURATION;
  const started = Date.now();
  for (let i = 0; i < total; i++) {
    const t = i === 0 ? POSTER_TIME : i / FPS;
    await page.evaluate((time) => window.composition.render(time), t);
    const shot = await page.screenshot({ type: "jpeg", quality: 95, encoding: "base64", optimizeForSpeed: true });
    await encoder.evaluate((b64, index) => window.encoder.addFrame(b64, index), shot, i);
    if (i % 75 === 0) console.log(`frame ${i}/${total}  ${((Date.now() - started) / 1000).toFixed(0)} s`);
  }
  const result = await encoder.evaluate(() => window.encoder.finish());
  fs.writeFileSync(path.join(OUT_DIR, "brag.mp4"), Buffer.from(result.base64, "base64"));
  console.log(`brag.mp4: ${result.chunks} video frames, codecs ${JSON.stringify(result.codecs)}, ` +
              `${(fs.statSync(path.join(OUT_DIR, "brag.mp4")).size / 1e6).toFixed(1)} MB`);
  await browser.close();
  server.close();
})().catch((e) => { console.error(e); process.exit(1); });
