"""Index of the released requests: experiment, LLM, task, and condition of every run in archives/."""
import json
import re
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TASK = r'(?P<task>[\w.-]+?__[\w.-]+?-\d+)'
CANDIDATE = rf'(?:candidate_responses/)?(?P<llm>\w+)/\w+?__(?:C1|C3|full)__{TASK}__(?P<condition>m\d+__\w+)/(?P<file>request|response)\.json'
CONTEXT = rf'context_runs/(?P<experiment>KIND)/(?P<llm>\w+)/(?P<file>request|response)s/{TASK}__(?P<condition>\w+)\.(?:json|bin)'
NATIVE = rf'responses/(?P<llm>\w+?)__native_\w+?__{TASK}__(?P<condition>[ABC])/(?P<file>request|response)\.json'
KINDS = {'ladder': 'ladder(?:_8192_reruns)?', 'order': 'order', 'compression': 'compression', 'merged_localizers': 'merged_localizers'}
# experiment -> LLM -> archives
ARCHIVES = {
    'candidate': {'deepseek': ('candidate_responses', 'candidate_m0_m10_deepseek', 'candidate_named_m0'), 'qwen': ('candidate_responses', 'candidate_m0_m10_qwen'),
                  'glm': ('candidate_responses', 'candidate_m0_m10_glm')},
    'ladder': {'deepseek': ('context_runs',), 'qwen': ('context_runs',), 'glm': ('context_runs_glm',)},
    'order': {'deepseek': ('context_runs',), 'qwen': ('context_runs',), 'glm': ('context_runs_glm',)},
    'compression': {'deepseek': ('context_compression_deepseek',), 'qwen': ('context_runs',), 'glm': ('context_runs_glm',)},
    'native': {'deepseek': ('native_candidates_deepseek',), 'qwen': ('native_candidates', 'native_candidates_qwen_verified')},
    'merged_localizers': {'qwen': ('context_runs',)},
}


def names():
    return [f'{e}/{llm}' for e, llms in ARCHIVES.items() for llm in llms]


def load(experiment, llm, kinds=('request',), tasks=None):
    """Yield (task, condition, kind, bytes) for the released files of one experiment and LLM."""
    pattern = CANDIDATE if experiment == 'candidate' else NATIVE if experiment == 'native' else CONTEXT.replace('KIND', KINDS[experiment])
    pattern, seen = re.compile(pattern), set()
    for archive in ARCHIVES[experiment][llm]:
        with tarfile.open(ROOT / 'archives' / f'{archive}.tar.gz') as tar:
            for member in tar:
                m = pattern.fullmatch(member.name)
                if m and m['llm'] == llm and m['file'] in kinds and (not tasks or m['task'] in tasks) and (m['task'], m['condition'], m['file']) not in seen:
                    seen.add((m['task'], m['condition'], m['file']))
                    yield m['task'], m['condition'], m['file'], tar.extractfile(member).read()


def prompt(request):
    return next(m['content'] for m in request['messages'] if m['role'] == 'user')


def shown_files(text):
    """Paths of the files whose functions the prompt shows."""
    code = text.split('--- BEGIN FILE ---', 1)[1].rsplit('--- END FILE ---', 1)[0]
    return sorted(set(re.findall(r'^### (\S+)\nCandidate C\d{4} \(', code, re.M)))


def body(request):
    """The JSON body for the endpoint."""
    request = dict(request)
    request.update(request.pop('extra_body', None) or {})
    return request


def dumps(value):
    return json.dumps(value, ensure_ascii=False, indent=1)
