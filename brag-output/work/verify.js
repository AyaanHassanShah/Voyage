// Checks brag.mp4 itself: duration, audio track, and frames captured while the file plays
// (headless Chrome does not present frames after a seek, so the check plays it through).
const fs = require("fs");
const path = require("path");
const puppeteer = require("puppeteer-core");
const { start } = require("./server");

const CHROME = "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const TIMES = [1.5, 12.6, 22.4, 26.8, 31.1, 44.2, 57.5, 62.0];

(async () => {
  fs.copyFileSync(path.join(__dirname, "..", "brag.mp4"), path.join(__dirname, "check.mp4"));
  const server = await start();
  const browser = await puppeteer.launch({ executablePath: CHROME, headless: "new",
    args: ["--autoplay-policy=no-user-gesture-required"], protocolTimeout: 120000 });
  const page = await browser.newPage();
  await page.goto("http://localhost:8790/encode.html", { waitUntil: "load" });   // any page on the origin
  const result = await page.evaluate(async (times) => {
    const video = document.createElement("video");
    video.src = "check.mp4";
    video.muted = true;
    video.style.width = "960px";
    document.body.appendChild(video);
    await new Promise((r, j) => { video.onloadeddata = r; video.onerror = () => j(new Error("cannot load")); });
    const canvas = document.createElement("canvas");
    canvas.width = 960; canvas.height = 540;
    const frames = [];
    let presented = 0, next = 0;
    await new Promise((done) => {
      const onFrame = (now, meta) => {
        presented++;
        if (next < times.length && meta.mediaTime >= times[next]) {
          canvas.getContext("2d").drawImage(video, 0, 0, 960, 540);
          frames.push({ wanted: times[next], at: meta.mediaTime, url: canvas.toDataURL("image/jpeg", 0.85) });
          next++;
        }
        if (video.ended || next >= times.length) done(); else video.requestVideoFrameCallback(onFrame);
      };
      video.requestVideoFrameCallback(onFrame);
      video.onended = done;
      video.play();
    });
    const audio = await new AudioContext().decodeAudioData(await (await fetch("check.mp4")).arrayBuffer());
    return { duration: video.duration, width: video.videoWidth, height: video.videoHeight, presented,
             audioSeconds: audio.duration, audioChannels: audio.numberOfChannels, frames };
  }, TIMES);
  const out = path.join(__dirname, "verify");
  fs.mkdirSync(out, { recursive: true });
  for (const frame of result.frames) {
    console.log(`wanted ${frame.wanted} s, captured the frame at ${frame.at.toFixed(3)} s`);
    fs.writeFileSync(path.join(out, `v${frame.wanted.toFixed(1)}.jpg`), Buffer.from(frame.url.split(",")[1], "base64"));
  }
  console.log(`duration ${result.duration} s, ${result.width}x${result.height}, ${result.presented} frames presented, ` +
              `audio ${result.audioSeconds.toFixed(2)} s x ${result.audioChannels} ch`);
  await browser.close();
  server.close();
  fs.unlinkSync(path.join(__dirname, "check.mp4"));
})().catch((e) => { console.error(e); process.exit(1); });
