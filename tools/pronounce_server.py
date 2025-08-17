#!/usr/bin/env python3
# Lightweight pronunciation editor for CSA Core
import os, json, html, tempfile
from pathlib import Path
from flask import Flask, request, redirect, Response

ROOT = f"/home/{os.getenv('USER','pi')}/csav1-core"
PRON_PATH = Path(f"{ROOT}/pronunciation.json")

# Optional basic "admin" password via env or config; leave empty to disable
ADMIN_PASS = os.environ.get("PRONOUNCE_ADMIN_PASS", "")

app = Flask(__name__)

HTML_PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>CSA · Pronunciation Editor</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
  body{font-family:system-ui,-apple-system,Segoe UI,Roboto,Ubuntu,Arial,sans-serif;margin:0;padding:0;background:#0b1020;color:#e8eefc}
  header{padding:16px 20px;background:#121739;border-bottom:1px solid #283055}
  header h1{margin:0;font-size:18px}
  main{max-width:900px;margin:24px auto;padding:0 16px}
  .card{background:#151b3a;border:1px solid #2b3574;border-radius:12px;box-shadow:0 6px 20px rgba(0,0,0,.25)}
  .card h2{margin:0;padding:16px 20px;border-bottom:1px solid #2b3574;font-size:16px}
  .card .body{padding:16px 20px}
  textarea{width:100%;min-height:340px;background:#0f1430;color:#e8eefc;border:1px solid #2b3574;border-radius:10px;padding:12px;font-family:ui-monospace,SFMono-Regular,Menlo,Monaco,Consolas,"Liberation Mono","Courier New",monospace}
  .row{display:flex;gap:12px;align-items:center;margin-top:12px;flex-wrap:wrap}
  .btn{background:#2a7cff;border:none;color:white;padding:10px 16px;border-radius:10px;cursor:pointer;font-weight:600}
  .btn.secondary{background:#2b3574}
  .note{color:#9fb2ff;font-size:12px;margin-top:8px}
  .ok{color:#70e29a;font-weight:600}
  .err{color:#ff7780;font-weight:600}
  label{font-size:13px;color:#9fb2ff}
  input[type=password]{background:#0f1430;color:#e8eefc;border:1px solid #2b3574;border-radius:8px;padding:8px}
  pre{white-space:pre-wrap}
</style>
</head>
<body>
<header><h1>CSA Core · Pronunciation Editor</h1></header>
<main>
  <div class="card">
    <h2>Dictionary JSON</h2>
    <div class="body">
      <form method="post" action="/save">
        <label for="pw">Admin password (leave blank if not set):</label><br/>
        <input type="password" id="pw" name="pw" placeholder="••••••••"/>

        <div class="row">
          <button class="btn" type="submit">Save</button>
          <a class="btn secondary" href="/download" target="_blank">Download current</a>
          <button class="btn secondary" type="button" onclick="insertExamples()">Insert examples</button>
        </div>

        <p class="note">Edit as a JSON object: {"ATA":"Analog Telephone Adapter","USPS":"U S P S"}</p>
        <textarea name="json" id="json" spellcheck="false">{JSON}</textarea>
      </form>
      {FLASH}
    </div>
  </div>

  <div class="card" style="margin-top:18px">
    <h2>Tips</h2>
    <div class="body">
      <ul>
        <li>Exact string replacement is used. For “ATA”, map <code>"ATA"</code> to <code>"Analog Telephone Adapter"</code>.</li>
        <li>For pronounce-by-letters use spaces: <code>"USPS":"U S P S"</code>.</li>
        <li>These replacements are applied in <code>speak.py</code> before audio generation.</li>
      </ul>
      <p class="note">File path: <code>{PATH}</code></p>
    </div>
  </div>
</main>
<script>
function insertExamples(){
  const examples = {
    "ATA":"Analog Telephone Adapter",
    "USPS":"U S P S",
    "FX3100":"F X thirty one hundred",
    "FX3110":"F X thirty one ten"
  };
  const ta = document.getElementById('json');
  try {
    const existing = JSON.parse(ta.value || "{}");
    const merged = Object.assign({}, existing, examples);
    ta.value = JSON.stringify(merged, null, 2);
  } catch(e) {
    ta.value = JSON.stringify(examples, null, 2);
  }
}
</script>
</body>
</html>
"""

def load_dict():
    try:
        if PRON_PATH.exists():
            with open(PRON_PATH, "r") as f:
                return json.load(f)
    except Exception:
        pass
    return {}

def render_page(flash=""):
    data = load_dict()
    js = json.dumps(data, indent=2)
    flash_html = f'<p class="ok">{html.escape(flash)}</p>' if flash and flash.startswith("OK:") else (
                 f'<p class="err">{html.escape(flash)}</p>' if flash else "")
    page = HTML_PAGE.replace("{JSON}", js).replace("{FLASH}", flash_html).replace("{PATH}", str(PRON_PATH))
    return Response(page, mimetype="text/html")

@app.get("/")
def index():
    return render_page()

@app.get("/download")
def download():
    data = load_dict()
    return Response(json.dumps(data, indent=2), mimetype="application/json")

@app.get("/api")
def api_get():
    return download()

@app.post("/save")
def save():
    body = request.form.get("json","")
    pw   = request.form.get("pw","")
    if ADMIN_PASS and pw != ADMIN_PASS:
        return render_page("ERR: wrong password (set PRONOUNCE_ADMIN_PASS env or leave it unset to disable auth)")
    try:
        parsed = json.loads(body or "{}")
        if not isinstance(parsed, dict):
            raise ValueError("Root must be a JSON object")
        # write atomically
        PRON_PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp = PRON_PATH.with_suffix(".tmp")
        with open(tmp, "w") as f:
            json.dump(parsed, f, indent=2)
        os.replace(tmp, PRON_PATH)
        return render_page("OK: pronunciation.json saved")
    except Exception as e:
        return render_page(f"ERR: {e}")

if __name__ == "__main__":
    # Bind to all interfaces, port 5080
    app.run(host="0.0.0.0", port=5080, debug=False)
