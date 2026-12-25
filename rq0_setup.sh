#!/usr/bin/env bash
# Section 3: how the 413 tasks were selected.
set -euo pipefail
cd "$(dirname "$0")"
python analysis/paper.py setup
