#!/usr/bin/env python3
"""Compare the outcomes in data/ with the SWE-bench reports in archives/.

Usage: python analysis/records.py

Each report stores the result of every test, from which this script recomputes whether the patch resolves the task.
"""
import collections
import json
import re
import sys
import tarfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import boolean, read  # noqa: E402

ARCHIVES = Path(__file__).resolve().parents[1] / 'archives'
TASK = r'(?P<task>[\w.-]+__[\w.-]+?-\d+)'
# archive -> patterns of the report files. The named groups become the key of the run.
PATTERNS = {
    'candidate_evaluations': [rf'(?P<llm>\w+)/\w+?__(?P<cohort>C1|C3|full)__{TASK}__m(?P<m>\d+)__(?P<condition>\w+)/report\.json'],
    'candidate_named_m0': [rf'candidate_evaluations/(?P<llm>\w+)/\w+?__(?P<cohort>C1|C3)__{TASK}__m(?P<m>\d+)__(?P<condition>\w+)/report\.json'],
    **{f'candidate_m0_m10_{llm}': [rf'candidate_evaluations/(?P<llm>\w+)/\w+?__(?P<cohort>C1|C3)__{TASK}__m(?P<m>\d+)__(?P<condition>\w+)/report\.json']
       for llm in ('deepseek', 'qwen', 'glm')},
    'context_runs': [rf'context_runs/(?P<kind>ladder_8192_reruns|merged_localizers)/(?P<llm>\w+)/reports/{TASK}__(?P<condition>\w+)\.json',
                     rf'context_runs/(?P<kind>ladder|order|compression)/(?P<llm>\w+)/reports/{TASK}__(?P<condition>\w+)\.json'],
    'context_runs_glm': [rf'context_runs/(?P<kind>ladder|order|compression)/(?P<llm>\w+)/reports/{TASK}__(?P<condition>\w+)\.json'],
    'context_compression_deepseek': [rf'context_runs/(?P<kind>compression)/(?P<llm>\w+)/reports/{TASK}__(?P<condition>\w+)\.json'],
    'native_candidates': [rf'evaluations/(?P<llm>\w+?)__native_\w+?__{TASK}__(?P<condition>[ABC])\.json'],
    'native_candidates_deepseek': [rf'evaluations/(?P<llm>\w+?)__native_\w+?__{TASK}__(?P<condition>[ABC])\.json'],
    'native_candidates_qwen_verified': [rf'evaluations/(?P<llm>\w+?)__native_\w+?__{TASK}__(?P<condition>[ABC])\.json'],
    'agent_runs': [rf'evaluations/submission/(?P<llm>\w+?)__E1__{TASK}__(?P<condition>\w+)\.json'],
    'agent_runs_deepseek': [rf'evaluations/submission/(?P<llm>\w+?)__E1__{TASK}__(?P<condition>\w+)\.json'],
    'system_runs_qwen': [rf'(?P<system>\w+)/(?P<condition>\w+)/{TASK}/report\.json'],
    'system_runs_deepseek': [rf'(?P<system>\w+)/(?P<condition>\w+)/{TASK}/report\.json'],
}


def verdict(report):
    """Resolved as recomputed from the test results, and as stated by the report."""
    task = report.get('instance_id') or next(iter(report))
    stated = report.get('resolved')
    inner = (report.get('report') or report).get(task) if isinstance(report.get('report') or report, dict) else None
    if not isinstance(inner, dict):
        return stated, stated
    tests = inner.get('tests_status')
    if not tests:
        return inner.get('resolved'), inner.get('resolved')
    passed = all(not tests[k]['failure'] for k in ('FAIL_TO_PASS', 'PASS_TO_PASS')) and any(tests[k]['success'] for k in ('FAIL_TO_PASS', 'PASS_TO_PASS'))
    return passed, inner['resolved']


def load(name):
    out, patterns = {}, [re.compile(p) for p in PATTERNS[name]]
    with tarfile.open(ARCHIVES / f'{name}.tar.gz') as tar:
        for member in tar:
            match = next((m for p in patterns if (m := p.fullmatch(member.name))), None)
            if match:
                out[tuple(sorted({'archive': name, **match.groupdict()}.items()))] = verdict(json.loads(tar.extractfile(member).read()))
    return name, out


