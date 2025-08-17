#!/usr/bin/env python3
"""
CSA Core Build – Commissioning Script
Voice-guided commissioning with Samantha.
- Prompts for Device ID, Site, E911, Installer contact, Wi-Fi
- Saves to config.json
- Attempts Wi-Fi connection if SSID+password provided
- Announces results via speak.py (hybrid: ElevenLabs if configured, else local)
"""

import os, json, subprocess, time

ROOT = f"/home/{os.getenv('USER','pi')}/csav1-core"
CONFIG = f"{ROOT}/config.json"
SPEAK = f"{ROOT}/scripts/speak.py"

def say(msg: str, pause: float = 0.4):
    """Speak a line using Samantha, with slight pause to prevent overlap."""
    subprocess.run(f'python3 "{SPEAK}" "{msg}"', shell=True)
    time.sleep(pause)

def load_config() -> dict:
    try:
        with open(CONFIG, "r") as f:
            return json.load(f)
    except Exception:
        return {}

def save_config(cfg: dict):
    tmp = CONFIG + ".tmp"
    with open(tmp, "w") as f:
        json.dump(cfg, f, indent=2)
    os.replace(tmp, CONFIG)

def input_cli(prompt: str, default: str = "") -> str:
    if default:
        text = f"{prompt} [{default}]: "
    else:
        text = f"{prompt}: "
    try:
        val = input(text).strip()
        return val or default
    except EOFError:
        return default

def set_wifi(ssid: str, password: str) -> tuple[bool, str]:
    if not ssid:
        return False, "No SSID provided"
    cmd = f'nmcli dev wifi connect "{ssid}" password "{password}"'
    proc = subprocess.run(cmd, shell=True, text=True,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return proc.returncode == 0, proc.stdout.strip()

def ip_addr() -> str:
    out = subprocess.run("hostname -I", shell=True, text=True,
                         stdout=subprocess.PIPE).stdout.strip()
    return out.split()[0] if out else ""

def internet_ok() -> bool:
    return subprocess.run("ping -c1 -W2 8.8.8.8", shell=True).returncode == 0

def main():
    say("Welcome to Central Station commissioning. Let's begin.")
    cfg = load_config()

    # Device meta
    device_id = input_cli("Device ID", (cfg.get("device", {}) or {}).get("device_id", "CSA-NEW"))
    site_name = input_cli("Site name", (cfg.get("device", {}) or {}).get("site_name", "USPS Site"))
    e911 = input_cli("E911 address", (cfg.get("device", {}) or {}).get("e911_address", ""))

    # Installer contact
    sms = input_cli("Installer SMS number (+1-...)", (cfg.get("installer", {}) or {}).get("sms", "+1-949-300-9992"))
    email = input_cli("Installer email", (cfg.get("installer", {}) or {}).get("email", ""))

    # Wi-Fi
    ssid = input_cli("Wi-Fi SSID (leave blank to skip)", "")
    pwd = ""
    if ssid:
        pwd = input_cli("Wi-Fi password", "")

    # Save config
    cfg.setdefault("device", {})["device_id"] = device_id
    cfg["device"]["site_name"] = site_name
    cfg["device"]["e911_address"] = e911
    cfg.setdefault("installer", {})["sms"] = sms
    cfg["installer"]["email"] = email
    cfg.setdefault("network", {}).setdefault("wifi", {})["ssid"] = ssid
    cfg["network"]["wifi"]["password"] = pwd
    save_config(cfg)

    say(f"Device {device_id} set for site {site_name}.")
    if e911:
        say("E nine one one address saved.")

    # Connect Wi-Fi if provided
    if ssid:
        say(f"Connecting to Wi-Fi network {ssid}.")
        ok, detail = set_wifi(ssid, pwd)
        if ok:
            say("Wi-Fi connected successfully.")
        else:
            say("Wi-Fi connection failed. You may use Ethernet or cellular.")
        time.sleep(0.5)

    ip = ip_addr()
    if ip:
        say(f"My IP address is {ip}.")
    else:
        say("No IP address detected. Please check cables or Wi-Fi.")

    if internet_ok():
        say("Internet connectivity confirmed.")
    else:
        say("No internet connectivity detected. Continuing in offline mode.")

    say("Commissioning complete. Thank you.")
    print("Commissioning complete. Current config:")
    print(json.dumps(cfg, indent=2))

if __name__ == "__main__":
    main()
