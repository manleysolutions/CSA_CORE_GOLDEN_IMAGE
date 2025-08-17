#!/usr/bin/env python3
import os, json, re, socket, subprocess, sys, ipaddress, time

ROOT = f"/home/{os.getenv('USER','pi')}/csav1-core"
CONFIG = f"{ROOT}/config.json"

def load_config():
    try:
        with open(CONFIG, "r") as f:
            return json.load(f)
    except Exception:
        return {}

def ping_ok(ip, count=1, timeout=1):
    try:
        return subprocess.run(
            ["ping","-c",str(count),"-W",str(timeout),ip],
            capture_output=True, text=True, timeout=timeout+2
        ).returncode == 0
    except Exception:
        return False

def tcp_open(ip, port, timeout=1.0):
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(timeout)
        s.connect((ip, port))
        s.close()
        return True
    except Exception:
        return False

def http_get(ip, port=80, path="/", timeout=2.5, tls=False):
    # use curl if present (simplifies TLS/no-verify); fall back to openssl s_client for TLS title scrape if needed
    try:
        if tls:
            cmd = ["curl","-k","-m",str(timeout),f"https://{ip}:{port}{path}"]
        else:
            cmd = ["curl","-m",str(timeout),f"http://{ip}:{port}{path}"]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout+1)
        if r.returncode == 0:
            return r.stdout
    except Exception:
        pass
    return ""

def guess_inseego(text):
    if not text: return False
    patterns = [
        r"Inseego", r"FX3\d{2,3}", r"MiFi", r"Skyus", r"5G Indoor", r"NR510", r"FX3100", r"FX3110"
    ]
    return any(re.search(p, text, re.I) for p in patterns)

def guess_cisco_ata(text):
    if not text: return False
    patterns = [
        r"Cisco\s*ATA", r"ATA\s*191", r"ATA\s*192", r"Linksys\s*SPA", r"Voice\s*Gateway"
    ]
    return any(re.search(p, text, re.I) for p in patterns)

def get_default_iface_cidr():
    # Determine the CIDR of the default route's interface
    try:
        # get default route iface
        r = subprocess.run(["ip","route","show","default"], capture_output=True, text=True)
        m = re.search(r"default via [^\s]+ dev (\S+)", r.stdout)
        if not m: return None
        iface = m.group(1)
        # get that iface IPv4 + prefix
        r2 = subprocess.run(["ip","-o","-f","inet","addr","show",iface], capture_output=True, text=True)
        m2 = re.search(r"inet (\d+\.\d+\.\d+\.\d+)/(\d+)", r2.stdout)
        if not m2: return None
        ip = m2.group(1); pfx = int(m2.group(2))
        return f"{ip}/{pfx}"
    except Exception:
        return None

def hosts_from_cidr(cidr):
    try:
        net = ipaddress.ip_network(cidr, strict=False)
        return [str(h) for h in net.hosts()]
    except Exception:
        return []

def fingerprint_host(ip):
    # quick checks
    alive = ping_ok(ip)
    if not alive:
        return {"ip": ip, "alive": False, "ports": [], "type": "unknown", "match": None}

    open_ports = []
    for p in (80, 443, 5060):
        if tcp_open(ip, p): open_ports.append(p)

    dev_type, match = "unknown", None
    body80 = http_get(ip, 80, "/")
    body443 = http_get(ip, 443, "/", tls=True) if 443 in open_ports else ""
    scan_text = (body80 or "") + "\n" + (body443 or "")

    if guess_inseego(scan_text):
        dev_type, match = "inseego", "signature: web-ui"
    elif guess_cisco_ata(scan_text):
        dev_type, match = "ata", "signature: web-ui"

    return {"ip": ip, "alive": True, "ports": open_ports, "type": dev_type, "match": match}

def try_config_targets(cfg):
    res = []
    # Inseego
    base = (((cfg.get("providers") or {}).get("inseego") or {}).get("base_url") or "").strip()
    if base.startswith("http://") or base.startswith("https://"):
        try:
            host = re.sub(r"^https?://","",base).split("/")[0]
            host = host.split(":")[0]
            res.append(fingerprint_host(host))
        except Exception:
            pass
    # ATA
    ata_ip = (((cfg.get("providers") or {}).get("ata") or {}).get("ip") or "").strip()
    if ata_ip:
        res.append(fingerprint_host(ata_ip))
    return res

def discover_lan(limit=256):
    # Sweep default LAN; fingerprint responsive hosts
    cidr = get_default_iface_cidr()
    if not cidr:
        return {"error": "no default route / cidr detected", "found": []}
    hosts = hosts_from_cidr(cidr)
    # bound scan to 256 to avoid long runs
    if len(hosts) > limit: hosts = hosts[:limit]
    found = []
    for ip in hosts:
        # quick ping and fingerprint only if alive to save time
        if ping_ok(ip, timeout=1):
            found.append(fingerprint_host(ip))
    return {"cidr": cidr, "found": found}

def main():
    cfg = load_config()
    summary = {
        "ts": int(time.time()),
        "config_targets": [],
        "discovery": {}
    }

    # 1) Try configured targets first
    summary["config_targets"] = try_config_targets(cfg)

    # If neither identified nor alive, try discovery
    need_discovery = True
    for r in summary["config_targets"]:
        if r.get("alive"):
            need_discovery = False
            break

    # 2) Lightweight LAN discovery (first 256 hosts)
    if need_discovery:
        summary["discovery"] = discover_lan(limit=256)

    print(json.dumps(summary, indent=2))

    # Optional exit codes
    # Exit 0 if we found at least one alive ATA or Inseego either by config or discovery
    ok = False
    for r in summary["config_targets"]:
        if r.get("alive") and r.get("type") in ("inseego","ata"):
            ok = True
    for r in summary.get("discovery",{}).get("found",[]):
        if r.get("alive") and r.get("type") in ("inseego","ata"):
            ok = True
    sys.exit(0 if ok else 1)

if __name__ == "__main__":
    main()
