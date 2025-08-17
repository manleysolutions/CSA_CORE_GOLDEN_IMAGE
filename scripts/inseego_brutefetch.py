#!/usr/bin/env python3
"""
inseego_brutefetch.py
- Logs in using several known patterns (goform + common /api/* logins)
- Probes a curated list of likely JSON endpoints for FX3100-class UIs
- Saves every response under logs/inseego_probe/
- Extracts IMEI/Serial/MSISDN/ICCIDs/Public IP/Carrier/Signal into logs/inseego_ident.json
"""

import os, re, json, requests, time
from pathlib import Path
from urllib.parse import urlparse

USER = os.getenv("USER","csa")
ROOT = Path(f"/home/{USER}/csav1-core")
CFG  = ROOT / "config.json"
LOGS = ROOT / "logs"
DUMP = LOGS / "inseego_probe"
TIMEOUT = 6

def load_cfg():
    try: return json.load(open(CFG))
    except Exception: return {}

def S():
    s = requests.Session()
    s.headers.update({"User-Agent":"CSA/FX3100-brute"})
    return s

def save_text(name, text):
    p = DUMP / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8", errors="ignore")

def try_logins(sess, base, user, pw):
    ok = False
    attempts = []

    def post(path, data=None, json_body=None):
        url = f"{base}{path}"
        try:
            if json_body is not None:
                r = sess.post(url, json=json_body, timeout=TIMEOUT)
            else:
                r = sess.post(url, data=(data or {}), timeout=TIMEOUT)
            attempts.append({"path":path, "code":r.status_code, "len":len(r.text)})
            save_text(f"login{path.replace('/','_') or '_root'}.txt", r.text)
            return r
        except Exception as e:
            attempts.append({"path":path, "error":str(e)})
            return None

    # goform pattern
    post("/goform/goform_set_cmd", {"isTest":"false","goformId":"LOGIN","username":user,"password":pw})
    # older CGI
    post("/login.cgi", {"UserName":user, "Password":pw})
    # guessy API logins
    post("/api/auth/login", {"username":user, "password":pw})
    post("/api/login", {"username":user, "password":pw})
    post("/api/v1/login", {"username":user, "password":pw})
    post("/ux/auth/login", {"username":user, "password":pw})
    post("/auth/login", {"username":user, "password":pw})
    post("/api/auth/login", json_body={"username":user,"password":pw})
    post("/api/v1/login", json_body={"username":user,"password":pw})

    # If any set a cookie (very common), we’ll have it now; we’ll just proceed.
    return attempts

CANDIDATES = [
    # device / modem / sim identity
    "/api/device/info", "/api/device/basic", "/api/device/status",
    "/api/router/info", "/api/router/status",
    "/api/modem/status", "/api/modem/info",
    "/api/mobile/status", "/api/mobile/info",
    "/api/net/status", "/api/network/status",
    "/api/sim/status", "/api/sim/info",
    "/api/wan/status", "/api/wan/info",
    "/status.json", "/api/status",
    # sometimes under ux paths
    "/ux/api/device/info", "/ux/api/router/status",
    # goform “get cmd” (rare on this model but cheap to try)
    "/goform/goform_get_cmd?cmd=imei,msisdn,iccid,iccid2,wan_ipaddr,operator,signalbar",
]

def fetch_all(sess, base):
    results = []
    for path in CANDIDATES:
        url = f"{base}{path}"
        try:
            r = sess.get(url, timeout=TIMEOUT, allow_redirects=True)
            body = r.text
            results.append({"path":path, "code":r.status_code, "len":len(body)})
            save_text(f"probe{path.replace('/','_') or '_root'}.txt", body)
        except Exception as e:
            results.append({"path":path, "error":str(e)})
    return results

def extract(one_big_text):
    out = {"imei":None,"serial":None,"msisdn":None,"iccids":[],
           "public_ip":None,"carrier":None,"signal":None,"model":None}

    def rx1(pats):
        for p in pats:
            m = re.search(p, one_big_text, re.I)
            if m: return m.group(1).strip()
        return None

    # JSON-key style catches
    out["imei"]   = out["imei"]   or rx1([r'"imei"\s*:\s*"([0-9]{14,17})"', r'"device_imei"\s*:\s*"([0-9]{14,17})"'])
    out["serial"] = out["serial"] or rx1([r'"serial(?:_number)?"\s*:\s*"([A-Za-z0-9\-_]+)"', r'"sn"\s*:\s*"([A-Za-z0-9\-_]+)"'])
    out["msisdn"] = out["msisdn"] or rx1([r'"msisdn"\s*:\s*"(\+?\d{7,15})"', r'"phone(?:_number)?"\s*:\s*"(\+?\d{7,15})"'])
    out["public_ip"] = out["public_ip"] or rx1([r'"wan_ip(?:addr)?"\s*:\s*"([0-9\.]{7,15})"', r'"public_ip"\s*:\s*"([0-9\.]{7,15})"'])
    out["carrier"]   = out["carrier"]   or rx1([r'"(operator|carrier)"\s*:\s*"([A-Za-z0-9 \-]+)"'])
    if isinstance(out["carrier"], tuple): out["carrier"]=out["carrier"][1]
    out["signal"]    = out["signal"]    or rx1([r'"(rssi|rsrp|signal|signalbar|signal_strength)"\s*:\s*"([\-]?\d{1,3})"'])
    if isinstance(out["signal"], tuple): out["signal"]=out["signal"][1]
    # ICCIDs as list or singles
    iccids_j = re.findall(r'"iccid\d*"\s*:\s*"(\d+)"', one_big_text, flags=re.I)
    iccids_p = re.findall(r'\b(89\d{17,21})\b', one_big_text)
    seen=set(); icc = []
    for x in iccids_j + iccids_p:
        if x not in seen:
            seen.add(x); icc.append(x)
    out["iccids"] = icc

    # Model hints
    out["model"] = out["model"] or rx1([r'\bFX3100-1\b', r'"model"\s*:\s*"([A-Za-z0-9\-_\. ]+)"'])
    # Fallback textual scans
    out["imei"]   = out["imei"]   or rx1([r'\bIMEI[:\s]*([0-9]{14,17})'])
    out["serial"] = out["serial"] or rx1([r'\bSerial(?: Number)?[:\s]*([A-Za-z0-9\-_]+)'])
    out["msisdn"] = out["msisdn"] or rx1([r'\bMSISDN[:\s]*(\+?\d{7,15})', r'\bPhone(?: Number)?[:\s]*(\+?\d{7,15})'])

    return out

def main():
    cfg = load_cfg()
    pp  = (cfg.get("providers") or {}).get("inseego",{}) or {}
    base = (pp.get("base_url") or "http://192.168.1.1").rstrip("/")
    user = pp.get("username","admin")
    pw   = pp.get("password","")

    LOGS.mkdir(parents=True, exist_ok=True)
    DUMP.mkdir(parents=True, exist_ok=True)

    sess = S()
    login_attempts = try_logins(sess, base, user, pw)
    probed = fetch_all(sess, base)

    # Combine and extract
    big_text = ""
    for name in sorted(DUMP.glob("probe*.txt")):
        try: big_text += name.read_text(encoding="utf-8", errors="ignore") + "\n"
        except: pass
    ident = extract(big_text)

    out = {
        "ok": bool(big_text),
        "base_url": base,
        "lan_ip": urlparse(base).hostname or base,
        **ident,
        "meta": {
            "login_attempts": login_attempts,
            "probed": probed
        }
    }

    (LOGS/"inseego_ident.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(json.dumps(out, indent=2))

if __name__ == "__main__":
    main()
