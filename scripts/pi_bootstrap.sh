#!/usr/bin/env bash
# Prepare only this extracted project on a Raspberry Pi; never flash or partition media.
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VENV="${ROOT}/.venv"
WITH_PLATFORMIO=0
SKIP_INSTALL=0

usage() {
  cat <<'EOF'
Usage: bash scripts/pi_bootstrap.sh [--with-platformio] [--skip-install]

Creates a project-local .venv, installs pyserial, runs the Python host tests and
safe dry-run/plan checks, then writes artifacts/environment.json.

Options:
  --with-platformio  Also install PlatformIO and run the 14 C++ host tests plus
                     the STM32 cross-compile. This does not upload firmware.
  --skip-install     Use the existing .venv without installing Python packages.
  -h, --help         Show this help.

This script does not use sudo, install an OS, erase a microSD card, access a
serial device, invoke dfu-util for flashing, or upload to the STM32.
EOF
}

while (($#)); do
  case "$1" in
    --with-platformio) WITH_PLATFORMIO=1 ;;
    --skip-install) SKIP_INSTALL=1 ;;
    -h|--help) usage; exit 0 ;;
    *) printf 'Unknown option: %s\n' "$1" >&2; usage >&2; exit 2 ;;
  esac
  shift
done

mkdir -p "${ROOT}/artifacts"
LOG="${ROOT}/artifacts/pi_bootstrap.log"
exec > >(tee "${LOG}") 2>&1

printf 'Project: %s\n' "${ROOT}"
printf 'Started (UTC): %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
printf 'Scope: local setup and host checks only; no physical-board validation.\n'

PY=""
run_checks() {
  export PYTHONDONTWRITEBYTECODE=1
  cd "${ROOT}"

  printf '\n[1/4] Python protocol and kinematics host tests\n'
  (cd ros2_ws/src/robot_bringup && "${PY}" -m unittest discover -s test -v) || return $?

  printf '\n[2/4] Console dry run (no serial device)\n'
  "${PY}" tools/bench_console.py demo --dry-run || return $?

  printf '\n[3/4] Nine-check board regression plan (no serial device)\n'
  "${PY}" tools/board_regression.py --plan || return $?

  if ((WITH_PLATFORMIO)); then
    printf '\n[4/4] Optional PlatformIO host tests and STM32 compile (no upload)\n'
    "${PY}" -m platformio test -e native || return $?
    "${PY}" -m platformio run -e blackpill_f411ce || return $?
  else
    printf '\n[4/4] PlatformIO checks skipped; rerun with --with-platformio to enable them.\n'
  fi
}

STATUS=0
if [[ ! -x "${VENV}/bin/python" ]]; then
  printf '\nCreating project-local Python environment at %s\n' "${VENV}"
  if ! python3 -m venv "${VENV}"; then
    printf 'Unable to create .venv. On Raspberry Pi OS, install the venv package through your normal OS package process, then rerun.\n' >&2
    exit 1
  fi
fi
PY="${VENV}/bin/python"

if ((!SKIP_INSTALL)); then
  printf '\nInstalling project-local Python dependencies\n'
  "${PY}" -m pip install --upgrade pip
  "${PY}" -m pip install pyserial
  if ((WITH_PLATFORMIO)); then
    "${PY}" -m pip install platformio
  fi
fi

run_checks || STATUS=$?

printf '\nWriting host/serial/DFU inventory\n'
"${PY}" tools/check_environment.py --output "${ROOT}/artifacts/environment.json" || STATUS=$?

printf '\nCompleted (UTC): %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
if ((STATUS == 0)); then
  cat <<'EOF'
Host-side bootstrap completed. Physical work is still pending:
  1. Inspect the STM32 chip/pinout and choose ST-Link or verified USB DFU.
  2. Flash the firmware using the bench guide; bootstrap did not upload it.
  3. Connect the STM32 USB CDC port and identify the actual serial device.
  4. Run: .venv/bin/python tools/board_regression.py --port /dev/ttyACM0
     Replace /dev/ttyACM0 with the detected port. Keep all actuators disconnected.
EOF
else
  printf 'Bootstrap failed with status %s. Review %s; do not claim board validation.\n' "${STATUS}" "${LOG}" >&2
fi
exit "${STATUS}"
