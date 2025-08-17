#!/usr/bin/env python3
import json, os, sys, shutil
from pathlib import Path
USER = os.getenv("USER","csa")
ROOT = Path(f"/home/{USER}/csav1-core")
CFG  = ROOT / "config.json"
BAK  = ROOT / "config.inseego_backup.json"

def main():
    if not CFG.exists():
        print(json.dumps({"ok": False, "error": f"{CFG} not found"}))
        sys.exit(1)

    data = json.load(open(CFG))

    providers = data.get("providers") or {}
    inseego  = providers.get("inseego") or {}
    modem    = providers.get("modem") or {}

    changed = False

    # If modem block missing but inseego exists, copy it
    if inseego and not modem:
        providers["modem"] = dict(inseego)  # copy values (base_url, username, password, etc.)
        changed = True

    # If both present, prefer modem but keep inseego for backward compatibility
    # (No op here; we keep both to avoid breaking any remaining references.)

    if changed:
        # backup once
        if not BAK.exists():
            shutil.copy2(CFG, BAK)
        data["providers"] = providers
        with open(CFG, "w") as f:
            json.dump(data, f, indent=2)
        print(json.dumps({
            "ok": True,
            "changed": True,
            "note": "providers.inseego copied to providers.modem; original preserved",
            "config_path": str(CFG)
        }, indent=2))
    else:
        print(json.dumps({
            "ok": True,
            "changed": False,
            "note": "No change needed; providers.modem already present (or no Inseego block found).",
            "config_path": str(CFG)
        }, indent=2))

if __name__ == "__main__":
    main()
