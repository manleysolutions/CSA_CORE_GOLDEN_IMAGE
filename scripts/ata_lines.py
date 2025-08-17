#!/usr/bin/env python3
"""
ata_lines.py  (fast + safe)
- Pings the ATA first; if unreachable, SKIPS scraping entirely and jumps to Telnyx.
- When scraping, uses hard timeouts so it never hangs.
- Telnyx fallback only pulls numbers tied to this ATA's connection if possible:
    1) providers.telnyx.connection_id
    2) providers.telnyx.sip_username  -> lookup credential connection id
    3) loose hint: device.device_id or device.site_name in number tags/friendly_name
Output -> /home/<user>/csav1-core/logs/ata_lines.json
"""

import os, json, subprocess, time
from pathlib import Path

USER = os.getenv("USER","pi")
ROOT = Path(f"/home/{USER}/csav1-core")
CONFIG_PATH = ROOT / "config.json"
LOG_PATH = ROOT / "logs" / "ata_lines.json"
TELNYX_API = "https://api.telnyx.com/v2"

def load_json(p): 
    try: return json.load(open(p))
    except: return {}

def save_json(d):
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = LOG_PATH.with_suffix(".tmp")
    with open(tmp, "w") as f: json.dump(d, f, indent=2)
    os.replace(tmp, LOG_PATH)
    print(json.dumps(d, indent=2))

def ping(ip, wait=1):
    if not ip: return False
    try:
        r = subprocess.run(["ping","-c","1","-W",str(wait),ip], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return r.returncode == 0
    except Exception:
        return False

def curl(url, username="", password="", timeout=3):
    base = ["curl","-sS","--max-time",str(timeout),"-k","-L"]
    if username or password:
        base += ["-u", f"{username}:{password}"]
    try:
        r = subprocess.run(base+[url], capture_output=True, text=True, timeout=timeout+2)
        return r.stdout if r.returncode==0 else ""
    except Exception:
        return ""

def _looks_num(s):
    import re
    return bool(re.search(r"\d{7,}", s or ""))

def _canon(s):
    import re
    return re.sub(r"[^\d+]", "", s or "")

def scrape_ata(ip, port, username, password):
    bases = [f"https://{ip}", f"http://{ip}:{port}"]
    paths = ["/Voice_line1.asp","/Voice_line2.asp","/voice_line1.asp","/voice_line2.asp","/"]
    nums = []
    for b in bases:
        for p in paths:
            html = curl(b+p, username, password, timeout=3)
            if not html: 
                continue
            for ln in html.splitlines():
                ln = ln.strip()
                if any(k in ln for k in ("Phone Number","User ID","UserID","Display Name")):
                    tok = ln.split(">")[-1].split("<")[0].strip()
                    if _looks_num(tok):
                        nums.append(_canon(tok))
    # dedup preserve order
    out, seen = [], set()
    for n in nums:
        if n and n not in seen:
            seen.add(n); out.append(n)
    return out

# ---------- Telnyx ----------
def tx_key(cfg):
    k = os.getenv("TELNYX_API_KEY","").strip()
    if k: return k
    return ((cfg.get("providers") or {}).get("telnyx") or {}).get("api_key","").strip()

def _tx_get(url, key, params=None):
    import requests
    headers={"Authorization": f"Bearer {key}"}
    r = requests.get(url, headers=headers, params=params or {}, timeout=8)
    r.raise_for_status(); return r.json()

def find_connection_id_by_username(key, sip_username):
    if not sip_username: return None
    try:
        j = _tx_get(f"{TELNYX_API}/credential_connections", key,
                    params={"filter[username]": sip_username, "page[size]": 100})
        for item in j.get("data", []):
            if item.get("username","") == sip_username:
                return item.get("id")
            # sometimes nested
            if (item.get("data") or {}).get("username","") == sip_username:
                return item.get("id")
    except Exception:
        pass
    return None

def numbers_by_connection_id(key, cid):
    if not cid: return []
    try:
        j = _tx_get(f"{TELNYX_API}/phone_numbers", key,
                    params={"filter[connection_id]": cid, "page[size]": 100})
        nums=[]
        for item in j.get("data", []):
            n = item.get("phone_number")
            if n: nums.append(_canon(n))
        return nums
    except Exception:
        return []

def numbers_by_hint(key, hint):
    if not hint: return []
    try:
        j = _tx_get(f"{TELNYX_API}/phone_numbers", key, params={"page[size]": 100})
        nums=[]
        hl = hint.lower()
        for item in j.get("data", []):
            tags = [str(t).lower() for t in (item.get("tags") or [])]
            name = str(item.get("friendly_name") or "").lower()
            if any(hl in t for t in tags) or (hl and hl in name):
                n = item.get("phone_number")
                if n: nums.append(_canon(n))
        return nums
    except Exception:
        return []

def telnyx_filtered(cfg):
    key = tx_key(cfg)
    if not key:
        return {"source":"telnyx","lines":[],"reason":"no_api_key"}
    t = (cfg.get("providers") or {}).get("telnyx") or {}
    cid = (t.get("connection_id") or "").strip()
    if cid:
        return {"source":"telnyx","lines":numbers_by_connection_id(key, cid),"reason":"connection_id","connection_id":cid}
    # try by username
    uname = (t.get("sip_username") or "").strip()
    cid2 = find_connection_id_by_username(key, uname)
    if cid2:
        return {"source":"telnyx","lines":numbers_by_connection_id(key, cid2),"reason":"sip_username_lookup","connection_id":cid2}
    # last resort: hint by device/site tags
    dev = ((cfg.get("device") or {}).get("device_id") or "").strip()
    site= ((cfg.get("device") or {}).get("site_name") or "").strip()
    hint = site or dev
    return {"source":"telnyx","lines":numbers_by_hint(key, hint),"reason":"loose_hint","hint":hint}

def main():
    cfg = load_json(CONFIG_PATH)
    ata = (cfg.get("providers") or {}).get("ata") or {}
    ip   = ata.get("ip","").strip()
    port = int(ata.get("port",80))
    user = ata.get("username","").strip()
    pw   = ata.get("password","").strip()

    out = {"timestamp": int(time.time()), "source": None, "lines": [], "detail": {}}

    # If ATA IP isn't reachable FAST, don't even try scraping.
    if ip and ping(ip, wait=1):
        nums = scrape_ata(ip, port, user, pw)
        if nums:
            out["source"]="ata"; out["lines"]=nums; save_json(out); return

    # Telnyx fallback (filtered)
    tx = telnyx_filtered(cfg)
    out["source"]=tx.get("source"); out["lines"]=tx.get("lines",[])
    out["detail"]={"fallback_reason":tx.get("reason"),
                   **({"connection_id":tx.get("connection_id")} if tx.get("connection_id") else {}),
                   **({"hint":tx.get("hint")} if tx.get("hint") else {})}
    save_json(out)

if __name__ == "__main__":
    main()
