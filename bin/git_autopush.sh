#!/usr/bin/env bash
set -euo pipefail
cd /home/csa/csav1-core

# Ensure repo & remote exist
git rev-parse --is-inside-work-tree >/dev/null 2>&1 || exit 0
git remote get-url origin >/dev/null 2>&1 || exit 0

# Stage & commit only if there are real changes (excluding ignored files)
if ! git diff --quiet || ! git diff --cached --quiet; then
  git add -A
  if ! git diff --cached --quiet; then
    TS=$(date -u +"%Y-%m-%d %H:%M:%S UTC")
    HOST=$(hostname)
    git commit -m "Auto-backup from $HOST @ $TS"
    git push origin main || true
  fi
fi
