#!/usr/bin/env python3
"""Run mini-SWE-agent on the 413 tasks with the Unnamed and the Named issue. Needs Docker and an OpenAI-compatible endpoint.

Usage: OPENAI_API_KEY=... python rerun/agent.py LLM --model openai/NAME --base-url URL [--tasks ...] [--workers 4]
LLM is deepseek, qwen, or glm. Trajectories, patches, and predictions go to runs/agent/LLM/.
Finished runs are skipped. Evaluate with: python rerun/evaluate.py agent/LLM
"""
import argparse
import json
import os
import sys
import tarfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yaml
from minisweagent.agents.default import DefaultAgent
from minisweagent.config import builtin_config_dir
from minisweagent.environments import get_environment
from minisweagent.models import get_model
from minisweagent.utils.serialize import recursive_merge

sys.path.insert(0, str(Path(__file__).resolve().parent))
from extract import edited_targets, targets  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
EXTRA = {'qwen': {}, 'glm': {'chat_template_kwargs': {'enable_thinking': False}}, 'deepseek': {'thinking': {'type': 'disabled'}}}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('llm', choices=EXTRA)
    parser.add_argument('--model', required=True)
    parser.add_argument('--base-url', required=True)
    parser.add_argument('--tasks', nargs='*')
    parser.add_argument('--workers', type=int, default=4)
    args = parser.parse_args()
    folder = ROOT / 'runs' / 'agent' / args.llm
    (folder / 'trajectories').mkdir(parents=True, exist_ok=True)
    (folder / 'predictions').mkdir(exist_ok=True)
    with tarfile.open(ROOT / 'archives' / 'agent_runs.tar.gz') as tar:
        tasks = [json.loads(line) for line in tar.extractfile('tasks.jsonl').read().decode('utf-8').splitlines()]
    config = yaml.safe_load((builtin_config_dir / 'benchmarks' / 'swebench_backticks.yaml').read_text(encoding='utf-8'))
    model = recursive_merge(config['model'], {
        'model_class': 'litellm_textbased', 'model_name': args.model, 'cost_tracking': 'ignore_errors',
        'model_kwargs': {'api_base': args.base_url, 'api_key': os.environ.get('OPENAI_API_KEY', 'none'), 'temperature': 0, 'max_tokens': 8192,
                         'drop_params': True, **({'extra_body': EXTRA[args.llm]} if EXTRA[args.llm] else {})}})

    def run(job):
        task, condition = job
        path = folder / 'trajectories' / f'{task["instance_id"]}__{condition}.json'
        if not path.exists():
            issue = task['problem_statement'] + ('\n\n' + task['identity_sentence'] if condition == 'marked' else '')
            image = f'docker.io/swebench/sweb.eval.x86_64.{task["instance_id"].replace("__", "_1776_")}:latest'.lower()
            environment = get_environment({**config['environment'], 'image': image}, default_type='docker')
            try:
                agent = DefaultAgent(get_model(config=model), environment, **{**config['agent'], 'step_limit': 100, 'cost_limit': 0})
                result = agent.run(issue)
            finally:
                getattr(environment, 'cleanup', lambda: None)()
            record = {'instance_id': task['instance_id'], 'condition': condition, 'exit_status': result.get('exit_status'),
                      'submission': result.get('submission') or '', 'messages': agent.messages}
            part = path.with_suffix('.part')
            part.write_text(json.dumps(record, ensure_ascii=False, default=str), encoding='utf-8')
            part.replace(path)
        return json.loads(path.read_text(encoding='utf-8'))

    jobs = [(t, c) for t in tasks if not args.tasks or t['instance_id'] in args.tasks for c in ('unmarked', 'marked')]
    with ThreadPoolExecutor(args.workers) as pool:
        records = list(pool.map(run, jobs))
    functions = targets()
    with (folder / 'patches.jsonl').open('w', encoding='utf-8', newline='\n') as f:
        for r in records:
            try:
                edited = edited_targets(r['submission'], functions[r['instance_id']])
            except (IndexError, KeyError):  # not a valid diff
                edited = None
            f.write(json.dumps({'instance_id': r['instance_id'], 'condition': r['condition'], 'finish_reason': r['exit_status'],
                                'edits_target': None if edited is None else bool(edited), 'patch': r['submission']}, ensure_ascii=False) + '\n')
    for condition in ('unmarked', 'marked'):
        with (folder / 'predictions' / f'{condition}.jsonl').open('w', encoding='utf-8', newline='\n') as f:
            for r in records:
                if r['condition'] == condition and r['submission'].strip():
                    f.write(json.dumps({'instance_id': r['instance_id'], 'model_name_or_path': f'agent_{args.llm}', 'model_patch': r['submission']}) + '\n')
    print(f'agent/{args.llm}: {len(records)} runs, {sum(bool(r["submission"].strip()) for r in records)} patches')


if __name__ == '__main__':
    main()
