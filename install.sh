#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
VENV="$SCRIPT_DIR/venv"

echo "=== Whisper Key Setup ==="

# Check Python 3
if ! command -v python3 &>/dev/null; then
    echo "Error: python3 not found."
    exit 1
fi

# Install system dependencies
echo "Checking system dependencies..."
MISSING=0
for tool in arecord wl-copy xclip; do
    if ! command -v "$tool" &>/dev/null; then
        echo "  Missing: $tool"
        MISSING=1
    fi
done

if [ "$MISSING" -eq 1 ]; then
    echo ""
    echo "Install missing packages:"
    echo "  sudo apt install alsa-utils wl-clipboard xclip"
    echo ""
    read -p "Install now? [y/N] " answer
    if [[ "$answer" =~ ^[Yy]$ ]]; then
        sudo apt install -y alsa-utils wl-clipboard xclip
    else
        exit 1
    fi
fi

# Create virtual environment
if [ -d "$VENV" ]; then
    echo "Virtual environment already exists at $VENV"
else
    echo "Creating virtual environment..."
    python3 -m venv "$VENV"
fi

# Install Python packages
echo "Installing Python packages..."
"$VENV/bin/pip" install --upgrade pip
"$VENV/bin/pip" install keyboard

echo ""
echo "=== Setup complete ==="
echo "Run with: ./run.sh"
