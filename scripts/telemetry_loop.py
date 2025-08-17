#!/usr/bin/env python3
# Runs inseego_poll + ata_check every 15 seconds

import subprocess, time, os

ROOT = f"/home/{os.getenv('USER','pi')}/csav1-core"

def run(cmd):
    subprocess.run(cmd, shell=True)

def main():
    while True:
        run(f"python3 {ROOT}/scripts/inseego_poll.py >/dev/null 2>&1")
        run(f"python3 {ROOT}/scripts/ata_check.py >/dev/null 2>&1")
        time.sleep(15)

if __name__ == "__main__":
    main()
