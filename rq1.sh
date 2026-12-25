#!/usr/bin/env bash
# RQ1, sufficiency and precision of the repair context.
set -euo pipefail
cd "$(dirname "$0")"
python analysis/paper.py rq1
