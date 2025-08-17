#!/usr/bin/env python3
import sys, os, json, subprocess

ROOT = "/home/csa/csav1-core"
PY   = "python3"
SPEAK= f"{ROOT}/scripts/speak.py"
ATA_LINES = f"{ROOT}/scripts/ata_lines.py"
ATA_LINES_LOG = f"{ROOT}/logs/ata_lines.json"

def say(text: str):
    if not text: return
    subprocess.run([PY, SPEAK, text])

def run_json(cmd, timeout=None):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return json.loads(r.stdout) if r.stdout.strip() else {}
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "timeout"}
    except Exception as e:
        return {"ok": False, "error": str(e)}

def cmd_ata_lines():
    # Refresh with a hard timeout so we never hang the voice flow
    try:
        subprocess.run([PY, ATA_LINES], stdout=subprocess.PIPE, text=True, timeout=12)
    except subprocess.TimeoutExpired:
        # proceed to whatever log we already have
        pass

    if not os.path.exists(ATA_LINES_LOG):
        say("I could not read the lines from the Analog Telephone Adapter.")
        return
    try:
        data = json.load(open(ATA_LINES_LOG))
        nums = data.get("lines", [])
        if not nums:
            reason = (data.get("detail") or {}).get("fallback_reason") or data.get("source") or "unknown"
            say(f"No numbers detected for this site. Reason {reason}.")
            print(json.dumps(data, indent=2)); return
        say("Here are the active lines for this site.")
        for i,n in enumerate(nums, start=1):
            spoken = " ".join(list(n.replace("+"," plus ")))
            say(f"Line {i}: {spoken}.")
        print(json.dumps(data, indent=2))
    except Exception as e:
        say(f"Error reading line numbers. {e}")

def cmd_modem_status():
    res = run_json([PY, f"{ROOT}/scripts/inseego_status.py"], timeout=8)
    if res.get("reachable"):
        sig = res.get("signal"); car = res.get("carrier") or "carrier unknown"
        say(f"Modem reachable. Signal {sig} d B m. {car}.")
    else:
        say("Modem not reachable.")
    print(json.dumps(res, indent=2))

def cmd_ata_status():
    res = run_json([PY, f"{ROOT}/scripts/ata_check.py"], timeout=8)
    udp = (res.get("sip_options_udp") or {}).get("got_reply") if isinstance(res.get("sip_options_udp"), dict) else False
    if udp: say("Analog Telephone Adapter reachable over S I P.")
    elif res.get("ok"): say("Analog Telephone Adapter reachable.")
    else: say("Analog Telephone Adapter not reachable.")
    print(json.dumps(res, indent=2))

def cmd_discover():
    res = run_json([PY, f"{ROOT}/scripts/lan_discover.py"], timeout=10)
    msg=[]
    if res.get("inseego"): msg.append(f"Inseego found at {res['inseego']}.")
    if res.get("ata"):     msg.append(f"Analog Telephone Adapter found at {res['ata']}.")
    if not msg: msg.append("No devices discovered on the local network.")
    say(" ".join(msg)); print(json.dumps(res, indent=2))

def cmd_commission():
    subprocess.Popen([PY, f"{ROOT}/scripts/commission.py"])
    say("Starting commissioning. Follow the prompts on the console.")

def usage():
    print("""Usage:
  samantha_hooks.py speak <text...>
  samantha_hooks.py modem_status
  samantha_hooks.py ata_status
  samantha_hooks.py ata_lines
  samantha_hooks.py discover
  samantha_hooks.py commission
""")

def main():
    if len(sys.argv) < 2: usage(); sys.exit(1)
    cmd = sys.argv[1].lower()
    if   cmd == "speak":        say(" ".join(sys.argv[2:]))
    elif cmd == "modem_status": cmd_modem_status()
    elif cmd == "ata_status":   cmd_ata_status()
    elif cmd == "ata_lines":    cmd_ata_lines()
    elif cmd == "discover":     cmd_discover()
    elif cmd == "commission":   cmd_commission()
    else: usage(); sys.exit(1)

if __name__ == "__main__":
    main()
