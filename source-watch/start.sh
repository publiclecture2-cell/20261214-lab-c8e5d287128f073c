#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
exec python3 -u newsroom.py >> /tmp/source-watch.log 2>&1
