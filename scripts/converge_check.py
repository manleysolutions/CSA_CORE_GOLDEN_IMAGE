#!/usr/bin/env python3
"""
converge_check.py
3PL-friendly power-up verification for Inseego + Analog Telephone Adapter (ATA).

What it does:
  - Samantha speaks simple instructions and results
  - Runs LAN discovery to find Inseego/ATA if IPs not known
  - Checks Inseego reachability + basic status
  - Checks ATA reachability + SIP hint
  - Writes JSON and HTML reports for the back office

Outputs:
  /home/<user>/csav1-core/logs/converge_check.json
  /home/<user>/csav1-core/logs/converge_check.html
"""
import os, json, subprocess, time, socket
from pathlib import Path

USER = os.getenv("USER","pi")
ROOT = Path(f"/home/{USER}/csav1-core")
LOGS = ROOT / "logs"
CFG  = ROOT / "config.json"
SPEAK = ROOT / "scripts" / "speak.py"

def say(text):
    # Always let speak.py handle pronunciation fixes etc.
    try:
        subprocess.run(["python3", str(SPEAK), text], check=False)
    except Exception:
        pass

def run_json(cmd, timeout=None):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return json.loads(r.stdout) if r.stdout.strip() else {}
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "timeout"}
    except Exception as e:
        return {"ok": False, "error": str(e)}

def load_cfg():
    try: return json.load(open(CFG))
    except: return {}

def save_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w") as f: json.dump(obj, f, indent=2)
    os.replace(tmp, path)

def save_html(path, data):
    ok = data.get("overall_ok", False)
    color = "#22c55e" if ok else "#ef4444"
    ts = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(data.get("ts", int(time.time()))))
    def b(v): return "PASS" if v else "FAIL"
    html = f"""<!doctype html>
<html>
<head>
  <meta charset="utf-8"/>
  <title>CSA ConvergeIoT Check</title>
  <style>
    body{{font-family:system-ui,-apple-system,Segoe UI,Roboto,Ubuntu,Arial,sans-serif;background:#0b1020;color:#e8eefc;margin:0}}
    .wrap{{max-width:900px;margin:24px auto;padding:0 16px}}
    .card{{background:#151b3a;border:1px solid #2b3574;border-radius:12px;box-shadow:0 6px 20px rgba(0,0,0,.25);margin-bottom:16px}}
    .card h2{{margin:0;padding:16px 20px;border-bottom:1px solid #2b3574;font-size:18px}}
    .card .body{{padding:16px 20px}}
    .pill{{display:inline-block;border-radius:999px;padding:4px 10px;background:{color};color:#0b1020;font-weight:700}}
    table{{width:100%;border-collapse:collapse;margin-top:8px}}
    td,th{{padding:8px 10px;border-bottom:1px solid #2b3574;text-align:left;font-size:14px}}
    .muted{{color:#9fb2ff}}
    code{{background:#0f1430;padding:2px 6px;border-radius:6px}}
  </style>
</head>
<body>
  <div class="wrap">
    <div class="card">
      <h2>CSA ConvergeIoT Site Check</h2>
      <div class="body">
        <div>Timestamp: <span class="muted">{ts}</span></div>
        <div style="margin-top:8px">Overall Result: <span class="pill">{'PASS' if ok else 'FAIL'}</span></div>
      </div>
    </div>

    <div class="card">
      <h2>Summary</h2>
      <div class="body">
        <table>
          <tr><th>Inseego Reachable</th><td>{b(data.get('inseego',{}).get('reachable', False))}</td></tr>
          <tr><th>Signal</th><td>{data.get('inseego',{}).get('signal','n/a')}</td></tr>
          <tr><th>Carrier</th><td>{data.get('inseego',{}).get('carrier','n/a')}</td></tr>
          <tr><th>ATA Reachable</th><td>{b(data.get('ata',{}).get('ok', False))}</td></tr>
          <tr><th>ATA SIP Hint</th><td>{'YES' if (data.get('ata',{}).get('sip_hint_tcp') or (data.get('ata',{}).get('sip_options_udp') or {}).get('got_reply')) else 'NO'}</td></tr>
          <tr><th>ATA IP</th><td>{data.get('ata',{}).get('ip','')}</td></tr>
        </table>
      </div>
    </div>

    <div class="card">
      <h2>Discovery Details</h2>
      <div class="body">
        <pre class="muted">{json.dumps(data.get('discover',{}), indent=2)}</pre>
      </div>
    </div>

    <div class="card">
      <h2>Raw Inseego Status</h2>
      <div class="body">
        <pre class="muted">{json.dumps(data.get('inseego',{}), indent=2)}</pre>
      </div>
    </div>

    <div class="card">
      <h2>Raw ATA Status</h2>
      <div class="body">
        <pre class="muted">{json.dumps(data.get('ata',{}), indent=2)}</pre>
      </div>
    </div>
  </div>
</body>
</html>
"""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w") as f: f.write(html)
    os.replace(tmp, path)

def main():
    say("Hello. I am Samantha. I will check the Inseego modem and the Analog Telephone Adapter.")
    cfg = load_cfg()

    # 1) LAN discovery (fast timeout)
    say("Scanning the local network for devices.")
    discover = run_json(["python3", str(ROOT / "scripts" / "lan_discover.py")], timeout=12)

    # 2) Inseego status
    say("Checking the modem status.")
    inseego = run_json(["python3", str(ROOT / "scripts" / "inseego_status.py")], timeout=10)

    # 3) ATA status (ICMP, HTTP(S), SIP hints)
    say("Checking the Analog Telephone Adapter.")
    ata = run_json(["python3", str(ROOT / "scripts" / "ata_check.py")], timeout=12)

    # Overall decision
    modem_ok = bool(inseego.get("reachable"))
    ata_ok   = bool(ata.get("ok"))
    sip_ok   = bool((ata.get("sip_options_udp") or {}).get("got_reply") or ata.get("sip_hint_tcp"))
    overall_ok = modem_ok and ata_ok  # SIP hint is nice-to-have

    # Speak concise result
    if overall_ok:
        msg = "Site check passed. Modem reachable. Adapter reachable."
        if sip_ok: msg += " S I P responding."
        say(msg)
    else:
        parts=[]
        if not modem_ok: parts.append("modem not reachable")
        if not ata_ok:   parts.append("adapter not reachable")
        say("Site check failed: " + ", ".join(parts) + ".")

    # Save reports
    out = {
        "ts": int(time.time()),
        "overall_ok": overall_ok,
        "discover": discover,
        "inseego": inseego,
        "ata": ata
    }
    save_json(LOGS / "converge_check.json", out)
    save_html(LOGS / "converge_check.html", out)

    # Final voice
    say("Converge I O T check complete.")

if __name__ == "__main__":
    main()
