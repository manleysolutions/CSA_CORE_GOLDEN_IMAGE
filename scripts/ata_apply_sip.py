#!/usr/bin/env python3
import os, json, subprocess, time, re
from pathlib import Path

USER = os.getenv("USER","csa")
ROOT = Path(f"/home/{USER}/csav1-core")
CFG  = ROOT / "config.json"
LOGS = ROOT / "logs"
ASSIGN_OUT = LOGS / "telnyx_assign_result.json"

def load(p):
    try: return json.load(open(p))
    except: return {}

def ping(ip):
    try:
        r = subprocess.run(["ping","-c","1","-W","1",ip], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return r.returncode == 0
    except: return False

def curl(url, user, pw, data=None, timeout=4):
    base = ["curl","-sS","--max-time",str(timeout),"-k","-L","-u",f"{user}:{pw}"]
    if data:
        base += ["-X","POST","--data-raw",data]
    try:
        return subprocess.run(base+[url], capture_output=True, text=True, timeout=timeout+2).stdout
    except: return ""

def canon(num):
    return re.sub(r"[^\d+]", "", num or "")

def main():
    cfg = load(CFG)
    tel = (cfg.get("providers") or {}).get("telnyx") or {}
    ata = (cfg.get("providers") or {}).get("ata") or {}
    sip_user = tel.get("sip_username","")
    sip_pass = tel.get("sip_password","")
    registrar = "sip.telnyx.com"
    ip = ata.get("ip","")
    user = ata.get("username","admin")
    pw = ata.get("password","")

    selected = [i.get("phone_number") for i in (load(ASSIGN_OUT).get("selected") or []) if i.get("phone_number")]
    selected = [canon(n) for n in selected if n]
    lines = selected[:2]  # ATA191: FXS1 + FXS2

    result = {
        "ts": int(time.time()),
        "ip": ip,
        "reachable": False,
        "applied": False,
        "lines": lines,
        "todo": []
    }

    if not ip or not ping(ip):
        result["todo"].append("ATA not reachable on LAN. Connect CSA to the Inseego LAN and try again.")
        print(json.dumps(result, indent=2)); return

    result["reachable"] = True

    # Best-effort: try a few common endpoints (these vary by firmware)
    # The goal is to set:
    #   - Proxy/Registrar: sip.telnyx.com
    #   - Line 1/2: Auth ID / User ID = sip_username ; Password = sip_password
    #   - Dial Plan unchanged
    tried = []

    # Try status pages to detect template
    for page in ["/Voice_line1.asp","/voice_line1.asp","/admin/voice/line/1","/"]:
        html = curl(f"http://{ip}{page}", user, pw)
        if html:
            tried.append(page)
            break

    # We don't know exact POST field names -> leave precise application as TODO
    # Provide explicit instructions
    result["todo"].append("Open ATA web UI, log in as admin.")
    result["todo"].append(f"Set Proxy/Registrar to: {registrar}")
    result["todo"].append(f"Line 1: User ID/Auth ID: {sip_user}  Password: [your Telnyx SIP password]")
    if len(lines) >= 2:
        result["todo"].append(f"Line 2: User ID/Auth ID: {sip_user}  Password: [your Telnyx SIP password]")

    # If we got here, we couldn't confidently POST settings. Mark not applied.
    print(json.dumps(result, indent=2))

if __name__ == "__main__":
    main()
