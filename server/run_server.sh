#!/bin/bash
# Start the GRBMS backend (dependency-free, Python 3.8+ stdlib only).
# Usage: bash server/run_server.sh [port]
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PORT="${1:-8000}"
exec python3 "$DIR/grbms_server.py" --port "$PORT"
