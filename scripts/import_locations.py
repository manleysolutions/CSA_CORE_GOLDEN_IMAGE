#!/usr/bin/env python3
import os, sys, json, math
from pathlib import Path

ROOT = f"/home/{os.getenv('USER','pi')}/csav1-core"
OUT  = f"{ROOT}/locations.json"

def zip5(z):
    try:
        s = str(z).strip()
        # handle floats like 90210.0
        if s.endswith(".0"): s = s[:-2]
        return s[:5]
    except:
        return ""

def norm_title(x):
    return (str(x).strip().title()) if x is not None else ""

def main():
    if len(sys.argv) != 2:
        print("Usage: import_locations.py /path/to/FACILITY_USPS.xlsx")
        sys.exit(1)

    src = Path(sys.argv[1])
    if not src.exists():
        print(f"File not found: {src}")
        sys.exit(2)

    try:
        import pandas as pd
    except ImportError:
        print("Missing pandas/openpyxl. Install with: pip install pandas openpyxl")
        sys.exit(3)

    # Try to load first sheet if exact name unknown
    xl = pd.ExcelFile(str(src))
    sheet = xl.sheet_names[0]
    df = pd.read_excel(str(src), sheet_name=sheet)

    # USPS columns (case-insensitive lookup)
    def col(df, name):
        for c in df.columns:
            if str(c).strip().lower() == name.lower():
                return c
        return None

    c_name   = col(df, "FACILITY NAME") or col(df, "facility_name")
    c_addr   = col(df, "FACILITY ADDRESS") or col(df, "address")
    c_city   = col(df, "FACILITY CITY") or col(df, "city")
    c_state  = col(df, "FACILITY STATE") or col(df, "state")
    c_zip    = col(df, "ZIP") or col(df, "zip")
    c_fin    = col(df, "FINANCE NUMBER") or col(df, "finance_number")

    if not (c_name and c_addr and c_city and c_state and c_zip):
        print("ERROR: Could not find required columns (FACILITY NAME/ADDRESS/CITY/STATE/ZIP)")
        sys.exit(4)

    rows = []
    for _, r in df.iterrows():
        name  = norm_title(r.get(c_name))
        addr  = norm_title(r.get(c_addr))
        city  = norm_title(r.get(c_city))
        state = (str(r.get(c_state) or "").strip().upper())
        z5    = zip5(r.get(c_zip))
        site  = f"USPS {name}, {city} {state} {z5}".replace("  ", " ").strip(", ").strip()
        e911  = ", ".join([x for x in [addr, city, state, z5] if x])

        fn = r.get(c_fin, None)
        try:
            if isinstance(fn, float) and math.isnan(fn):
                fn = None
            elif isinstance(fn, float):
                fn = int(fn)
        except:
            pass

        rows.append({
            "device_id": "",
            "site_name": site,
            "e911_address": e911,
            "lat": None,
            "lng": None,
            "status": "pending",
            "external": {
                "finance_number": fn,
                "zip": z5
            }
        })

    data = {"locations": rows}
    os.makedirs(ROOT, exist_ok=True)
    tmp = OUT + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, OUT)
    print(f"✅ Wrote {len(rows)} locations → {OUT}")

if __name__ == "__main__":
    main()
