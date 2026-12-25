#!/usr/bin/env python3
"""Join patches and test reports into runs/RUN/outcomes.csv and print the totals next to those in data/.

Usage: python rerun/collect.py RUN...
"""
import collections
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'analysis'))
from common import boolean, read  # noqa: E402

CONTEXT = {
    ('ladder', 'deepseek'): (('ladder_deepseek', 'level'), ('ladder50_deepseek', 'level')),
    ('ladder', 'qwen'): (('ladder_qwen', 'm'), ('ladder50_qwen', 'condition')),
    ('order', 'deepseek'): (('order_deepseek', 'condition'),),
    ('order', 'qwen'): (('order_qwen', 'condition'),),
    ('compression', 'deepseek'): (('compress_deepseek', 'condition'),),
    ('compression', 'qwen'): (('compress_qwen', 'condition'), ('compress50_qwen', 'condition')),
}
SYSTEM = {'baseline': 'native_localization', 'oracle': 'oracle_locations', 'added_kgcompass': 'graph_evidence',
          'filler_kgcompass': 'filler', 'wrong_kgcompass': 'other_issue_evidence'}


def released(run):
    """(task, condition) -> (edits a target, resolved) from data/."""
    experiment, llm = run.split('/')
    out = {}
    if experiment == 'candidate':
        for r in read('candidate/responses.csv'):
            if r['llm'] == llm:
                out[r['instance_id'], f'm{r["m"]}__{r["condition"]}'] = r['touch_g'], r['resolved']
    elif experiment == 'native':
        for name in (('verified_deepseek_responses', 'deepseek_responses') if llm == 'deepseek' else ('verified_responses', 'responses')):
            for r in read(f'native/{name}.csv'):
                out[r['instance_id'], r['condition']] = r['final_gt_any'], r['resolved']
    elif experiment == 'merged_localizers':
        for r in read('context/union_qwen.csv'):
            out[r['instance_id'], r['condition']] = r['final_gt_any'], r['resolved']
    elif experiment == 'agent':
        for r in read('agent/runs.csv'):
            if r['llm'] == llm:
                out[r['instance_id'], r['condition']] = r['touch_g'], r['resolved']
    elif experiment in ('agentless', 'kgcompass'):  # data/ has no target edits for these runs
        prefix = 'deepseek_' if llm == 'deepseek' else ''
        for r in read(f'system/single_run/{prefix}final_t0.csv'):
            if r['system'].lower() == experiment:
                out[r['instance_id'], SYSTEM[r['config']]] = '', r['resolved']
        for r in read(f'system/single_run/{prefix}evidence_t0.csv') if experiment == 'agentless' else ():
            if r['condition'] in SYSTEM:
                out[r['instance_id'], SYSTEM[r['condition']]] = '', r['resolved']
    else:
        for name, column in CONTEXT.get((experiment, llm), (('context_glm', 'condition'),)):
            for r in read(f'context/{name}.csv'):
                condition = r[column] if r[column].startswith(('m', 'targets', 'original', 'long', 'llm')) else 'm' + r[column]
                for key in {condition, condition + '_unknown', condition.replace('_unknown', '')}:
                    out[r['instance_id'], key] = r['touch_g'], r['resolved']
    return {k: tuple(boolean(v) for v in values) for k, values in out.items()}


def main():
    for run in sys.argv[1:] or sys.exit(__doc__):
        folder = ROOT / 'runs' / run
        resolved = {}
        for path in (folder / 'logs' / 'run_evaluation').glob('*/*/*/report.json'):
            resolved[path.parent.name, path.parts[-4]] = json.loads(path.read_text(encoding='utf-8'))[path.parent.name]['resolved']
        rows = [json.loads(line) for line in (folder / 'patches.jsonl').read_text(encoding='utf-8').splitlines()]
        old, total = released(run), collections.defaultdict(collections.Counter)
        with (folder / 'outcomes.csv').open('w', encoding='utf-8', newline='') as f:
            writer = csv.writer(f, lineterminator='\n')
            writer.writerow(['instance_id', 'condition', 'finish_reason', 'has_patch', 'edits_target', 'resolved'])
            for r in rows:
                key = r['instance_id'], r['condition']
                new = r['edits_target'], resolved.get(key, None if r['patch'] else False)
                writer.writerow([*key, r['finish_reason'], bool(r['patch']), *('' if v is None else v for v in new)])
                count = total[r['condition']]
                count['responses'] += 1
                count['no report'] += new[1] is None
                for name, a, b in zip(('edit', 'resolved'), new, old[key]):
                    count[name] += bool(a)
                    count['released ' + name] += bool(b)
        print(f'\n{run}\n{"condition":<22}{"responses":>10}{"edit target":>12}{"in data/":>10}{"resolved":>10}{"in data/":>10}{"no report":>11}')
        for condition, c in sorted(total.items()):
            print(f'{condition:<22}{c["responses"]:>10}{c["edit"]:>12}{"-" if run.split("/")[0] in ("agentless", "kgcompass") else c["released edit"]:>10}{c["resolved"]:>10}{c["released resolved"]:>10}{c["no report"]:>11}')


if __name__ == '__main__':
    main()
