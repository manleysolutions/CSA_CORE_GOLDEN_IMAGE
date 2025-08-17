#!/usr/bin/env python3
"""
CSA Contact ID (Ademco) parser + CLI.

Accepts a DTMF digit string in the common Contact ID layout:
  <account digits> 18 <Q> <EEE> <GG> <CCC> [checksum?]

Where:
  - account: 2–10 digits (panel/account number)
  - '18'   : fixed Contact ID marker
  - Q      : qualifier (1=new/active, 3=restore, 6=periodic/status/test)
  - EEE    : 3-digit event code (e.g., 110 Fire, 130 Burglary, 301 AC Loss)
  - GG     : 2-digit group/partition number (00..99)
  - CCC    : 3-digit zone/user number (000..999)
  - checksum (optional): some panels append a trailing check digit (ignored here)

Outputs normalized JSON to stdout.
Use --log to append a normalized event to logs/event_log.jsonl.
"""

import re, json, time, os, argparse

ROOT = f"/home/{os.getenv('USER','pi')}/csav1-core"
LOG_DIR = f"{ROOT}/logs"
EVENT_LOG = f"{LOG_DIR}/event_log.jsonl"

QUALIFIER_MAP = {
    "1": "New/Active",
    "3": "Restore",
    "6": "Status/Test"
}

# A small but practical subset of common Contact ID event codes.
EVENT_MAP = {
    # Fire / Life Safety
    "110": "Fire Alarm",
    "111": "Smoke Alarm",
    "112": "Combustion",
    "113": "Manual Pull",
    "114": "Heat Alarm",
    "118": "Water Flow",
    "120": "Panic",
    "121": "Duress",
    "122": "Silent Panic",
    "123": "Audible Panic",

    # Burglary / Intrusion
    "130": "Burglary Alarm",
    "131": "Perimeter",
    "132": "Interior",
    "133": "24-Hour",
    "134": "Entry/Exit",
    "135": "Day/Night",
    "136": "Outdoor",
    "137": "Tamper",
    "139": "Trouble",

    # System / Power
    "300": "System Trouble",
    "301": "AC Loss",
    "302": "Low Battery System",
    "303": "RAM Checksum Bad",
    "305": "System Reset",
    "306": "Battery Test Fail",

    # Open/Close / Arming
    "400": "System Armed",
    "401": "Arm Away",
    "402": "Arm Stay",
    "403": "Disarm",
    "406": "Auto Test/Periodic",
    "407": "Remote Arm/Disarm",

    # Supervisory / Misc
    "601": "Sensor Tamper",
    "602": "Loss of Supervision",
    "603": "Test Signal",
    "606": "RF Interference",
}

CONTACT_ID_REGEX = re.compile(
    r"^(?P<account>\d{2,10})18(?P<qual>\d)(?P<event>\d{3})(?P<group>\d{2})(?P<zone>\d{3})(?P<trail>\d*)$"
)

def parse_contact_id(digits: str):
    digits = re.sub(r"\D+", "", digits)  # keep digits only
    m = CONTACT_ID_REGEX.match(digits)
    if not m:
        return {"ok": False, "error": "Pattern mismatch", "digits": digits}

    account = m.group("account")
    qual = m.group("qual")
    event = m.group("event")
    group = m.group("group")
    zone = m.group("zone")
    trail = m.group("trail")  # checksum or panel-specific trailing digits (ignored)

    qualifier_text = QUALIFIER_MAP.get(qual, "Unknown")
    event_text = EVENT_MAP.get(event, "Unknown Event")

    normalized = {
        "ok": True,
        "raw": digits,
        "account": account,
        "qualifier": {"code": qual, "meaning": qualifier_text},
        "event": {"code": event, "meaning": event_text},
        "partition": int(group),
        "zone_or_user": int(zone),
        "extra": trail if trail else None
    }
    return normalized

def append_event(event: dict):
    os.makedirs(LOG_DIR, exist_ok=True)
    payload = {
        "ts": int(time.time()),
        "type": "contact_id",
        **event
    }
    with open(EVENT_LOG, "a") as f:
        f.write(json.dumps(payload) + "\n")
    return payload

def main():
    ap = argparse.ArgumentParser(description="Parse a Contact ID digit string.")
    ap.add_argument("--digits", "-d", required=True, help="DTMF digits for Contact ID message")
    ap.add_argument("--log", action="store_true", help="Append to logs/event_log.jsonl")
    args = ap.parse_args()

    result = parse_contact_id(args.digits)
    if args.log and result.get("ok"):
        payload = append_event(result)
        print(json.dumps(payload, indent=2))
    else:
        print(json.dumps(result, indent=2))

if __name__ == "__main__":
    main()
