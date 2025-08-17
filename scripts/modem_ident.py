#!/usr/bin/env python3
"""
inseego_ident.py (max probe)
- Tries multiple generations of Inseego/Quectel UIs:
  * Login flows: classic form + "goform" LOGIN
  * HTML pages: status.cgi, status.asp, home.asp, index.html, data/status.html …
  * JSON APIs: /api/*, /status.json …
  * goform GET: goform_get_cmd?cmd=imei,msisdn,iccid,iccid2,wan_ipaddr,operator,signalbar
- Saves all responses to logs/inseego_probe/ for inspection
- Scans *all* text with regex to extract fields
- Prints JSON and writes logs/inseego_ident.json
"""
import os, re, json, time, requests
from pathlib import Path
from urllib.parse import urlparse, urlencode

USER = os.getenv("USER","csa")
ROOT = Path(f"/home/{USER}/csav1-core")
CFG  = ROOT / "config.json"
LOGS = ROOT / "logs"
DUMP = LOGS / "inseego_probe"

TIMEOUT = 6

HTML_PATHS = [
    "/status.cgi", "/status.asp", "/index.html", "/home.asp",
    "/data/status.html", "/adm/status.html", "/modem/status.html",
]
JSON_PATHS = [
    "/api/model.json", "/api/device/info", "/api/device/basic",
    "/api/status", "/status.json", "/api/network", "/api/net",
]
GO_CMDS = [
    "imei","msisdn","iccid","iccid2","wan_ipaddr",
    "operator","model_name","hardware_version","sw_version","signalbar","rssi","rsrp","rsrq"
]

def load_cfg():
    try: return json.load(open(CFG))
    except Exception: return {}

def base_host(base_url: str) -> str:
    try:
        u = urlparse(base_url)
        return u.hostname or base_url.replace("http://","").replace("https://","")
    except Exception:
        return base_url

def sess_new():
    s = requests.Session()
    s.headers.update({"User-Agent":"CSA/1.0"})
    return s

def try_login_classic(sess, base_url, user, pwd):
    for path in ("/login.cgi","/goform/login","/index.html"):
        try:
            sess.post(f"{base_url}{path}",
                      data={"UserName":user,"Password":pwd},
                      timeout=TIMEOUT)
        except Exception:
            pass

def try_login_goform(sess, base_url, user, pwd):
    # common pattern on some UIs
    try:
        payload = {
            "isTest": "false",
            "goformId": "LOGIN",
            "username": user,
            "password": pwd
        }
        r = sess.post(f"{base_url}/goform/goform_set_cmd", data=payload, timeout=TIMEOUT)
        _ = r.text  # ignore result; cookies may be set
    except Exception:
        pass

def fetch_all(sess, base_url):
    DUMP.mkdir(parents=True, exist_ok=True)
    collected = {"html":{}, "json":{}, "goform":{}}

    # HTML pages
    for p in HTML_PATHS:
        try:
            r = sess.get(f"{base_url}{p}", timeout=TIMEOUT, allow_redirects=True)
            if r.ok and r.text:
                collected["html"][p] = r.text
                (DUMP / (p.strip("/").replace("/","_") or "root") ).with_suffix(".html").write_text(r.text, encoding="utf-8", errors="ignore")
        except Exception:
            pass

    # JSON endpoints
    for p in JSON_PATHS:
        try:
            r = sess.get(f"{base_url}{p}", timeout=TIMEOUT)
            if r.ok:
                try:
                    j = r.json()
                    collected["json"][p] = j
                    (DUMP / (p.strip("/").replace("/","_") or "root")).with_suffix(".json").write_text(json.dumps(j, indent=2), encoding="utf-8")
                except Exception:
                    # If it's not JSON, save as text for regex scan anyway
                    collected["html"][p] = r.text
                    (DUMP / (p.strip("/").replace("/","_") or "root")).with_suffix(".txt").write_text(r.text, encoding="utf-8", errors="ignore")
        except Exception:
            pass

    # goform get_cmd
    try:
        params = {"cmd": ",".join(GO_CMDS)}
        r = sess.get(f"{base_url}/goform/goform_get_cmd?{urlencode(params)}", timeout=TIMEOUT)
        if r.ok:
            try:
                j = r.json()
                collected["goform"] = j
                (DUMP / "goform.json").write_text(json.dumps(j, indent=2), encoding="utf-8")
            except Exception:
                txt = r.text
                collected["goform"] = {"raw": txt}
                (DUMP / "goform.txt").write_text(txt, encoding="utf-8", errors="ignore")
    except Exception:
        pass

    return collected

def grab(text, patterns):
    for rx in patterns:
        m = re.search(rx, text, re.I)
        if m:
            return m.group(1).strip()
    return None

