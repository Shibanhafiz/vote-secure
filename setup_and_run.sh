#!/bin/bash
# VoteSecure Flask — One-shot setup script
# Run this from inside the votesecure_flask/ folder

set -e

echo ""
echo "╔══════════════════════════════════════╗"
echo "║   VoteSecure Flask Setup             ║"
echo "╚══════════════════════════════════════╝"
echo ""

# Check Python
if ! command -v python3 &>/dev/null; then
  echo "ERROR: Python 3 is not installed. Download from https://python.org"
  exit 1
fi

PYTHON_VER=$(python3 -c "import sys; print(sys.version_info.minor)")
if [ "$PYTHON_VER" -lt 10 ]; then
  echo "ERROR: Python 3.10+ required. You have 3.$PYTHON_VER"
  exit 1
fi

echo "✓ Python 3.$PYTHON_VER found"

# Create virtual environment
if [ ! -d "venv" ]; then
  echo "Creating virtual environment..."
  python3 -m venv venv
fi

# Activate
source venv/bin/activate
echo "✓ Virtual environment activated"

# Upgrade pip
pip install --upgrade pip --quiet

# Install dependencies
echo "Installing dependencies (this may take 2-3 minutes)..."
pip install -r requirements.txt --quiet
echo "✓ Dependencies installed"

# Copy .env if not exists
if [ ! -f ".env" ]; then
  cp .env.example .env
  echo ""
  echo "⚠  .env file created from template."
  echo "   Edit .env to set your email credentials before sending real OTPs."
  echo "   For now, OTPs will print to the console."
  echo ""
fi

# Run the app
echo ""
echo "Starting VoteSecure..."
echo "Open your browser at: http://localhost:5000"
echo "Admin credentials are read from your local .env file."
echo ""
echo "Press Ctrl+C to stop."
echo ""

python3 app.py
