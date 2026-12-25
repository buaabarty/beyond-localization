#!/usr/bin/env bash
# Failure causes and takeaways.
set -euo pipefail
cd "$(dirname "$0")"
python analysis/paper.py failures takeaways
