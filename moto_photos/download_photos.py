import base64
import io
import os
import re
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import requests
import urllib3
from PIL import Image

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

API_URL = "https://localhost:7133/api/motorcycles"
OUTPUT_DIR = "bikes"
os.makedirs(OUTPUT_DIR, exist_ok=True)

def build_slug(brand: str, name: str) -> str:
    raw = f"{brand}-{name}".lower().strip()
    slug = re.sub(r"[^a-z0-9]+", "-", raw).strip("-")
    return f"{slug}.png"

def remove_white_bg(img: Image.Image, threshold: int = 240) -> Image.Image:
    """Робить білий/майже білий фон прозорим, щоб мотоцикл чисто лягав на темний інтерфейс."""
    img = img.convert("RGBA")
    datas = img.getdata()
    new_data = []
    for item in datas:
        if item[0] > threshold and item[1] > threshold and item[2] > threshold:
            new_data.append((255, 255, 255, 0))
        else:
            new_data.append(item)
    img.putdata(new_data)
    return img

bikes = requests.get(API_URL, verify=False).json()
for b in bikes:
    b["filename"] = build_slug(b["brand"], b["name"])

HTML_PAGE = """<!DOCTYPE html>
<html lang="uk">
<head>
<meta charset="UTF-8">
<title>MotoBase — Студійні фото</title>
<style>
  body { font-family: Segoe UI, sans-serif; background: #12151c; color: #f1f5f9; max-width: 960px; margin: 20px auto; padding: 0 16px; }
  h1 { color: #38bdf8; }
  .card { display: flex; align-items: center; justify-content: space-between; background: #1e293b; border: 1px solid #334155; border-radius: 10px; padding: 12px 16px; margin-bottom: 10px; }
  .card.done { border-color: #22c55e; background: #14261f; }
  .info { flex: 1; }
  .title { font-size: 17px; font-weight: 700; }
  .slug { font-size: 12px; color: #94a3b8; font-family: monospace; }
  .actions { display: flex; align-items: center; gap: 12px; }
  a.btn { background: #2563eb; color: white; text-decoration: none; padding: 8px 14px; border-radius: 6px; font-weight: 600; font-size: 14px; }
  a.btn:hover { background: #1d4ed8; }
  .dropzone { width: 190px; height: 64px; border: 2px dashed #64748b; border-radius: 8px; display: flex; align-items: center; justify-content: center; text-align: center; font-size: 12px; color: #cbd5e1; cursor: pointer; outline: none; }
  .dropzone:focus, .dropzone:hover { border-color: #38bdf8; background: #0f172a; }
  img.preview { width: 110px; height: 70px; object-fit: contain; background: #0f172a; border-radius: 6px; border: 1px solid #334155; }
</style>
</head>
<body>
<h1>🏍️ MotoBase — Студійні фото на білому фоні (42 моделі)</h1>
<p>1. Натисни <b>«Фото на білому фоні»</b> → 2. ПКМ на студійне фото → <b>«Копіювати зображення»</b> → 3. Клікни в пунктирне поле і натисни <b>Ctrl + V</b> (білий фон виріжеться автоматично!).</p>
<div id="list"></div>

<script>
const BIKES = __BIKES_JSON__;

function render() {
  const list = document.getElementById('list');
  list.innerHTML = BIKES.map((b, idx) => {
    const q = encodeURIComponent(`${b.brand} ${b.name} на білому фоні`);
    return `
      <div class="card ${b.exists ? 'done' : ''}" id="card-${idx}">
        <div class="info">
          <div class="title">${idx + 1}. ${b.brand} ${b.name}</div>
          <div class="slug">${b.filename}</div>
        </div>
        <div class="actions">
          <img class="preview" id="img-${idx}" src="${b.exists ? '/bikes/' + b.filename + '?t=' + Date.now() : ''}" />
          <a class="btn" href="https://www.google.com/search?tbm=isch&q=${q}" target="_blank">🔍 Фото на білому фоні</a>
          <div class="dropzone" tabindex="0" onpaste="handlePaste(event, ${idx}, '${b.filename}')">Клікни сюди і<br><b>Ctrl + V</b></div>
        </div>
      </div>`;
  }).join('');
}

async function handlePaste(e, idx, filename) {
  const items = (e.clipboardData || e.originalEvent.clipboardData).items;
  for (const item of items) {
    if (item.type.indexOf('image') !== -1) {
      const blob = item.getAsFile();
      const reader = new FileReader();
      reader.onload = async function(ev) {
        const res = await fetch('/upload', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ filename, dataUrl: ev.target.result })
        });
        if (res.ok) {
          document.getElementById('card-' + idx).classList.add('done');
          document.getElementById('img-' + idx).src = '/bikes/' + filename + '?t=' + Date.now();
        }
      };
      reader.readAsDataURL(blob);
    }
  }
}

render();
</script>
</body>
</html>
"""

class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def do_GET(self):
        if self.path == "/":
            for b in bikes:
                b["exists"] = os.path.exists(os.path.join(OUTPUT_DIR, b["filename"]))
            page = HTML_PAGE.replace("__BIKES_JSON__", json.dumps(bikes, ensure_ascii=False))
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(page.encode("utf-8"))
        elif self.path.startswith("/bikes/"):
            fname = self.path.split("?")[0].replace("/bikes/", "")
            fpath = os.path.join(OUTPUT_DIR, fname)
            if os.path.exists(fpath):
                self.send_response(200)
                self.send_header("Content-Type", "image/png")
                self.end_headers()
                with open(fpath, "rb") as f:
                    self.wfile.write(f.read())
            else:
                self.send_response(404)
                self.end_headers()

    def do_POST(self):
        if self.path == "/upload":
            length = int(self.headers["Content-Length"])
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
            filename = payload["filename"]
            header, encoded = payload["dataUrl"].split(",", 1)
            raw_bytes = base64.b64decode(encoded)

            img = Image.open(io.BytesIO(raw_bytes))
            img.thumbnail((800, 600))
            img = remove_white_bg(img)
            img.save(os.path.join(OUTPUT_DIR, filename), "PNG", optimize=True)
            print(f"[SAVED] {filename}")

            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"OK")

print("Сервер запущено! Відкрий у браузері: http://localhost:8090")
HTTPServer(("127.0.0.1", 8090), Handler).serve_forever()