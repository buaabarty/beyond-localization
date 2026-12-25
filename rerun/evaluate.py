#!/usr/bin/env python3
"""Run the official SWE-bench harness on the patches of extract.py or agent.py. Needs Docker and the harness.

Usage: python rerun/evaluate.py RUN... [--workers 8] [--conditions ...]
Install the harness with: pip install git+https://github.com/SWE-bench/SWE-bench@726c5461e2ef52d83cf1ea2107870a8bb3328d57
Reports go to runs/RUN/logs/run_evaluation/. Finished evaluations are skipped by the harness.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'analysis'))
from common import boolean, read  # noqa: E402

DATASETS = {'verified': 'SWE-bench/SWE-bench_Verified', 'lite': 'SWE-bench/SWE-bench_Lite'}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('runs', nargs='+', metavar='RUN')
    parser.add_argument('--conditions', nargs='*')
    parser.add_argument('--tasks', nargs='*')
    parser.add_argument('--workers', type=int, default=8)
    args = parser.parse_args()
    verified = {r['instance_id'] for r in read('tasks.csv') if boolean(r['in_screened_verified'])}
    failed = 0
    for run in args.runs:
        folder = ROOT / 'runs' / run
        for source in sorted((folder / 'predictions').glob('*.jsonl')):
            if args.conditions and source.stem not in args.conditions:
                continue
            rows = [json.loads(line) for line in source.read_text(encoding='utf-8').splitlines()]
            for name, dataset in DATASETS.items():
                part = [r for r in rows if (r['instance_id'] in verified) == (name == 'verified') and (not args.tasks or r['instance_id'] in args.tasks)]
                if not part:
                    continue
                path = folder / 'harness_input' / f'{source.stem}.{name}.jsonl'
                path.parent.mkdir(exist_ok=True)
                path.write_text(''.join(json.dumps(r) + '\n' for r in part), encoding='utf-8')
                failed += subprocess.run([
                    sys.executable, '-m', 'swebench.harness.run_evaluation', '--dataset_name', dataset, '--predictions_path', str(path),
                    '--run_id', source.stem, '--timeout', '600', '--cache_level', 'instance', '--max_workers', str(args.workers)], cwd=folder).returncode != 0
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
