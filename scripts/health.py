#!/usr/bin/env python3
import os, json, subprocess, time, socket, sys

CONFIG = "/home/{user}/csav1-core/config.json".format(user=os.getenv("USER","pi"))

def sh(cmd):
    return subprocess.run(cmd, shell=True, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT).stdout.strip()

def load_config():
    try:
        with open(CONFIG,"r") as f: return json.load(f)
    except: return {}

def ping(host, count=2):
    out = sh(f"ping -c {count} -W 2 {host}")
    return "0% packet loss" in out or " 0% packet loss" in out

def check_internet():
    # DNS then HTTP
    try:
        socket.gethostbyname("google.com")
        return True
    except: return False

def check_http(url):
    try:
        import requests
        r = requests.get(url, timeout=5)
        return r.status_code, r.elapsed.total_seconds()
    except Exception as e:
        return f"error: {e}", None

def ata_status(cfg):
    ip = cfg.get("providers",{}).get("ata",{}).get("ip","")
    if not ip: return {"reachable": False, "note": "No ATA IP in config"}
    reachable = ping(ip,1)
    return {"ip": ip, "reachable": reachable}

def modem_status(cfg):
    base = cfg.get("providers",{}).get("inseego",{}).get("base_url","")
    if not base: return {"reachable": False, "note": "No Inseego base_url"}
    code, rt = check_http(base)
    ok = (isinstance(code,int) and 200 <= code < 500)
    return {"url": base, "http_code": code, "reach_ok": ok, "rtt_s": rt}

def sip_status(cfg):
    # Placeholder: we’ll use Telnyx API later; for now just show if key present.
    tel = cfg.get("providers",{}).get("telnyx",{})
    return {
        "configured": bool(tel.get("api_key")),
        "from_number": tel.get("from_number", ""),
        "psap_number": tel.get("psap_number","")
    }

def battery_status():
    # Placeholder (wire up GPIO/I2C later)
    return {"present": False, "percent": None, "note": "Battery telemetry not wired yet"}

def network_status(cfg):
    wifi = sh("iwgetid -r")
    ip = sh("hostname -I").split()[0] if sh("hostname -I") else ""
    gw = sh("ip route | awk '/default/ {print $3; exit}'")
    inet = check_internet()
    dns = sh("cat /etc/resolv.conf | grep -i nameserver | head -n1 | awk '{print $2}'")
    return {"ip": ip, "gateway": gw, "dns": dns, "wifi_ssid": wifi, "internet_ok": inet}

def main():
    cfg = load_config()
    report = {
        "device_id": cfg.get("device",{}).get("device_id",""),
        "site": cfg.get("device",{}).get("site_name",""),
        "ts": int(time.time()),
        "network": network_status(cfg),
        "modem": modem_status(cfg),
        "ata": ata_status(cfg),
        "sip": sip_status(cfg),
        "battery": battery_status()
    }
    print(json.dumps(report, indent=2))

if __name__ == "__main__":
    main()
