#!/usr/bin/env bash
# RQ3 and Figure 2.
set -euo pipefail
cd "$(dirname "$0")"
python analysis/paper.py rq3
python analysis/figures.py
