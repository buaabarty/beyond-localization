#!/usr/bin/env python3
"""Send the released requests to an OpenAI-compatible endpoint and save the responses.

Usage: OPENAI_API_KEY=... python rerun/generate.py --base-url http://localhost:8000/v1 RUN...
RUN is EXPERIMENT/LLM, for example ladder/qwen. Responses go to runs/RUN/responses/. Finished requests are skipped.
"""
import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import runs  # noqa: E402


def send(url, request, retries, timeout):
    headers = {'Content-Type': 'application/json', 'Authorization': 'Bearer ' + os.environ.get('OPENAI_API_KEY', 'none')}
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, json.dumps(request).encode(), headers), timeout=timeout) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            message = f'HTTP {e.code}: {e.read()[:300].decode("utf-8", "replace")}'
            if e.code not in (408, 429) and e.code < 500:
                break
        except (urllib.error.URLError, TimeoutError, ConnectionError, json.JSONDecodeError) as e:
            message = repr(e)
        if attempt < retries:
            time.sleep(2 ** attempt)
    raise RuntimeError(message)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('runs', nargs='+', choices=runs.names(), metavar='RUN')
    parser.add_argument('--base-url', required=True)
    parser.add_argument('--model', help='model name at the endpoint, if it differs from the released request')
    parser.add_argument('--max-tokens', type=int, help='output limit, if it differs from the released request')
    parser.add_argument('--tasks', nargs='*', help='only these tasks')
    parser.add_argument('--conditions', nargs='*', help='only these conditions, for example m20__unknown')
    parser.add_argument('--workers', type=int, default=4)
    parser.add_argument('--retries', type=int, default=3)
    parser.add_argument('--timeout', type=int, default=3600)
    args = parser.parse_args()
    failed = 0
    for run in args.runs:
        experiment, llm = run.split('/')
        folder = runs.ROOT / 'runs' / run / 'responses'
        folder.mkdir(parents=True, exist_ok=True)

        def one(item):
            task, condition, _, data = item
            target = folder / f'{task}@{condition}.json'
            if target.exists():
                return None
            request = runs.body(json.loads(data))
            request['model'] = args.model or request['model']
            request['max_tokens'] = args.max_tokens or request['max_tokens']
            if llm == 'glm':
                request['chat_template_kwargs'] = {'enable_thinking': False}
            try:
                response = send(args.base_url.rstrip('/') + '/chat/completions', request, args.retries, args.timeout)
            except RuntimeError as e:
                print(f'{task} {condition}: {e}', file=sys.stderr)
                return False
            part = target.with_suffix('.part')
            part.write_text(runs.dumps(response), encoding='utf-8')
            part.replace(target)
            return True

        items = [i for i in runs.load(experiment, llm, tasks=args.tasks) if not args.conditions or i[1] in args.conditions]
        with ThreadPoolExecutor(args.workers) as pool:
            results = list(pool.map(one, items))
        failed += results.count(False)
        print(f'{run}: {results.count(True)} new, {results.count(None)} already there, {results.count(False)} failed')
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
