#!/usr/bin/env python3
"""
Hotkey daemon — runs as root, detects the configured hotkey,
and toggles a trigger file to wake the main process.
"""
import json
import os
import sys
import signal
import time

import keyboard

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(SCRIPT_DIR, "config.json")
TRIGGER_PATH = os.path.join(SCRIPT_DIR, ".trigger")
PID_FILE = os.path.join(SCRIPT_DIR, ".daemon_pid")


def main():
    if os.geteuid() != 0:
        print("Daemon must run as root.", file=sys.stderr)
        sys.exit(1)

    # Write PID file so run.sh can find us
    with open(PID_FILE, "w") as f:
        f.write(str(os.getpid()))

    config = json.load(open(CONFIG_PATH))
    hotkey = config.get("hotkey", "f9")

    signal.signal(signal.SIGINT, signal.SIG_IGN)
    signal.signal(signal.SIGTERM, lambda s, f: cleanup())

    # Wait for the main script to create the trigger file
    for _ in range(50):
        if os.path.exists(TRIGGER_PATH):
            break
        time.sleep(0.1)

    def cleanup():
        if os.path.exists(PID_FILE):
            os.remove(PID_FILE)
        sys.exit(0)

    def on_hotkey():
        try:
            with open(TRIGGER_PATH, "w") as f:
                f.write("1")
        except OSError:
            pass

    keyboard.add_hotkey(hotkey, on_hotkey, suppress=True)
    keyboard.wait()
    cleanup()


if __name__ == "__main__":
    main()
