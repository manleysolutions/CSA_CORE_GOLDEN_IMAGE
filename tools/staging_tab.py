#!/usr/bin/env python3
from flask import Flask, request, redirect
import os, json, time, subprocess
from pathlib import Path

app = Flask("staging_tab")

USER = os.getenv("USER","csa")
ROOT = Path(f"/home/{USER}/csav1-core")
CFG  = ROOT / "config.json"
LOGS = ROOT / "logs"
LOGS.mkdir(parents=True, exist_ok=True)

def load_cfg():
    try: return json.load(open(CFG))
    except Exception: return {}

def save_cfg(cfg):
    CFG.write_text(json.dumps(cfg, indent=2))

def speak(txt):
    try:
        subprocess.Popen(["python3", str(ROOT/"scripts"/"speak.py"), txt])
    except Exception:
        pass

HTML = """<!doctype html>
<html>
<head>
<meta charset="utf-8"/>
<title>CSA Staging Intake</title>
<style>
  body { font-family: system-ui, -apple-system, Segoe UI, Roboto, Arial, sans-serif; margin: 24px; }
  h1 { margin-bottom: 0.25rem; }
  .note { color: #666; margin-bottom: 1rem; }
  .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 16px; }
  .card { border: 1px solid #ddd; border-radius: 12px; padding: 16px; }
  label { display:block; font-size: 0.9rem; color:#555; margin: 6px 0 2px; }
  input[type=text], input[type=password] { width:100%; padding:8px; border:1px solid #ccc; border-radius:8px; }
  .actions { margin-top: 16px; display:flex; gap: 12px; }
  button { padding:10px 14px; border-radius:10px; border: 1px solid #aaa; background:#f4f4f4; cursor:pointer; }
  button.primary { background:#0d6efd; color:white; border-color:#0d6efd; }
  .small { font-size: 0.85rem; color:#666; }
  .mono { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }
</style>
</head>
<body>
  <h1>CSA Staging Intake</h1>
  <div class="note">Fill in the device info below. Labels are generic — works with any 5G/LTE modem.</div>

  <form method="post" action="/save">
    <div class="grid">
      <div class="card">
        <h3>5G Modem</h3>
        <label>Web UI URL (e.g., http://192.168.1.1)</label>
        <input name="modem_base_url" type="text" value="{modem_base_url}"/>

        <label>Username</label>
        <input name="modem_user" type="text" value="{modem_user}"/>

        <label>Password</label>
        <input name="modem_pass" type="password" value="{modem_pass}"/>

        <div class="small">We’ll attempt discovery using generic methods; vendor specifics can be added later.</div>
      </div>

      <div class="card">
        <h3>Analog Telephone Adapter (ATA)</h3>
        <label>ATA IP</label>
        <input name="ata_ip" type="text" value="{ata_ip}"/>

        <label>Port</label>
        <input name="ata_port" type="text" value="{ata_port}"/>

        <label>Model</label>
        <input name="ata_model" type="text" value="{ata_model}"/>

        <label>Username</label>
        <input name="ata_user" type="text" value="{ata_user}"/>

        <label>Password</label>
        <input name="ata_pass" type="password" value="{ata_pass}"/>
      </div>

      <div class="card">
        <h3>Site / E911</h3>
        <label>Site Name</label>
        <input name="site_name" type="text" value="{site_name}"/>

        <label>E911 Address</label>
        <input name="e911" type="text" value="{e911}"/>

        <label>Device ID</label>
        <input name="device_id" type="text" value="{device_id}"/>
      </div>

      <div class="card">
        <h3>Telnyx (optional)</h3>
        <label>API Key</label>
        <input name="telnyx_key" type="password" value="{telnyx_key}"/>

        <label>SIP Username</label>
        <input name="telnyx_user" type="text" value="{telnyx_user}"/>

        <label>SIP Password</label>
        <input name="telnyx_pass" type="password" value="{telnyx_pass}"/>
      </div>
    </div>

    <div class="actions">
      <button class="primary" type="submit">Save</button>
      <button formaction="/run_check" formmethod="post">Run Quick Check</button>
      <button formaction="/speak_last" formmethod="post">Speak Result</button>
    </div>
  </form>

  <hr/>
  <div class="mono small">Last status: {last_status}</div>
</body>
</html>
"""

