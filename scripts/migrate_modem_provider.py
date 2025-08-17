#!/usr/bin/env python3
"""
Copy providers.inseego -> providers.modem (if modem not present).
Does not remove inseego; just ensures the new generic key exists.
"""

import json, os
from pathlib import Path

USER = os.getenv("USER","csa")
CFG  = Path(f"/home/{USER}/csav1-core/config.json")

def main():
    if not CFG.exists():
        print(json.dumps({"ok": False, "error":"config.json not found"}))
        return

    cfg = json.load(open(CFG))
    providers = cfg.setdefault("providers", {})
    modem = providers.get("modem") or {}
    inseego = providers.get("inseego") or {}

    changed = False
    if not modem and inseego:
        providers["modem"] = {
            "base_url": inseego.get("base_url",""),
            "username": inseego.get("username",""),
            "password": inseego.get("password",""),
            # room for future: api_url, token, etc.
        }
        changed = True

    if changed:
        CFG.write_text(json.dumps(cfg, indent=2))
    print(json.dumps({"ok": True, "changed": changed, "providers": list(providers.keys())}))

if __name__ == "__main__":
    main()
