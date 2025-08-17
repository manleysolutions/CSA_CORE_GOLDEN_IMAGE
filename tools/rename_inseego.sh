#!/usr/bin/env bash
set -euo pipefail

REPO="/home/csa/csav1-core"
cd "$REPO"

echo "== CSA core rename: Inseego → generic 5G Modem =="

# track whether Git is present
if git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  USE_GIT=1
else
  USE_GIT=0
fi

# -----------------------------
# Helper: safe move with git mv
# -----------------------------
mv_safe () {
  local src="$1"; shift
  local dst="$1"; shift
  if [[ -e "$src" ]]; then
    if [[ $USE_GIT -eq 1 ]]; then
      git mv -f "$src" "$dst"
    else
      mkdir -p "$(dirname "$dst")"
      mv -f "$src" "$dst"
    fi
    echo "moved: $src  →  $dst"
  fi
}

# -----------------------------
# 1) Rename well-known files
# -----------------------------
mv_safe "scripts/inseego_status.py"          "scripts/modem_status.py"
mv_safe "scripts/inseego_ident.py"           "scripts/modem_ident.py"
mv_safe "scripts/inseego_sniff_endpoints.py" "scripts/modem_sniff_endpoints.py"
mv_safe "scripts/lan_discover.py"            "scripts/lan_discover.py"   # (kept same name, but will rewrite contents)
mv_safe "logs/inseego_status.json"           "logs/modem_status.json"    # if it exists
mv_safe "logs/inseego_ident.json"            "logs/modem_ident.json"     # if it exists
mv_safe "status/inseego_status.json"         "status/modem_status.json"  # if it exists

# -----------------------------
# 2) Textual replacements in code/templates
#    (scoped to text-like files only)
# -----------------------------
echo "Scanning and updating source files…"

# Build file list (avoid .git, venv, binary assets)
mapfile -t FILES < <(find "$REPO" \
  -type f \
  \( -name "*.py" -o -name "*.sh" -o -name "*.service" -o -name "*.conf" -o -name "*.ini" \
     -o -name "*.json" -o -name "*.md" -o -name "*.txt" -o -name "*.html" -o -name "*.js" -o -name "*.css" \
     -o -name "*.yml" -o -name "*.yaml" \) \
  -not -path "*/.git/*" \
  -not -path "*/csav1-venv/*" \
  -not -path "*/node_modules/*" \
  -not -path "*/__pycache__/*" \
)

# Replacements we want:
#  - identifiers like inseego_* → modem_*
#  - human text "Inseego" → "5G Modem"
#  - plain lowercase "inseego" → "modem"
# We do NOT touch domains like inseego.com (rare). If present, we leave URLs intact.

# sed on each file in-place
for f in "${FILES[@]}"; do
  # skip big JSON datasets if any
  # shellcheck disable=SC2016
  sed -i \
    -e 's/\binseego_/modem_/g' \
    -e 's/\bInseego\b/5G Modem/g' \
    -e 's/\binseego\b/modem/g' \
    "$f"
done

# -----------------------------
# 3) Systemd unit already updated by you; ensure Description is generic
# -----------------------------
UNIT="/etc/systemd/system/csav1-telemetry@.service"
if [[ -f "$UNIT" ]]; then
  sudo sed -i \
    -e 's/Inseego \+ ATA/5G Modem + ATA/g' \
    -e 's/(Inseego \+ ATA)/(5G Modem + ATA)/g' \
    "$UNIT"
  sudo systemctl daemon-reload
fi

# -----------------------------
# 4) Try to fix imports/paths that referred to inseego_* filenames
# -----------------------------
# Common modules that might import the old names:
for f in "${FILES[@]}"; do
  sed -i \
    -e 's/from scripts\.inseego_status/from scripts.modem_status/g' \
    -e 's/import scripts\.inseego_status/import scripts.modem_status/g' \
    -e 's/"inseego_status\.py"/"modem_status.py"/g' \
    -e 's/"inseego_ident\.py"/"modem_ident.py"/g' \
    -e 's/"inseego_sniff_endpoints\.py"/"modem_sniff_endpoints.py"/g' \
    "$f"
done

# -----------------------------
# 5) Optional: commit changes
# -----------------------------
if [[ $USE_GIT -eq 1 ]]; then
  git add -A
  git commit -m "Make modem vendor-agnostic: rename Inseego → generic 5G Modem (code, scripts, logs, unit)" || true
fi

echo "Done. Next: run migrate_config_modem.py to migrate config.json."
