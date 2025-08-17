#!/usr/bin/env python3
import os, json, re, subprocess, socket, time

ROOT = f"/home/{os.getenv('USER','pi')}/csav1-core"
CONFIG = f"{ROOT}/config.json"

def cfg():
    try: return json.load(open(CONFIG))
    except: return {}

def ata_ip():
    return (((cfg().get("providers") or {}).get("ata") or {}).get("ip") or "").strip()

def ping_ok(ip):
    try:
        return subprocess.run(["ping","-c","1","-W","1",ip], capture_output=True).returncode==0
    except: return False

def tcp_open(ip, port, timeout=1.5):
    try:
        s=socket.socket(socket.AF_INET, socket.SOCK_STREAM); s.settimeout(timeout); s.connect((ip,port)); s.close(); return True
    except: return False

def curl(url, timeout=4):
    try:
        r = subprocess.run(["curl","-k","-m",str(timeout),"-L",url], capture_output=True, text=True, timeout=timeout+1)
        return r.stdout if r.returncode==0 else ""
    except: return ""

def sip_udp_options(ip, timeout=2.0):
    """
    Send a minimal SIP OPTIONS via UDP to ip:5060 and wait for a response.
    Returns dict: {"sent": True, "got_reply": True/False, "status": "200"/.../None, "raw": "..."}
    """
    msg = (
        "OPTIONS sip:{} SIP/2.0\r\n"
        "Via: SIP/2.0/UDP 0.0.0.0:5060;branch=z9hG4bK-CSA\r\n"
        "From: <sip:csa@local>;tag=csatag\r\n"
        "To: <sip:probe@local>\r\n"
        "Call-ID: csa-check-001\r\n"
        "CSeq: 1 OPTIONS\r\n"
        "Max-Forwards: 70\r\n"
        "Contact: <sip:csa@0.0.0.0>\r\n"
        "Content-Length: 0\r\n\r\n"
    ).format(ip)
    out = {"sent": False, "got_reply": False, "status": None, "raw": None}
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(timeout)
        s.sendto(msg.encode("ascii", "ignore"), (ip, 5060))
        out["sent"] = True
        try:
            data, _ = s.recvfrom(4096)
            raw = data.decode("latin1","ignore")
            out["raw"] = raw
            m = re.match(r"SIP/2\.0\s+(\d+)", raw)
            if m:
                out["status"] = m.group(1)
            out["got_reply"] = True
        except socket.timeout:
            out["got_reply"] = False
        finally:
            s.close()
    except Exception:
        pass
    return out

def main():
    ip = ata_ip()
    res = {
        "ts": int(time.time()),
        "ip": ip,
        "ok": False,
        "icmp_ok": False,
        "https": False,
        "http": False,
        "sip_hint_tcp": False,
        "sip_options_udp": None,
        "model": None,
        "title": None,
        "error": None
    }
    if not ip:
        res["error"] = "No ATA IP configured (config.providers.ata.ip)"
        print(json.dumps(res, indent=2)); return

    res["icmp_ok"] = ping_ok(ip)

    # Try web (some ATAs disable it; harmless checks)
    res["https"] = tcp_open(ip,443)
    res["http"]  = tcp_open(ip,80)
    html = ""
    if res["https"]:
        html = curl(f"https://{ip}/", timeout=5)
    if not html and res["http"]:
        html = curl(f"http://{ip}/", timeout=4)
    m = re.search(r"<title>(.*?)</title>", html or "", re.I|re.S)
    res["title"] = m.group(1).strip() if m else None
    mm = re.search(r"(Cisco\s*ATA\s*\d{3})", html or "", re.I)
    res["model"] = mm.group(1) if mm else ("Cisco ATA" if re.search(r"Cisco", html or "", re.I) else None)

    # TCP 5060 is rare; check anyway
    res["sip_hint_tcp"] = tcp_open(ip,5060)

    # NEW: UDP SIP OPTIONS probe (no sudo)
    res["sip_options_udp"] = sip_udp_options(ip)

    # Consider device OK if any of these are true
    res["ok"] = any([
        res["https"], res["http"], res["sip_hint_tcp"],
        res["sip_options_udp"]["got_reply"] if res["sip_options_udp"] else False,
        res["icmp_ok"]
    ])

    print(json.dumps(res, indent=2))

if __name__ == "__main__":
    import json
    main()
