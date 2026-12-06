// A static file server for this folder on http://localhost:8790 (WebCodecs needs a secure
// origin, and localhost is one). Only files inside this folder are served.
const http = require("http");
const fs = require("fs");
const path = require("path");

const ROOT = __dirname;
const TYPES = { ".html": "text/html", ".js": "text/javascript", ".png": "image/png",
                ".wav": "audio/wav", ".mp4": "video/mp4", ".jpg": "image/jpeg" };

function start(port = 8790) {
  const server = http.createServer((req, res) => {
    const file = path.normalize(path.join(ROOT, decodeURIComponent(req.url.split("?")[0])));
    if (!file.startsWith(ROOT) || !fs.existsSync(file) || fs.statSync(file).isDirectory()) {
      res.writeHead(404); res.end(); return;
    }
    res.writeHead(200, { "Content-Type": TYPES[path.extname(file)] || "application/octet-stream" });
    fs.createReadStream(file).pipe(res);
  });
  return new Promise((resolve) => server.listen(port, "127.0.0.1", () => resolve(server)));
}

module.exports = { start };
