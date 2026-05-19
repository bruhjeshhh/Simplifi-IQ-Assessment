#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

echo "? Creating virtualenv..."
python3 -m venv .venv
.venv/bin/pip install -q -r requirements.txt

if [[ ! -f .env ]]; then
  cp .env.example .env
  echo "? Created .env from .env.example — add API keys for AI + real email."
else
  echo "? .env already exists."
fi

mkdir -p reports outbox
echo ""
echo "Done. Run:  .venv/bin/python app.py"
echo "Open:     http://localhost:5000"