def main():
    with ProcessPoolExecutor() as pool:
        loaded = dict(pool.map(load, PATTERNS))
    index = collections.defaultdict(dict)
    for name, reports in loaded.items():
        for key, value in reports.items():
            k = dict(key)
            index[name][k.get('system') or k.get('kind') or '', k.get('llm') or '', k['task'], k.get('m') or '', k['condition']] = value
    find = lambda names, *key: next((index[n][key] for n in names if key in index[n]), None)  # noqa: E731
    small = ('candidate_evaluations', 'candidate_named_m0', 'candidate_m0_m10_deepseek', 'candidate_m0_m10_qwen', 'candidate_m0_m10_glm')
    rows = []  # table, task, outcome in data/, report

    for r in read('candidate/responses.csv'):
        rows.append(('candidate/responses.csv', r, find(small, '', r['llm'], r['instance_id'], r['m'], r['condition'])))
    context = ('context_runs', 'context_runs_glm', 'context_compression_deepseek')
    for llm, names in (('deepseek', ('ladder_deepseek', 'ladder50_deepseek', 'order_deepseek', 'compress_deepseek')),
                       ('qwen', ('ladder_qwen', 'ladder50_qwen', 'order_qwen', 'compress_qwen', 'compress50_qwen')), ('glm', ('context_glm',))):
        for name in names:
            for r in read(f'context/{name}.csv'):
                c = r.get('m') or r.get('level') or r['condition']
                size = c.lstrip('m')
                got = None
                if r.get('source') == 'rerun_8192':
                    got = find(context, 'ladder_8192_reruns', llm, r['instance_id'], '', f'm{size}_unknown')
                elif c in ('20', 'm20', '10', 'm10', '0', 'm0', 'original'):
                    got = find(small, '', llm, r['instance_id'], '20' if c == 'original' else size, 'unknown')
                for kind in ('ladder', 'order', 'compression'):
                    for form in (c, f'm{size}_unknown', f'm{size}'):
                        got = got or find(context, kind, llm, r['instance_id'], '', form)
                rows.append((f'context/{name}.csv', r, got))
    for name, archive, llm in (('responses', 'native_candidates', 'qwen'), ('verified_responses', 'native_candidates_qwen_verified', 'qwen'),
                               ('deepseek_responses', 'native_candidates_deepseek', 'deepseek'), ('verified_deepseek_responses', 'native_candidates_deepseek', 'deepseek')):
        for r in read(f'native/{name}.csv'):
            c = 'A' if r['condition'] == 'B' and r['covered_B_reuse'].lower() in ('1', 'true') else r['condition']
            rows.append((f'native/{name}.csv', r, find((archive,), '', llm, r['instance_id'], '', c)))
    for r in read('context/union_qwen.csv'):
        archives = ('context_runs',) if r['condition'] == 'D' else ('native_candidates', 'native_candidates_qwen_verified')
        c = 'A' if r['condition'] == 'B' and r['covered_B_reuse'].lower() in ('1', 'true') else r['condition']
        rows.append(('context/union_qwen.csv', r, find(archives, 'merged_localizers' if c == 'D' else '', 'qwen', r['instance_id'], '', c)))
    for r in read('agent/runs.csv'):
        rows.append(('agent/runs.csv', r, find(('agent_runs', 'agent_runs_deepseek'), '', r['llm'], r['instance_id'], '', r['condition'])))
    folder = {'baseline': 'native_localization', 'oracle': 'oracle_locations', 'added_kgcompass': 'graph_evidence', 'filler_kgcompass': 'filler', 'wrong_kgcompass': 'other_issue_evidence'}
    for prefix, archive in (('', 'system_runs_qwen'), ('deepseek_', 'system_runs_deepseek')):
        for name in ('final_t0', 'evidence_t0'):
            for r in read(f'system/single_run/{prefix}{name}.csv'):
                c = r.get('config') or r['condition']
                if c in folder:
                    rows.append((f'system/single_run/{prefix}{name}.csv', r, find((archive,), r.get('system', 'agentless').lower(), '', r['instance_id'], '', folder[c])))

    count, bad = collections.defaultdict(collections.Counter), []
    for table, r, report in rows:
        value = boolean(r['resolved'])
        c = count[table]
        c['rows'] += 1
        if report is None:
            c['no report, resolved' if value else 'no report'] += 1
            continue
        c['report'] += 1
        if bool(report[0]) != bool(value) or bool(report[0]) != bool(report[1]):
            c['different'] += 1
            bad.append((table, r['instance_id'], r.get('condition') or r.get('m') or r.get('level') or r.get('config'), r.get('llm'), r['resolved'], report))
    for table, c in count.items():
        print(f'{table:46}' + '  '.join(f'{k} {c[k]}' for k in ('rows', 'report', 'no report', 'no report, resolved', 'different')))
    for b in bad[:40]:
        print('different:', *b)
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