def render():
    cfg = load_cfg()
    prov = cfg.get("providers") or {}
    modem = prov.get("modem") or prov.get("inseego") or {}

    ata = prov.get("ata") or {}
    tel = prov.get("telnyx") or {}
    dev = cfg.get("device") or {}
    return HTML.format(
        modem_base_url = modem.get("base_url",""),
        modem_user     = modem.get("username",""),
        modem_pass     = modem.get("password",""),

        ata_ip   = ata.get("ip",""),
        ata_port = ata.get("port","80"),
        ata_model= ata.get("model",""),
        ata_user = ata.get("username",""),
        ata_pass = ata.get("password",""),

        site_name= dev.get("site_name",""),
        e911     = dev.get("e911_address",""),
        device_id= dev.get("device_id",""),

        telnyx_key  = tel.get("api_key",""),
        telnyx_user = tel.get("sip_username",""),
        telnyx_pass = tel.get("sip_password",""),

        last_status = (LOGS/"staging.last.json").read_text() if (LOGS/"staging.last.json").exists() else "(none)"
    )

@app.route("/", methods=["GET"])
def index():
    return render()

@app.route("/save", methods=["POST"])
def save():
    cfg = load_cfg()
    providers = cfg.setdefault("providers", {})

    # Save generic modem block
    providers["modem"] = {
        "base_url": request.form.get("modem_base_url","").strip(),
        "username": request.form.get("modem_user","").strip(),
        "password": request.form.get("modem_pass","").strip(),
    }

    # Keep legacy key around for older scripts (optional):
    if "inseego" in providers:
        providers["inseego"]["base_url"] = providers["modem"]["base_url"]
        providers["inseego"]["username"] = providers["modem"]["username"]
        providers["inseego"]["password"] = providers["modem"]["password"]

    # ATA
    providers["ata"] = {
        "ip": request.form.get("ata_ip","").strip(),
        "port": int(request.form.get("ata_port","80") or 80),
        "model": request.form.get("ata_model","").strip(),
        "username": request.form.get("ata_user","").strip(),
        "password": request.form.get("ata_pass","").strip(),
    }

    # Device
    dev = cfg.setdefault("device",{})
    dev["site_name"]     = request.form.get("site_name","").strip()
    dev["e911_address"]  = request.form.get("e911","").strip()
    dev["device_id"]     = request.form.get("device_id","").strip()

    # Telnyx
    tel = providers.setdefault("telnyx", {})
    tel["api_key"]      = request.form.get("telnyx_key","").strip()
    tel["sip_username"] = request.form.get("telnyx_user","").strip()
    tel["sip_password"] = request.form.get("telnyx_pass","").strip()

    save_cfg(cfg)
    speak("Staging details saved.")
    return redirect("/")

@app.route("/run_check", methods=["POST"])
def run_check():
    # Call generic modem + ATA checks, summarize for staging tech
    result = {"ts": int(time.time())}

    try:
        r = subprocess.run(["python3", str(ROOT/"scripts"/"modem_status.py")],
                           capture_output=True, text=True, timeout=10)
        result["modem"] = json.loads(r.stdout or "{}")
    except Exception as e:
        result["modem"] = {"ok": False, "error": str(e)}

    try:
        r = subprocess.run(["python3", str(ROOT/"scripts"/"ata_check.py")],
                           capture_output=True, text=True, timeout=10)
        result["ata"] = json.loads(r.stdout or "{}")
    except Exception as e:
        result["ata"] = {"ok": False, "error": str(e)}

    (LOGS/"staging.last.json").write_text(json.dumps(result, indent=2))
    speak("Quick check complete.")
    return redirect("/")

@app.route("/speak_last", methods=["POST"])
def speak_last():
    txt = "No results yet."
    p = LOGS / "staging.last.json"
    if p.exists():
        try:
            d = json.loads(p.read_text())
            m = d.get("modem",{})
            a = d.get("ata",{})
            parts = []
            parts.append("Five G modem " + ("reachable." if m.get("reachable") else "not reachable."))
            if m.get("carrier"): parts.append(f"Carrier {m['carrier']}.")
            if m.get("signal"):  parts.append(f"Signal {m['signal']}.")
            parts.append("Analog Telephone Adapter " + ("reachable." if a.get("ok") else "not reachable."))
            txt = " ".join(parts)
        except Exception:
            txt = "Unable to read last quick check."
    speak(txt)
    return redirect("/")

if __name__ == "__main__":
    port = int(os.getenv("PORT","5102"))
    app.run(host="0.0.0.0", port=port)
