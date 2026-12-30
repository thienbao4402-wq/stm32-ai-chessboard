#!/bin/bash
set -e
ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT/ban_co_ai"
PY="$HOME/ban_co_ai_20261015/ban_co_ai/.venv/bin/python"
if [ ! -x "$PY" ]; then
    PY="$ROOT/.venv/bin/python"
    if [ ! -x "$PY" ]; then
        python3 -m venv "$ROOT/.venv"
    fi
    "$PY" -m pip install -r pi/requirements.txt
fi
exec 9>"$HOME/.chess_hardware.lock"
if ! flock -n 9; then
    echo "Ban co dang chay."
    exit 0
fi
if pgrep -f '[p]ython[^ ]* pi/app.py --hardware' >/dev/null; then
    echo "Hay dong ung dung ban co cu truoc khi chay ban moi."
    exit 1
fi
export DISPLAY=:0
export XDG_RUNTIME_DIR="/run/user/$(id -u)"
export WAYLAND_DISPLAY=wayland-0
exec "$PY" pi/app.py --hardware --port /dev/ttyAMA0 --fullscreen "$@"
