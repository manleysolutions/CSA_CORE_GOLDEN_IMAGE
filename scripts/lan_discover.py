#!/usr/bin/env python3
import os, re, ipaddress, json, socket, ssl, subprocess, time

ROOT   = f"/home/{os.getenv('USER','pi')}/csav1-core"
CONFIG = f"{ROOT}/config.json"
TIMEOUT = 1.2

INSEEGO_PATTERNS = [
    r"\bInseego\b", r"\bMiFi\b", r"\bFX3\d{2,3}\b", r"\bSkyus\b", r"\bNR510\b", r"\bFX3100\b", r"\bFX3110\b",
    r"/inseego/", r"X-Inseego", r"window\.INSEEGO"
]
CISCO_ATA_PATTERNS = [
    r"\bCisco\b.*\bATA\b", r"\bATA\s*191\b", r"\bATA\s*192\b", r"Linksys.*SPA", r"Voice.*Gateway"
]

def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True, check=False)

def get_cidr():
    r = run(["bash","-lc","ip route | awk '/default/ {print $5; exit}'"])
    iface = r.stdout.strip()
    if not iface: return None
    r = run(["bash","-lc", f"ip -4 addr show dev {iface} | awk '/inet / {{print $2; exit}}'"])
    return r.stdout.strip()

def hosts(cidr, limit=512):
    try:
        net = ipaddress.ip_network(cidr, strict=False)
        h = [str(x) for x in net.hosts()]
        return h[:limit]
    except: return []

def tcp_open(ip, port):
    try:
        s=socket.socket(socket.AF_INET, socket.SOCK_STREAM); s.settimeout(TIMEOUT)
        s.connect((ip,port)); s.close(); return True
    except: return False

def curl_headers(ip, port, tls=False):
    scheme = "https" if tls else "http"
    r = run(["curl","-k","-m","2","-I",f"{scheme}://{ip}:{port}/"])
    return r.stdout if r.returncode==0 else ""

def curl_body(ip, port, tls=False):
    scheme = "https" if tls else "http"
    r = run(["curl","-k","-m","3","-L",f"{scheme}://{ip}:{port}/"])
    return r.stdout if r.returncode==0 else ""

def match_any(text, pats):
    t = text or ""
    for p in pats:
        if re.search(p, t, re.I|re.M): return True
    return False

def classify(ip):
    hdr80 = curl_headers(ip,80,False) if tcp_open(ip,80) else ""
    hdr443= curl_headers(ip,443,True)  if tcp_open(ip,443) else ""
    body  = ""
    if hdr443: body = curl_body(ip,443,True)
    if not body and hdr80: body = curl_body(ip,80,False)
    blob = "\n".join([hdr80, hdr443, body])

    kind = "unknown"
    if match_any(blob, INSEEGO_PATTERNS): kind = "inseego"
    elif match_any(blob, CISCO_ATA_PATTERNS): kind = "ata"
    elif tcp_open(ip,5060): kind = "ata"  # SIP hint

    ports = [p for p in (80,443,5060) if tcp_open(ip,p)]
    return {"ip": ip, "type": kind, "ports": ports, "hdr80": bool(hdr80), "hdr443": bool(hdr443)}

def update_config(inseego_ip, ata_ip):
    try: cfg = json.load(open(CONFIG))
    except: cfg = {}
    cfg.setdefault("providers", {})
    cfg["providers"].setdefault("inseego", {})
    cfg["providers"].setdefault("ata", {})
    changed=False
    if inseego_ip and cfg["providers"]["inseego"].get("base_url") != f"http://{inseego_ip}":
        cfg["providers"]["inseego"]["base_url"] = f"http://{inseego_ip}"
        changed=True
    if ata_ip and cfg["providers"]["ata"].get("ip") != ata_ip:
        cfg["providers"]["ata"]["ip"] = ata_ip
        changed=True
    if changed:
        tmp = CONFIG + ".tmp"
        with open(tmp,"w") as f: json.dump(cfg,f,indent=2)
        os.replace(tmp, CONFIG)
    return changed

def main():
    cidr = get_cidr()
    if not cidr:
        print(json.dumps({"ok": False, "error": "no IPv4 CIDR"})); return
    ips = hosts(cidr, limit=512)

    # fast up-hosts via nmap ping sweep (optional but faster than pinging all)
    r = run(["bash","-lc", f"nmap -sn {cidr} -oG - | awk '/Status: Up/ {{print $2}}'"])
    live = [ln.strip() for ln in r.stdout.splitlines() if ln.strip()] or ips

    found=[]
    for ip in live:
        try:
            found.append(classify(ip))
        except Exception:
            continue

    inseego_ip = next((x["ip"] for x in found if x["type"]=="inseego"), None)
    ata_ip     = next((x["ip"] for x in found if x["type"]=="ata"), None)
    changed = update_config(inseego_ip, ata_ip)

    print(json.dumps({
        "ok": True, "subnet": cidr, "scanned": len(live),
        "inseego": inseego_ip, "ata": ata_ip,
        "config_updated": changed,
        "found": found[:25]  # truncate preview
    }, indent=2))

if __name__=="__main__":
    main()
