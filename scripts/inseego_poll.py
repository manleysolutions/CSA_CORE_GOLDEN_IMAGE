#!/usr/bin/env python3
# Inseego modem poller
# - Reads /home/<user>/csav1-core/config.json
# - Tries several JSON endpoints (token or basic auth); falls back to HTML
# - Writes normalized JSON to logs/inseego_status.json

import os, json, time
import requests

ROOT = f"/home/{os.getenv('USER','pi')}/csav1-core"
CONFIG = f"{ROOT}/config.json"
LOGS = f"{ROOT}/logs"
OUT = f"{LOGS}/inseego_status.json"

ENDPOINTS = [
    "/api/network",
    "/api/device",
    "/api/status",
    "/api/wan",
    "/api/wwan",
    "/api/radio",
    "/api/info",
    "/"
]

def load_cfg():
    try:
        with open(CONFIG, "r") as f:
            return json.load(f)
    except Exception:
        return {}

def auth_headers(cfg):
    h = {"Accept": "application/json"}
    token = ((cfg.get("providers") or {}).get("inseego") or {}).get("api_token", "")
    token = (token or "").strip()
    if token:
        h["Authorization"] = f"Bearer {token}"
    return h

def basic_auth(cfg):
    ins = (cfg.get("providers") or {}).get("inseego") or {}
    u = (ins.get("username") or "").strip()
    p = (ins.get("password") or "").strip()
    return (u, p) if (u and p) else None

def best_json(d):
    out = {}
    # identity
    for k in ("iccid","imei","imsi","msisdn","mdn","carrier","operator"):
        v = d.get(k)
        if v not in (None, ""): out[k] = v
    # radio/tech/signal
    for k in ("rat","technology","network_type"):
        v = d.get(k)
        if v not in (None, ""): out[k] = v
    for k in ("rsrp","rsrq","sinr","rssi","bars","signal","signal_strength"):
        v = d.get(k)
        if v not in (None, ""):
            out.setdefault("signal", {})[k] = v
    # network
    for k in ("ip","ipv4","ipv6","wan_ip","apn","gateway","dns"):
        v = d.get(k)
        if v not in (None, ""):
            out.setdefault("network", {})[k] = v
    # status flags
    for k in ("connected","registered","roaming","sim_state","sim_status"):
        v = d.get(k)
        if v not in (None, ""):
            out.setdefault("status", {})[k] = v
    return out

def summarize_html(txt):
    s = {}
    if "Inseego" in txt: s["brand"] = "Inseego"
    if "5G" in txt: s["tech_hint"] = "5G"
    elif "LTE" in txt: s["tech_hint"] = "LTE"
    return s

def poll_once(cfg):
    os.makedirs(LOGS, exist_ok=True)
    base = (((cfg.get("providers") or {}).get("inseego")) or {}).get("base_url","").rstrip("/")
    if not base:
        return {"ok": False, "error": "No base_url in config.providers.inseego.base_url"}

    headers = auth_headers(cfg)
    auth = basic_auth(cfg)
    tried = []
    last_err = None

    for path in ENDPOINTS:
        url = f"{base}{path}"
        tried.append(url)
        try:
            r = requests.get(url, headers=headers, auth=auth, timeout=5)
            ct = (r.headers.get("Content-Type") or "").lower()
            if "application/json" in ct:
                data = r.json()
                if isinstance(data, dict) and isinstance(data.get("data"), dict):
                    norm = best_json(data["data"])
                elif isinstance(data, dict):
                    norm = best_json(data)
                elif isinstance(data, list) and data and isinstance(data[0], dict):
                    norm = best_json(data[0])
                else:
                    norm = {}
                return {"ok": True, "url": url, "http": r.status_code, "normalized": norm, "raw": data}
            else:
                snippet = r.text[:800]
                return {"ok": True, "url": url, "http": r.status_code, "normalized": summarize_html(snippet), "raw_html_snippet": snippet}
        except Exception as e:
            last_err = f"{type(e).__name__}: {e}"

    return {"ok": False, "tried": tried, "error": "All probes failed", "last_err": last_err}

def main():
    cfg = load_cfg()
    rep = poll_once(cfg)
    rep["ts"] = int(time.time())
    with open(OUT, "w") as f:
        json.dump(rep, f, indent=2)
    print(json.dumps(rep, indent=2))

if __name__ == "__main__":
    main()
