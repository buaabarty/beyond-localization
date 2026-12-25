#!/usr/bin/env python3
"""Turn responses into patches and record which target functions each patch edits.

Usage: python rerun/extract.py RUN...            read the responses that generate.py saved in runs/
       python rerun/extract.py --released RUN... read the released responses in archives/
RUN is EXPERIMENT/LLM, for example ladder/qwen. For each run, this writes runs/RUN/patches.jsonl and one prediction file
for each condition in runs/RUN/predictions/, which rerun/evaluate.py passes to the SWE-bench harness.
"""
import argparse
import collections
import json
import re
import sys
import tarfile
import warnings
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import agentless  # noqa: E402
import kgcompass  # noqa: E402
import runs  # noqa: E402

sys.path.insert(0, str(runs.ROOT / 'analysis'))
from common import read  # noqa: E402

OUT = runs.ROOT / 'runs'
_files = {}


def base_files():
    """Task -> path -> content at the base commit."""
    if not _files:
        with tarfile.open(runs.ROOT / 'archives' / 'base_files.tar.gz') as tar:
            blobs = {}
            for member in tar:
                data = tar.extractfile(member).read()
                if member.name == 'index.json':
                    index = json.loads(data)
                else:
                    blobs[member.name.split('/')[1]] = data
        _files.update({t: {p: blobs[h].decode('utf-8') for p, h in paths.items()} for t, paths in index.items()})
    return _files


def edited_targets(patch, targets):
    """Target functions that a patch edits. None if only an insertion at the border of a target could count."""
    hit, border, path, lines, k = set(), False, None, patch.splitlines(), 0
    while k < len(lines):
        if lines[k].startswith('--- a/'):
            path = lines[k][6:]
        header = re.match(r'^@@ -(\d+)(?:,(\d+))? \+\d+(?:,(\d+))? @@', lines[k])
        k += 1
        if not header:
            continue
        old, old_left, new_left = int(header[1]), int(header[2] or 1), int(header[3] or 1)
        old += old_left == 0
        run = None  # first line, last line, whether a changed line has code
        blocks = []
        while old_left or new_left:
            line = lines[k]
            k += 1
            if line.startswith('\\'):
                continue
            if line[0] == ' ':
                old, old_left, new_left, run = old + 1, old_left - 1, new_left - 1, None
                continue
            if run is None:
                run = [old, old - 1, False]
                blocks.append(run)
            run[2] |= bool(line[1:].strip())
            if line[0] == '-':
                run[1], old, old_left = old, old + 1, old_left - 1
            else:
                new_left -= 1
        for first, last, code in blocks:
            for name, start, end in targets.get(path, ()) if code else ():
                if last >= first:
                    if max(first, start) <= min(last, end):
                        hit.add(name)
                elif start <= first - 1 < end:
                    hit.add(name)
                elif first - 1 in (start - 1, end):
                    border = True
    return sorted(hit) if hit else None if border else []


def targets():
    out = collections.defaultdict(lambda: collections.defaultdict(list))
    for r in read('target_functions.csv'):
        out[r['instance_id']][r['path']].append((f'{r["path"]}::{r["function"]}', int(r['start_line']), int(r['end_line'])))
    return out


def extract(item):
    """One response -> one row."""
    experiment, task, condition, text, files, finish = item
    if experiment == 'kgcompass':  # may edit files that the prompt does not show
        patch, raw = kgcompass.patch(text, base_files()[task]), ''
    elif experiment == 'agentless':  # files is the prompt
        intervals = agentless.shown_intervals(files, base_files()[task])
        shown_only = condition in ('native_localization', 'oracle_locations')  # the evidence prompts allow edits of the whole files
        patch, raw = agentless.patch(text, {p: base_files()[task][p] for p in intervals}, intervals if shown_only else None)
    else:
        patch, raw = agentless.patch(text, {p: base_files()[task][p] for p in files})
    edited = edited_targets(patch, TARGETS[task])
    return {'instance_id': task, 'condition': condition, 'finish_reason': finish, 'edits_target': None if edited is None else bool(edited),
            'edited_targets': edited, 'patch': patch, 'rejected_patch': '' if patch else raw}


def items(run, released):
    """Responses with the files that each prompt shows. A compressed list keeps the files of the full list."""
    experiment, llm = run.split('/')
    requests, responses, full = {}, {}, {}
    for task, condition, kind, data in runs.load(experiment, llm, ('request', 'response') if released else ('request',)):
        if kind == 'request':
            text = runs.prompt(json.loads(data))
            requests[task, condition] = text if experiment in runs.SYSTEM_FILES else runs.shown_files(text)
        else:
            responses[task, condition] = json.loads(data)
    if not released:
        for f in (OUT / run / 'responses').glob('*.json'):
            responses[tuple(f.stem.rsplit('@', 1))] = json.loads(f.read_text(encoding='utf-8'))
    if experiment == 'compression':
        for e in ('candidate', 'ladder'):
            for task, condition, _, data in runs.load(e, llm):
                size = re.match(r'm(20|50)(_+unknown)?$', condition)
                if size:
                    full[task, size[1]] = runs.shown_files(runs.prompt(json.loads(data)))
    for (task, condition), r in sorted(responses.items()):
        size = '50' if condition.endswith('_50') else '20'
        files = full[task, size] if experiment == 'compression' else requests[task, condition]
        choice = r['choices'][0]
        yield experiment, task, condition, choice['message'].get('content') or '', files, choice['finish_reason']


def setup():
    global TARGETS
    warnings.simplefilter('ignore', SyntaxWarning)  # from the code that is checked
    TARGETS = targets()
    base_files()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('runs', nargs='+', choices=runs.names(), metavar='RUN')
    parser.add_argument('--released', action='store_true')
    parser.add_argument('--workers', type=int, default=4)
    args = parser.parse_args()
    with ProcessPoolExecutor(args.workers, initializer=setup) as pool:
        for run in args.runs:
            rows = list(pool.map(extract, items(run, args.released), chunksize=8))
            folder = OUT / run
            (folder / 'predictions').mkdir(parents=True, exist_ok=True)
            (folder / 'patches.jsonl').write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in rows), encoding='utf-8', newline='\n')
            for condition in sorted({r['condition'] for r in rows}):
                (folder / 'predictions' / f'{condition}.jsonl').write_text(''.join(
                    json.dumps({'instance_id': r['instance_id'], 'model_name_or_path': run.replace('/', '_'), 'model_patch': r['patch']}, ensure_ascii=False) + '\n'
                    for r in rows if r['condition'] == condition and r['patch']), encoding='utf-8', newline='\n')
            print(f'{run}: {len(rows)} responses, {sum(bool(r["patch"]) for r in rows)} patches, {sum(bool(r["edits_target"]) for r in rows)} edit a target')


if __name__ == '__main__':
    main()
