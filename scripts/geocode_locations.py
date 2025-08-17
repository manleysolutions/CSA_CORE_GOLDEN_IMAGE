#!/usr/bin/env python3
"""
Geocode CSA locations.json -> adds lat/lng from E911 address.

- Reads:  /home/<user>/csav1-core/locations.json   (shape: {"locations":[...]})
- Writes: /home/<user>/csav1-core/locations_geocoded.json  (same shape)
- Provider:
    * Google Geocoding API if GOOGLE_KEY present
    * else OpenStreetMap Nominatim (free; rate-limited)

Usage examples:
    python3 geocode_locations.py                # default: limit 100
    python3 geocode_locations.py --limit 500
    python3 geocode_locations.py --start 10000 --limit 500
    python3 geocode_locations.py --all         # attempt all rows (slow on Nominatim)

Safe to re-run: it skips rows that already have lat/lng.
"""

import os, json, time, argparse, sys
import requests

ROOT   = f"/home/{os.getenv('USER','pi')}/csav1-core"
INPUT  = f"{ROOT}/locations.json"
OUTPUT = f"{ROOT}/locations_geocoded.json"

# ---- Configure here if you want Google (faster/more reliable) ----
GOOGLE_KEY = ""  # put your Google Geocoding API key here (or leave empty to use Nominatim)
NOMINATIM_USER_AGENT = "CSA-Core-Geocoder/1.0"

def geocode(address: str):
    address = (address or "").strip()
    if not address:
        return None, None

    # Prefer Google if key is set
    if GOOGLE_KEY:
        url = "https://maps.googleapis.com/maps/api/geocode/json"
        params = {"address": address, "key": GOOGLE_KEY}
        r = requests.get(url, params=params, timeout=15)
        if r.ok:
            data = r.json()
            if data.get("results"):
                loc = data["results"][0]["geometry"]["location"]
                return float(loc["lat"]), float(loc["lng"])
        return None, None

    # Fallback: Nominatim
    url = "https://nominatim.openstreetmap.org/search"
    params = {"q": address, "format": "json", "limit": 1}
    headers = {"User-Agent": NOMINATIM_USER_AGENT}
    r = requests.get(url, params=params, headers=headers, timeout=20)
    if r.ok:
        arr = r.json()
        if isinstance(arr, list) and arr:
            try:
                return float(arr[0]["lat"]), float(arr[0]["lon"])
            except Exception:
                return None, None
    return None, None

def main():
    ap = argparse.ArgumentParser(description="Geocode E911 addresses in locations.json")
    ap.add_argument("--start", type=int, default=0, help="Start index within the list")
    ap.add_argument("--limit", type=int, default=100, help="Max rows to process this run")
    ap.add_argument("--all", action="store_true", help="Process all remaining rows")
    args = ap.parse_args()

    # Load input JSON (wrapper object)
    try:
        with open(INPUT, "r") as f:
            data = json.load(f)
        rows = data.get("locations", [])
        if not isinstance(rows, list):
            raise ValueError("locations.json does not contain a 'locations' list")
    except Exception as e:
        print(f"ERROR: failed to read {INPUT}: {e}")
        sys.exit(2)

    total = len(rows)
    start = max(0, args.start)
    end   = total if args.all else min(total, start + max(1, args.limit))

    print(f"Geocoding rows [{start}:{end}) of {total} (provider={'Google' if GOOGLE_KEY else 'Nominatim'})")

    # Process window
    updated = 0
    for idx in range(start, end):
        loc = rows[idx]
        # Skip if already geocoded
        if loc.get("lat") and loc.get("lng"):
            continue

        # Build E911 address string
        e911 = (loc.get("e911_address") or "").strip()
        # Sometimes ZIP is stored separately under external.zip; if missing in e911, append it
        zip5 = ((loc.get("external") or {}).get("zip") or "").strip()
        addr = e911
        if zip5 and zip5 not in e911:
            addr = (addr + f" {zip5}").strip()

        print(f"[{idx+1}/{total}] {loc.get('site_name','(no site)')} :: {addr}")
        lat, lng = geocode(addr)
        if lat and lng:
            loc["lat"], loc["lng"] = lat, lng
            updated += 1
            print(f"  → {lat:.6f}, {lng:.6f}")
        else:
            print("  → no result")

        # Nominatim courtesy delay; Google can be faster but we’ll keep a small sleep anyway
        time.sleep(1.0 if not GOOGLE_KEY else 0.2)

    # Write output wrapper (same shape)
    out_obj = {"locations": rows}
    tmp = OUTPUT + ".tmp"
    with open(tmp, "w") as f:
        json.dump(out_obj, f, indent=2)
    os.replace(tmp, OUTPUT)

    print(f"Done. Updated {updated} rows. Wrote {OUTPUT}")

if __name__ == "__main__":
    main()
