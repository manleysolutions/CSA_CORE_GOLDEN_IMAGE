#!/usr/bin/env bash
set -euo pipefail

USER_HOME="/home/csa"
APP_ROOT="${USER_HOME}/csav1-core"
VENV="${APP_ROOT}/csav1-venv"
LOG_DIR="${APP_ROOT}/logs"
mkdir -p "${LOG_DIR}"

: "${SCRIPT:?SCRIPT not set}"
: "${PORT:?PORT not set}"

echo "[run_app] $(date -Is) starting ${SCRIPT} on :${PORT}" >> "${LOG_DIR}/apps.log"

source "${VENV}/bin/activate"

export FLASK_RUN_HOST=0.0.0.0
export PORT

exec python "${SCRIPT}" --port "${PORT}" >> "${LOG_DIR}/$(basename "${SCRIPT%.*}").out.log" 2>&1
