#!/usr/bin/env bash
# Rerun one experiment: send the prompts, extract the patches, run the SWE-bench tests, and compare with data/.
# Usage: OPENAI_API_KEY=... ./pipeline.sh EXPERIMENT/LLM BASE_URL [options of rerun/generate.py]
set -euo pipefail
cd "$(dirname "$0")"
run=$1 url=$2
shift 2
python rerun/generate.py "$run" --base-url "$url" "$@"
python rerun/extract.py "$run"
python rerun/evaluate.py "$run"
python rerun/collect.py "$run"