def extract(collected):
    # Aggregate all text for regex scan
    texts = []
    for v in collected.get("html", {}).values():
        if isinstance(v,str): texts.append(v)
    for v in collected.get("json", {}).values():
        try:
            texts.append(json.dumps(v))
        except Exception:
            pass
    go = collected.get("goform", {})
    if isinstance(go, dict):
        try: texts.append(json.dumps(go))
        except Exception: pass
    elif isinstance(go, str):
        texts.append(go)

    blob = "\n".join(texts)

    out = {"imei":None,"serial":None,"msisdn":None,"iccids":[],"public_ip":None,"carrier":None,"signal":None}

    # Try direct keys first (json/goform)
    def pick(d, *keys):
        for k in keys:
            v = d.get(k)
            if isinstance(v,str) and v.strip(): return v.strip()
        return None

    if isinstance(go, dict):
        out["imei"]   = pick(go, "imei","IMEI","device_imei") or out["imei"]
        out["msisdn"] = pick(go, "msisdn","phone","phone_number") or out["msisdn"]
        cip = pick(go, "wan_ipaddr","wan_ip","public_ip")
        if cip: out["public_ip"] = cip
        out["carrier"] = pick(go, "operator","carrier") or out["carrier"]
        out["signal"]  = pick(go, "signalbar","signal","rssi","rsrp") or out["signal"]
        for key in ("iccid","iccid1","iccid2","sim_iccid"):
            v = go.get(key)
            if isinstance(v,str) and v.strip():
                out["iccids"].append(v.strip())

    # JSON pools
    for jd in collected.get("json", {}).values():
        if not isinstance(jd, dict): continue
        out["imei"]   = out["imei"]   or pick(jd, "imei","IMEI","device_imei")
        out["serial"] = out["serial"] or pick(jd, "serial","serial_number","sn","SN")
        out["msisdn"] = out["msisdn"] or pick(jd, "msisdn","phone","phone_number")
        if not out["iccids"]:
            v = jd.get("iccids") or jd.get("iccid") or jd.get("iccid1") or jd.get("sim_iccid")
            if isinstance(v, list): out["iccids"] = [str(x).strip() for x in v if str(x).strip()]
            elif isinstance(v, str) and v.strip(): out["iccids"] = [v.strip()]
        out["public_ip"] = out["public_ip"] or pick(jd, "public_ip","wan_ip","wan_ipaddr")
        out["carrier"]   = out["carrier"]   or pick(jd, "carrier","operator")
        out["signal"]    = out["signal"]    or pick(jd, "signal","signal_strength","rssi","rsrp","rsrq")

    # Regex fallbacks across all text
    if not out["imei"]:
        out["imei"] = grab(blob, [r"\bIMEI[:\s]*([0-9]{14,17})"])
    if not out["serial"]:
        out["serial"] = grab(blob, [r"\bSerial(?: Number)?[:\s]*([A-Za-z0-9\-]+)", r"\bSN[:\s]*([A-Za-z0-9\-]+)"])
    if not out["msisdn"]:
        out["msisdn"] = grab(blob, [r"\bMSISDN[:\s]*(\+?\d{7,15})", r"\bPhone(?: Number)?[:\s]*(\+?\d{7,15})"])
    if not out["iccids"]:
        # ICCID typically 19-22 digits starting with 89
        iccids = re.findall(r"\b(89\d{17,21})\b", blob)
        out["iccids"] = list(dict.fromkeys(iccids))  # dedupe preserve order
    if not out["public_ip"]:
        out["public_ip"] = grab(blob, [r"\bPublic\s*IP[:\s]*([0-9\.]{7,15})", r"\bWAN\s*IP[:\s]*([0-9\.]{7,15})"])
    if not out["carrier"]:
        out["carrier"] = grab(blob, [r"\bCarrier[:\s]*([A-Za-z0-9 \-]+)", r"\bOperator[:\s]*([A-Za-z0-9 \-]+)"])
    if not out["signal"]:
        out["signal"] = grab(blob, [r"\bSignal(?: Strength)?[:\s]*([\-]?\d{1,3})", r"\bRSSI[:\s]*([\-]?\d{1,3})"])

    # Clean ICCIDs
    if out["iccids"]:
        seen=set(); out["iccids"] = [x for x in out["iccids"] if not (x in seen or seen.add(x))]

    return out

def main():
    cfg = load_cfg()
    p = (cfg.get("providers") or {}).get("inseego",{}) or {}
    base_url = (p.get("base_url") or "http://192.168.1.1").rstrip("/")
    user = p.get("username","admin")
    pwd  = p.get("password","")

    sess = sess_new()

    # Attempt both login patterns
    try_login_classic(sess, base_url, user, pwd)
    try_login_goform(sess, base_url, user, pwd)

    collected = fetch_all(sess, base_url)
    info = extract(collected)

    out = {
        "ok": bool(collected["html"] or collected["json"] or collected["goform"]),
        "base_url": base_url,
        "lan_ip": base_host(base_url),
        **info
    }

    LOGS.mkdir(parents=True, exist_ok=True)
    with open(LOGS/"inseego_ident.json","w") as f: json.dump(out, f, indent=2)

    # also drop a quick summary
    DUMP.mkdir(parents=True, exist_ok=True)
    with open(DUMP/"SUMMARY.json","w") as f: json.dump(out, f, indent=2)

    print(json.dumps(out, indent=2))

if __name__ == "__main__":
    main()
