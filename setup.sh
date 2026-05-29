#!/usr/bin/env bash
# setup.sh — One-command setup for Mac/Linux
set -e

echo "==============================="
echo "  PV Maker Setup (Mac/Linux)"
echo "==============================="

# Require Python 3.10+
python3 --version >/dev/null 2>&1 || { echo "[error] python3 not found. Install Python 3.10+."; exit 1; }

PYTHON_MINOR=$(python3 -c "import sys; print(sys.version_info.minor)")
if [ "$PYTHON_MINOR" -lt 10 ]; then
  echo "[error] Python 3.10 or newer is required (found 3.$PYTHON_MINOR)."
  exit 1
fi

# Create virtual environment
if [ ! -d "venv" ]; then
  echo "[setup] Creating virtual environment..."
  python3 -m venv venv
fi

# Activate
source venv/bin/activate

# Upgrade pip
pip install --upgrade pip --quiet

# Install dependencies
echo "[setup] Installing dependencies..."
pip install -r requirements.txt

# Check ffmpeg
if ! command -v ffmpeg &>/dev/null; then
  echo ""
  echo "[warn] ffmpeg not found. Please install it:"
  echo "  macOS:   brew install ffmpeg"
  echo "  Ubuntu:  sudo apt install ffmpeg"
  echo "  Fedora:  sudo dnf install ffmpeg"
else
  echo "[setup] ffmpeg found: $(which ffmpeg)"
fi

echo ""
echo "[done] Setup complete!"
echo ""
echo "To activate the environment in future sessions:"
echo "  source venv/bin/activate"
echo ""
echo "Quick start:"
echo "  python pv_maker.py --audio song.mp3 --images ./images --lyrics song.lrc --output output/pv.mp4"
