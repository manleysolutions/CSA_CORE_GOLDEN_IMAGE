#!/usr/bin/env python3
import os, json, re, time, requests
from datetime import datetime

ROOT    = f"/home/{os.getenv('USER','pi')}/csav1-core"
CONFIG  = f"{ROOT}/config.json"
OUTFILE = f"{ROOT}/logs/inseego_status.json"

def load_cfg():
    try:
        return json.load(open(CONFIG))
    except Exception:
        return {}

def cfg_get():
    c = load_cfg()
    prov = (c.get("providers") or {}).get("inseego") or {}
    base = (prov.get("base_url") or "http://192.168.1.1").rstrip("/")
    user = prov.get("username") or "admin"
    pw   = prov.get("password") or "Getsolutions#1!"
    return base, user, pw

def normalize_signal(js):
    if js is None: return None
    for k in ("rsrp","signal","lte_signal","nr_signal","rssi","bars"):
        v = js.get(k)
        if isinstance(v, (int,float,str)) and str(v).strip():
            return v
    # nested
    for key in ("cell","radio","rf","wan"):
        sub = js.get(key) if isinstance(js, dict) else None
        if isinstance(sub, dict):
            v = normalize_signal(sub)
            if v is not None: return v
    return None

def first(*vals):
    for v in vals:
        if v not in (None, "", [], {}):
            return v
    return None

def login(session: requests.Session, base: str, user: str, pw: str):
    # Try common login paths; ignore success/failure (some devices don’t require login for status)
    candidates = [
        (f"{base}/login.cgi", {"UserName": user, "Password": pw}),
        (f"{base}/api/login", {"username": user, "password": pw}),
        (f"{base}/cgi-bin/login.cgi", {"UserName": user, "Password": pw}),
        (f"{base}/goform/login", {"username": user, "password": pw}),
    ]
    for url, data in candidates:
        try:
            r = session.post(url, data=data, timeout=5, verify=False)
            if r.status_code in (200, 204):  # cookie set or ok
                return True
        except Exception:
            pass
    return False

def get_json(session, url):
    try:
        r = session.get(url, timeout=5, verify=False, headers={"Accept":"application/json"})
        if r.ok:
            return r.json()
    except Exception:
        pass
    return None

def get_text(session, url):
    try:
        r = session.get(url, timeout=5, verify=False)
        if r.ok:
            return r.text
    except Exception:
        pass
    return ""

def main():
    base, user, pw = cfg_get()
    s = requests.Session()
    s.headers.update({"User-Agent": "CSA-Core/1.0"})

    out = {
        "timestamp": datetime.now().isoformat(),
        "base_url": base,
        "reachable": False,
        "carrier": None,
        "signal": None,
        "iccid": None,
        "imei": None,
        "public_ip": None
    }

    # Quick reachability check
    try:
        r = s.get(base + "/", timeout=3, verify=False)
        out["reachable"] = r.ok
    except Exception:
        out["reachable"] = False

    if not out["reachable"]:
        print(json.dumps(out, indent=2)); 
        try: open(OUTFILE,"w").write(json.dumps(out, indent=2))
        except: pass
        return

    # Attempt login (harmless if not required)
    login(s, base, user, pw)

    # Status endpoints differ by model/firmware; try several
    json_paths = [
        "/api/device", "/api/status", "/api/model",
        "/api/monitoring/status", "/api/wan/status", "/api/network/status"
    ]
    text_paths = ["/status", "/index.html", "/"]

    js = None
    for p in json_paths:
        js = get_json(s, base + p)
        if isinstance(js, dict): break

    txt = ""
    if js is None:
        for p in text_paths:
            txt = get_text(s, base + p)
            if txt: break

    # Parse fields
    if isinstance(js, dict):
        carrier = first(js.get("carrier"), js.get("network"), (js.get("wan") or {}).get("carrier"))
        iccid   = first(js.get("iccid"), (js.get("sim") or {}).get("iccid"))
        imei    = first(js.get("imei"), (js.get("device") or {}).get("imei"))
        public_ip = first(js.get("public_ip"), js.get("wan_ip"), (js.get("wan") or {}).get("ip"))
        signal  = normalize_signal(js)
    else:
        # regex scrape if only HTML/text
        carrier   = first(re.search(r"Carrier[:\s]*([A-Za-z0-9 \-/\+]+)", txt, re.I) and re.search(r"Carrier[:\s]*([A-Za-z0-9 \-/\+]+)", txt, re.I).group(1))
        iccid     = first(re.search(r"ICCID[:\s]*([0-9A-Fa-f]+)", txt, re.I) and re.search(r"ICCID[:\s]*([0-9A-Fa-f]+)", txt, re.I).group(1))
        imei      = first(re.search(r"IMEI[:\s]*([0-9]+)", txt, re.I) and re.search(r"IMEI[:\s]*([0-9]+)", txt, re.I).group(1))
        public_ip = first(re.search(r"Public\s*IP[:\s]*([0-9\.]+)", txt, re.I) and re.search(r"Public\s*IP[:\s]*([0-9\.]+)", txt, re.I).group(1))
        sigm      = re.search(r"(RSRP|Signal)[^0-9\-]*([\-]?\d{2,3})", txt, re.I)
        signal    = sigm.group(2) if sigm else None

    out.update({
        "carrier": carrier, "signal": signal,
        "iccid": iccid, "imei": imei, "public_ip": public_ip
    })

    print(json.dumps(out, indent=2))
    try: open(OUTFILE,"w").write(json.dumps(out, indent=2))
    except: pass

if __name__ == "__main__":
    main()
