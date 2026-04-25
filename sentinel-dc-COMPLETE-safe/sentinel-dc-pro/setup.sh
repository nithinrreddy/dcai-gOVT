#!/bin/bash
# ═══════════════════════════════════════════════════════════════
# Sentinel DC — Automated Setup Script
# Run: bash setup.sh
# ═══════════════════════════════════════════════════════════════

set -e
echo ""
echo "╔══════════════════════════════════════════════════════════╗"
echo "║          SENTINEL DC — Setup Script                     ║"
echo "╚══════════════════════════════════════════════════════════╝"
echo ""

# Check Python
if ! command -v python3 &> /dev/null; then
    echo "❌ Python 3 not found. Please install Python 3.10+"
    exit 1
fi

PYTHON_VERSION=$(python3 -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')")
echo "✓ Python $PYTHON_VERSION found"

# Create venv
if [ ! -d "venv" ]; then
    echo "→ Creating virtual environment..."
    python3 -m venv venv
    echo "✓ Virtual environment created"
fi

# Activate venv
source venv/bin/activate
echo "✓ Virtual environment activated"

# Install dependencies
echo "→ Installing dependencies (this may take 2-3 minutes for sentence-transformers)..."
pip install --quiet --upgrade pip
pip install --quiet -r requirements.txt
echo "✓ Dependencies installed"

# Create directories
mkdir -p rag/chroma_db data
echo "✓ Directories created"

# Check .env
if [ ! -f ".env" ]; then
    echo "⚠️  No .env file found — the default .env has been provided with your xAI key"
else
    echo "✓ .env file found"
fi

echo ""
echo "╔══════════════════════════════════════════════════════════╗"
echo "║  Setup complete! To start Sentinel DC:                  ║"
echo "║                                                          ║"
echo "║    source venv/bin/activate                             ║"
echo "║    python run.py                                         ║"
echo "║                                                          ║"
echo "║  Then open: http://localhost:8000                       ║"
echo "╚══════════════════════════════════════════════════════════╝"
echo ""
