#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
VENV="$SCRIPT_DIR/venv"
PYTHON="$VENV/bin/python"
SCRIPT="$SCRIPT_DIR/whisper_key.py"
DAEMON="$SCRIPT_DIR/hotkey_daemon.py"
DAEMON_PID_FILE="$SCRIPT_DIR/.daemon_pid"

# Remove stale PID file
rm -f "$DAEMON_PID_FILE"

# First authenticate interactively (prompts for password)
echo "Authentication required for hotkey daemon..."
sudo -v

# Now start the daemon in the background (no password prompt needed)
sudo -b "$PYTHON" "$DAEMON" 2>&1

# Wait for the daemon to write its PID file (up to 5 seconds)
for i in $(seq 1 50); do
    if [ -f "$DAEMON_PID_FILE" ]; then
        break
    fi
    sleep 0.1
done

if [ ! -f "$DAEMON_PID_FILE" ]; then
    echo "Error: Daemon failed to start."
    exit 1
fi

DAEMON_PID=$(cat "$DAEMON_PID_FILE")
echo "Daemon started (PID: $DAEMON_PID)"

source "$VENV/bin/activate"
trap "kill $DAEMON_PID 2>/dev/null; rm -f $DAEMON_PID_FILE $SCRIPT_DIR/.trigger; exit" INT TERM EXIT
exec "$PYTHON" "$SCRIPT" "$@"
