#!/usr/bin/env bash
set -euo pipefail
echo "Initialising database..."
python -m scripts.init_db
exec "$@"
