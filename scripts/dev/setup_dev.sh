#!/bin/bash
set -e

# Navigate to the project root
cd "$(dirname "$0")/../.."

echo "Checking prerequisites..."
command -v python3 >/dev/null 2>&1 || { echo >&2 "Python 3 is not installed. Aborting."; exit 1; }
command -v node >/dev/null 2>&1 || { echo >&2 "Node.js is not installed. Aborting."; exit 1; }
command -v npm >/dev/null 2>&1 || { echo >&2 "npm is not installed. Aborting."; exit 1; }
command -v git >/dev/null 2>&1 || { echo >&2 "Git is not installed. Aborting."; exit 1; }

echo "Initializing Git submodules..."
git submodule update --init --recursive

echo "Setting up Backend virtual environment..."
if [ ! -d "backend/venv" ]; then
    python3 -m venv backend/venv
fi

source backend/venv/bin/activate
pip install --upgrade pip setuptools wheel
pip install -r backend/requirements.txt
pip install -e "backend[dev]" -e packages/cli -e packages/mcp-server

if [ ! -f "backend/.env" ]; then
    cp backend/.env.example backend/.env
fi

python backend/manage.py migrate

echo "Setting up Frontend..."
if [ -f "frontend/package.json" ]; then
    cd frontend
    npm install
    cd ..
fi

echo "Development environment setup complete!"
echo "Activate with: source backend/venv/bin/activate"
