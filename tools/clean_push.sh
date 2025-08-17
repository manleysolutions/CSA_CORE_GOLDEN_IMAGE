#!/usr/bin/env bash
set -euo pipefail

# ========== SETTINGS (edit REMOTE only if needed) ==========
SRC="/home/csa/csav1-core"
CLEAN="/home/csa/csav1-core_cleanpush"
REMOTE="git@github.com:manleysolutions/CSA_CORE_GOLDEN_IMAGE.git"
BRANCH="main"

echo "== Clean push: exporting secret-free tree and rewriting $BRANCH =="

# 0) sanity
if [ ! -d "$SRC" ]; then
  echo "ERR: Source dir not found: $SRC" >&2
  exit 1
fi

# 1) fresh clean dir
rm -rf "$CLEAN"
mkdir -p "$CLEAN"

# 2) copy ONLY safe files (exclude secrets/env/logs/venv/backups/media)
rsync -a --delete \
  --exclude '.git/' \
  --exclude 'csav1-venv/' \
  --exclude '__pycache__/' \
  --exclude '*.pyc' \
  --exclude 'logs/' \
  --exclude 'status/' \
  --exclude '*.mp3' \
  --exclude '*.wav' \
  --exclude 'systemd/*.env' \
  --exclude 'config.json' \
  --exclude 'config.json.bak*' \
  "$SRC/" "$CLEAN/"

cd "$CLEAN"

# 3) new git history
git init -b "$BRANCH"
git remote add origin "$REMOTE"

# set identity locally if unset
git config user.name  "CSA06" || true
git config user.email "csa@CSA06" || true

# 4) protective .gitignore
cat > .gitignore <<'EOF'
# secrets / runtime
config.json
config.json.bak*
systemd/*.env
logs/
status/

# build/run artifacts
*.mp3
*.wav
__pycache__/
*.pyc
csav1-venv/
EOF

git add -A
git commit -m "Clean Golden Image (no secrets, fresh history)"

# 5) force-update remote main with clean history
echo "Pushing clean history to $REMOTE ($BRANCH)…"
git push -u origin +"$BRANCH"

# 6) cosmetic: set remote HEAD to main (ignore errors if perms prevent)
git remote set-head origin "$BRANCH" || true

echo "== DONE =="
echo "Clean branch pushed to $REMOTE ($BRANCH)."
echo "You can now point your working tree back to origin/$BRANCH with:"
cat <<'NEXT'
  cd /home/csa/csav1-core
  git remote remove origin || true
  git remote add origin git@github.com:manleysolutions/CSA_CORE_GOLDEN_IMAGE.git
  git fetch origin
  git checkout -B main origin/main
NEXT
