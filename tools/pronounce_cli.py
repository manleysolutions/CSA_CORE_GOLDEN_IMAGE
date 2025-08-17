#!/usr/bin/env python3
import os, sys, json
from pathlib import Path
ROOT = f"/home/{os.getenv('USER','pi')}/csav1-core"
PRON = Path(f"{ROOT}/pronunciation.json")
if len(sys.argv) < 3:
    print("Usage: pronounce_cli.py <FROM> <TO>"); sys.exit(1)
k, v = sys.argv[1], " ".join(sys.argv[2:])
data = {}
try:
    if PRON.exists():
        data = json.load(open(PRON))
except Exception:
    data = {}
data[k] = v
tmp = PRON.with_suffix(".tmp")
with open(tmp,"w") as f: json.dump(data,f,indent=2)
os.replace(tmp, PRON)
print(f"Updated {k!r} -> {v!r} in {PRON}")
