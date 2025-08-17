#!/usr/bin/env python3
"""
ensure_ata_creds.py
- Ensures config.providers.ata.username/password exist in /home/<user>/csav1-core/config.json
- You can optionally set values via CLI flags or environment variables.

Usage examples:
  python3 ensure_ata_creds.py                          # add placeholders only (if missing)
  python3 ensure_ata_creds.py -u admin -p "secret"     # set explicit values
  ATA_USERNAME=admin ATA_PASSWORD=secret python3 ensure_ata_creds.py
"""

import os, sys, json, argparse, tempfile, shutil, time
from pathlib import Path

ROOT   = Path(f"/home/{os.getenv('USER','pi')}/csav1-core")
CONF   = ROOT / "config.json"
BACKUP = ROOT / f"config.json.bak.{int(time.time())}"

def load_config():
    if not CONF.exists():
        return {}
    try:
        with open(CONF, "r") as f:
            return json.load(f)
    except Exception as e:
        print(f"[WARN] Could not parse {CONF}: {e}. Starting from empty config.")
        return {}

def ensure_paths(cfg: dict):
    cfg.setdefault("providers", {})
    cfg["providers"].setdefault("ata", {})
    return cfg

def mask(s: str):
    if not s:
        return "(empty)"
    if len(s) <= 4:
        return "*" * len(s)
    return s[:2] + "*" * (len(s)-4) + s[-2:]

def write_atomic(cfg: dict):
    tmp = CONF.with_suffix(".tmp")
    with open(tmp, "w") as f:
        json.dump(cfg, f, indent=2)
    # Backup existing config once per run (only if file existed)
    if CONF.exists():
        shutil.copy2(CONF, BACKUP)
    os.replace(tmp, CONF)

def main():
    parser = argparse.ArgumentParser(description="Ensure/Update ATA web credentials in config.json")
    parser.add_argument("-u", "--username", default=os.getenv("ATA_USERNAME", ""),
                        help="ATA web username (or set env ATA_USERNAME)")
    parser.add_argument("-p", "--password", default=os.getenv("ATA_PASSWORD", ""),
                        help="ATA web password (or set env ATA_PASSWORD)")
    args = parser.parse_args()

    cfg = load_config()
    cfg = ensure_paths(cfg)

    ata = cfg["providers"]["ata"]

    # Decide what to write:
    # - If user provided values (flags or env), set them.
    # - Else, if keys missing, create placeholders.
    changed = False

    if args.username:
        if ata.get("username") != args.username:
            ata["username"] = args.username
            changed = True
    else:
        if "username" not in ata:
            ata["username"] = "admin"   # placeholder default
            changed = True

    if args.password:
        if ata.get("password") != args.password:
            ata["password"] = args.password
            changed = True
    else:
        if "password" not in ata:
            ata["password"] = "admin"        # placeholder; installer should fill
            changed = True

    # Persist if changed
    if changed:
        write_atomic(cfg)

    # Print a friendly summary (for logs/UI)
    print(json.dumps({
        "ok": True,
        "path": str(CONF),
        "changed": changed,
        "providers": {
            "ata": {
                "ip": ata.get("ip", ""),
                "port": ata.get("port", 80),
                "model": ata.get("model", ""),
                "username": ata.get("username", ""),
                "password_masked": mask(ata.get("password","")),
            }
        },
        "note": "Edit config.json later if you used placeholders."
    }, indent=2))

if __name__ == "__main__":
    main()
