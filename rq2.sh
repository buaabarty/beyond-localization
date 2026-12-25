#!/usr/bin/env bash
# RQ2.
set -euo pipefail
cd "$(dirname "$0")"
python analysis/paper.py rq2
