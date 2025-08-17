#!/usr/bin/env python3
"""
Assign (or just select) Telnyx numbers for this device.

Usage:
  telnyx_assign_numbers.py --count 2 [--connection-id conn_xxx | --sip-username user123] [--apply]

Behavior:
  - Reads API key from env TELNYX_API_KEY, else config.json providers.telnyx.api_key
  - Filters numbers by connection_id (preferred) or by sip_username metadata if provided
  - If --apply AND ALLOW_TELNYX_ASSIGN=1 in environment, it will attempt to assign the numbers
    to the connection. Otherwise it returns candidates (dry-run).
Outputs JSON:
  {
    "ok": true,
    "filter": {"connection_id": "...", "sip_username": "..."},
    "assigned": ["+1...","+1..."],     # when --apply used successfully
    "candidates": ["+1...","+1..."]    # when dry-run
  }
"""
import os, sys, json, time, requests, argparse
from pathlib import Path

USER = os.getenv("USER","csa")
ROOT = Path(f"/home/{USER}/csav1-core")
CFG  = ROOT / "config.json"

API = "https://api.telnyx.com/v2"

def load_key():
    k = os.getenv("TELNYX_API_KEY","")
    if k: return k
    try:
        j = json.load(open(CFG))
        return j.get("providers",{}).get("telnyx",{}).get("api_key","")
    except Exception:
        return ""

def get_numbers(api_key, connection_id=None, sip_username=None, limit=20):
    hdr = {"Authorization": f"Bearer {api_key}"}
    params = {"page[size]": limit}
    if connection_id:
        params["filter[connection_id]"] = connection_id
    # NOTE: If you tag numbers with "sip_username" in tags or external_ref, you can also filter there.
    try:
        r = requests.get(f"{API}/phone_numbers", headers=hdr, params=params, timeout=15)
        r.raise_for_status()
        nums = [it["phone_number"] for it in r.json().get("data",[])]
        # optional: refine by sip_username if provided and you store it in 'tags'
        if sip_username:
            refined=[]
            for it in r.json().get("data",[]):
                tags = it.get("tags") or []
                if sip_username in tags:
                    refined.append(it["phone_number"])
            if refined:
                nums = refined
        return nums
    except Exception as e:
        return []

def assign_to_connection(api_key, connection_id, numbers):
    """Assign numbers to a connection (requires permission)."""
    if not numbers or not connection_id:
        return False, "missing connection_id or numbers"

    # STOP: Only do this when ALLOW_TELNYX_ASSIGN=1 to avoid accidental bills.
    if os.getenv("ALLOW_TELNYX_ASSIGN") != "1":
        return False, "ALLOW_TELNYX_ASSIGN not set; dry-run only"

    hdr = {"Authorization": f"Bearer {api_key}", "Content-Type":"application/json"}
    try:
        # Telnyx API has endpoints to update the phone number's connection; do per-number PATCH.
        ok_all=True; msg=[]
        for num in numbers:
            payload = {"connection_id": connection_id}
            r = requests.patch(f"{API}/phone_numbers/{num}", headers=hdr, json=payload, timeout=15)
            if r.status_code not in (200, 202):
                ok_all=False
                msg.append(f"{num}: {r.status_code}")
        return ok_all, "; ".join(msg) if msg else "ok"
    except Exception as e:
        return False, str(e)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--count", type=int, default=2)
    ap.add_argument("--connection-id", default="")
    ap.add_argument("--sip-username", default="")
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()

    api_key = load_key()
    if not api_key:
        print(json.dumps({"ok": False, "error": "missing Telnyx API key"}))
        return

    nums = get_numbers(api_key, args.connection_id or None, args.sip_username or None, limit=max(10,args.count*5))
    if not nums:
        print(json.dumps({"ok": False, "filter": {"connection_id": args.connection_id, "sip_username": args.sip_username}, "candidates": []}))
        return

    selected = nums[:args.count]

    # Dry-run by default
    if not args.apply:
        print(json.dumps({"ok": True, "filter": {"connection_id": args.connection_id, "sip_username": args.sip_username}, "candidates": selected}))
        return

    ok, note = assign_to_connection(api_key, args.connection_id or "", selected)
    print(json.dumps({"ok": ok, "filter": {"connection_id": args.connection_id, "sip_username": args.sip_username}, "assigned": selected, "note": note}))

if __name__ == "__main__":
    main()
