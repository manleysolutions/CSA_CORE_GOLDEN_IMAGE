#!/usr/bin/env bash
set -e
echo "[CSA] ConvergeIoT quick check starting..."
/usr/bin/python3 /home/csa/csav1-core/scripts/converge_check.py
echo "[CSA] Report written to /home/csa/csav1-core/logs/converge_check.html"
