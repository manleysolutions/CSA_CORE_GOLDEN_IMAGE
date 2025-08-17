#!/usr/bin/env python3
import os, re, json, subprocess

ROOT   = f"/home/{os.getenv('USER','pi')}/csav1-core"
CONFIG = f"{ROOT}/config.json"

def run(cmd, timeout=120):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)

def curl(url):
    r = run(["curl","-k","-m","3","-L",url], timeout=6)
    return r.stdout if r.returncode==0 else ""

def update_config(ip):
    try: cfg = json.load(open(CONFIG))
    except: cfg = {}
    cfg.setdefault("providers", {}).setdefault("ata", {})
    changed = (cfg["providers"]["ata"].get("ip") != ip)
    if changed:
        tmp = CONFIG + ".tmp"
        cfg["providers"]["ata"]["ip"] = ip
        with open(tmp,"w") as f: json.dump(cfg,f,indent=2)
        os.replace(tmp, CONFIG)
    return changed

def main():
    # TCP scan only (no root): 80,443,5060
    r = run(["bash","-lc","ip -o -f inet addr show | awk '/scope global/ {print $4; exit}'"])
    cidr = r.stdout.strip()
    if not cidr:
        print(json.dumps({"ok": False, "error":"no cidr"})); return

    scan = run(["bash","-lc", f"nmap -sT -p 80,443,5060 --open --max-retries 1 --host-timeout 3s {cidr} -oG -"])
    if scan.returncode != 0:
        print(json.dumps({"ok": False, "error":"nmap tcp failed", "cidr": cidr})); return

    candidates = []
    for line in scan.stdout.splitlines():
        if not line.startswith("Host: "): continue
        m = re.search(r"Host:\s+(\d+\.\d+\.\d+\.\d+)", line)
        if not m: continue
        ip = m.group(1)
        ports = re.search(r"Ports:\s+(.*)", line)
        ports_s = ports.group(1) if ports else ""
        p80   = "80/open/tcp" in ports_s
        p443  = "443/open/tcp" in ports_s
        p5060 = "5060/open/tcp" in ports_s  # tcp 5060, UDP requires sudo
        candidates.append((ip,p80,p443,p5060))

    ata_ip = None
    preview = []
    for ip,p80,p443,p5060 in candidates:
        html = ""
        if p443: html = curl(f"https://{ip}/")
        if not html and p80: html = curl(f"http://{ip}/")
        is_cisco = bool(re.search(r"Cisco", html, re.I))
        is_ata   = bool(re.search(r"\bATA\s*(191|192)\b", html, re.I)) or "Voice Gateway" in html
        preview.append({"ip": ip, "p80":p80, "p443":p443, "p5060_tcp":p5060, "is_cisco":is_cisco, "is_ata":is_ata})
        if is_cisco or is_ata or p5060:
            ata_ip = ip
            break

    changed = update_config(ata_ip) if ata_ip else False
    print(json.dumps({"ok": True, "cidr": cidr, "ata_ip": ata_ip, "config_updated": changed, "preview": preview[:15]}, indent=2))

if __name__ == "__main__":
    main()
