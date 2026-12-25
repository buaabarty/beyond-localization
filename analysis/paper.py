#!/usr/bin/env python3
"""Recompute the results of the paper on SWE-bench Refined from the CSV files in data/.

Usage: python analysis/paper.py [setup rq1 rq2 rq3 failures takeaways]

Each part prints its tables, writes them to tables/tab-*.tex in the form that the paper includes, and writes the numbers
that the paper states in its text to tables/text_<part>.txt.
"""
import collections
import random
import re
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import LLM_NAMES, LLMS, boolean, candidate, outcome, read, task_sets, tasks  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'tables'
SIZES = (0, 10, 20)
PIPELINES = ('Agentless', 'KGCompass')
SETS = task_sets()
IDS = sorted(set(SETS['lite']) | set(SETS['verified']))
N = len(IDS)
ROWS = {(llm, i, m, condition): r for (llm, _, i, m, condition), r in candidate().items()}


# ---------------------------------------------------------------- helpers

def paired(a, b, ids=IDS):
    """Compare two outcome maps on the tasks with a score in both: pairs, first only, second only, difference in points."""
    both = [i for i in ids if a.get(i) is not None and b.get(i) is not None]
    first, second = sum(a[i] and not b[i] for i in both), sum(b[i] and not a[i] for i in both)
    return collections.namedtuple('Paired', 'n first second diff')(len(both), first, second, 100 * (second - first) / len(both))


def solved(outcomes, ids=IDS):
    return sum(bool(outcomes.get(i)) for i in ids)


def points(x):
    """A signed difference in LaTeX, for example $+2.0$."""
    text = f'{x:+.1f}'
    return '$0.0$' if text in ('+0.0', '-0.0') else f'${text}$'


def share(count, total):
    return f'{count} ({100 * count / total:.1f})'


def pct(count, total):
    return f'{100 * count / total:.1f}%'


def span(values, form='{:.1f}'):
    return f'{form.format(min(values))} to {form.format(max(values))}'


def table(name, rows=(), **cells):
    """Fill a template, write it to tables/, and print it as plain text."""
    body = '\n'.join('\\midrule' if r is None else f'{" & ".join(map(str, r))} \\\\' for r in rows)
    tex = (ROOT / 'analysis' / 'templates' / f'{name}.tex').read_text(encoding='utf-8')
    for key, value in {'rows': body, **cells}.items():
        tex = tex.replace(f'<<{key}>>', str(value))
    assert '<<' not in tex, name
    OUT.mkdir(exist_ok=True)
    (OUT / f'{name}.tex').write_text(tex, encoding='utf-8', newline='\n')
    print('\n' + plain(re.search(r'\\caption\{(.*)\}', tex).group(1)) + f'  [{name}]')
    lines = []
    for line in re.search(r'\\toprule(.*)\\bottomrule', tex, re.S).group(1).strip().split('\\\\\n'):
        line = re.sub(r'\\(midrule|cmidrule(\(.*?\))?\{.*?\}|addlinespace(\[.*?\])?)', '', line)
        line = re.sub(r'\\multicolumn\{(\d+)\}\{\w\}\{(.*?)\}', lambda x: x.group(2) + ' &' * (int(x.group(1)) - 1), line)
        lines.append([plain(c) for c in line.split('&')])
    width = [min(60, max(len(r[k]) for r in lines if k < len(r))) for k in range(max(map(len, lines)))]
    for r in lines:
        print('  ' + '  '.join(c[:60].ljust(w) if k == 0 else c[:60].rjust(w) for k, (c, w) in enumerate(zip(r, width))).rstrip())


def plain(tex):
    tex = re.sub(r'\\shortstack\{(.*?)\}', lambda x: x.group(1).replace('\\\\', ' '), tex.replace('\n', ' '))
    tex = re.sub(r'\\(textsc|texttt|emph|textit|textbf)\{(.*?)\}', r'\2', tex)
    tex = re.sub(r'Table~\\ref\{.*?\}', 'the previous table', tex)
    return re.sub(r'\s+', ' ', tex.replace('\\to', '->').replace('\\Delta', 'diff').replace('\\%', '%').replace('\\bottomrule', '').replace('$', '').replace('---', '-').replace('\\\\', '')).strip()


class Text:
    """Collect the numbers that the paper states outside its tables."""

    def __init__(self, part):
        self.path, self.lines = OUT / f'text_{part}.txt', []

    def add(self, what, value):
        self.lines.append(f'{what}: {value}')

    def close(self):
        OUT.mkdir(exist_ok=True)
        self.path.write_text('\n'.join(self.lines) + '\n', encoding='utf-8', newline='\n')
        print(f'\nNumbers in the text  [{self.path.name}]\n  ' + '\n  '.join(self.lines))


# ---------------------------------------------------------------- outcomes per experiment

def response(llm, m, condition, field='resolved'):
    """One column of the candidate experiment as a map from task to True, False, or None."""
    return {i: None if (r := ROWS.get((llm, i, m, condition))) is None else boolean(r[field]) for i in IDS}


def context(*names):
    """Outcomes and target edits of the context variants: condition -> task -> value. m0 and 0 name the same list."""
    resolved, edits = collections.defaultdict(dict), collections.defaultdict(dict)
    for name in names:
        for r in read(f'context/{name}.csv'):
            c = r.get('m') or r.get('level') or r['condition']
            c = c[1:] if re.fullmatch(r'm\d+', c) else c
            resolved[c][r['instance_id']] = boolean(r['resolved'])
            edits[c][r['instance_id']] = boolean(r.get('touch_g') or r.get('final_gt_any'))
    return resolved, edits


def variants(llm):
    """All list sizes, orders, and compressed lists of one LLM, with the same condition names for every LLM."""
    if llm == 'glm':
        resolved, edits = context('context_glm')
    else:
        resolved, edits = context(*{'qwen': ('compress_qwen', 'compress50_qwen'), 'deepseek': ('compress_deepseek',)}[llm],
                                  f'ladder_{llm}', f'ladder50_{llm}', f'order_{llm}')
        for method in ('longcodezip', 'llmlingua2'):
            if method in resolved:
                resolved[f'{method}_20'], edits[f'{method}_20'] = resolved[method], edits[method]
    return resolved, edits


def native(llm):
    """Rows of the native-candidate experiment: (task, condition) -> row."""
    names = {'deepseek': ('verified_deepseek_responses', 'deepseek_responses'), 'qwen': ('verified_responses', 'responses')}[llm]
    return {(r['instance_id'], r['condition']): r for name in names for r in read(f'native/{name}.csv')}


def agent(llm, condition):
    return {r['instance_id']: r for r in read('agent/runs.csv') if r['llm'] == llm and r['condition'] == condition}


def systems(llm):
    """(system, baseline or oracle) -> task -> resolved, and system -> tasks whose own localization reaches the changed code."""
    prefix = '' if llm == 'qwen' else 'deepseek_'
    out, reached = collections.defaultdict(dict), collections.defaultdict(set)
    ranks = read('system/final_predictions.csv') if llm == 'qwen' else read('system/single_run/deepseek_final_t0.csv')
    for r in ranks:
        rank = r.get('oracle_rank') or r.get('baseline_oracle_rank')
        if r['config'] == 'baseline' and rank and float(rank) < 9999:
            reached[r['system']].add(r['instance_id'])
    for r in read(f'system/single_run/{prefix}final_t0.csv'):
        out[r['system'], r['config']][r['instance_id']] = bool(boolean(r['resolved']))
    for condition, config in (('unmarked', 'baseline'), ('marked', 'oracle')):
        rows = agent(llm, condition)
        out['mini-SWE-agent', config] = {i: bool(boolean(r['resolved'])) for i, r in rows.items()}
        if config == 'baseline':
            reached['mini-SWE-agent'] = {i for i, r in rows.items() if r['first_target_file_step'] not in ('', 'None')}
    return out, reached


def scored_pairs(llm, m):
    """(Unnamed, Named) rows of the tasks with a score in both conditions."""
    pairs = {i: (ROWS.get((llm, i, m, 'unknown')), ROWS.get((llm, i, m, 'known'))) for i in IDS}
    return {i: p for i, p in pairs.items() if outcome(p[0]) is not None and outcome(p[1]) is not None}


def mapped_pairs(llm, m):
    """scored_pairs() with a record of the edited functions in both conditions."""
    return {i: p for i, p in scored_pairs(llm, m).items() if all(boolean(r['touch_g']) is not None for r in p)}


def edit_and_resolution(llm, m):
    """Pairs, edits of a target (Unnamed, Named), and resolved tasks (Unnamed, Named), the data of Figure 2."""
    pairs = mapped_pairs(llm, m).values()
    return (len(pairs), *(sum(boolean(p[k]['touch_g']) for p in pairs) for k in (0, 1)), *(sum(outcome(p[k]) for p in pairs) for k in (0, 1)))


# ---------------------------------------------------------------- parts

def setup():
    text, rows = Text('setup'), read('screening.csv')
    first = [r for r in rows if r['changes_only_existing_functions'] == '1']
    lite = {r['instance_id'] for r in first if r['in_lite'] == '1' and r['lite_label_matches_issue_version'] == '1'
            and r['lite_description_quality'] != 'Not enough info' and r['lite_solution_in_description'] not in ('Misleading', 'Exact patch')}
    verified = {r['instance_id'] for r in first if r['in_verified'] == '1' and r['verified_quality_kept'] == '1'}
    assert lite == set(SETS['lite']) and verified == set(SETS['verified'])
    text.add('Tasks of SWE-bench Lite and Verified', f'{sum(r["in_lite"] == "1" for r in rows)} and {sum(r["in_verified"] == "1" for r in rows)}')
    text.add('Tasks whose developer patch changes only existing functions, Lite and Verified',
             f'{sum(r["in_lite"] == "1" for r in first)} and {sum(r["in_verified"] == "1" for r in first)}')
    text.add('Tasks after the quality labels, Lite and Verified', f'{len(lite)} and {len(verified)}')
    text.add('Shared tasks and distinct tasks', f'{len(lite & verified)} and {len(lite | verified)}')
    text.close()


def rq1():
    text = Text('rq1')
    # (a) native candidates
    rows, rises = [], []
    for llm in ('deepseek', 'qwen'):
        data = native(llm)
        res = {c: {i: boolean(data[i, c]['resolved']) for i in IDS} for c in 'ABC'}
        edits = {c: sum(boolean(data[i, c]['final_gt_any']) is True for i in IDS) for c in 'ABC'}
        missing = [i for i in IDS if data[i, 'A']['coverage'] != 'covered']
        p = paired(res['A'], res['B'], missing)
        a, b = solved(res['A'], missing), solved(res['B'], missing)
        rows.append([LLM_NAMES[llm], N - len(missing), edits['A'], share(solved(res['A']), N), edits['B'], share(solved(res['B']), N), p.n, f'{a} $\\to$ {b}', points(p.diff)])
        rises.append(p.diff)
        text.add(f'(a) {LLM_NAMES[llm]}, tasks with a missing target', len(missing))
        text.add(f'(a) {LLM_NAMES[llm]}, tasks still unresolved with every target present', f'{p.n - b} of {p.n}')
        text.add(f'(a) {LLM_NAMES[llm]}, tasks whose prompts exceed the context window', sum(all(res[c][i] is None for c in 'ABC') for i in IDS))
    text.add('Rise of the resolution rate from A to B, tasks with missing targets', span(rises) + ' points')
    table('tab-native-coverage', rows)

    # (b) merged localizers
    resolved, edits = context('union_qwen')
    merged = {r['instance_id'] for r in read('context/union_coverage_qwen.csv') if r['coverage_union'] == 'covered'}
    covered = sum(native('qwen')[i, 'A']['coverage'] == 'covered' for i in IDS)
    table('tab-union', [[name, cover, solved(edits[c]), solved(resolved[c])] for name, c, cover in
                        (('A: native', 'A', covered), ('B: A + missing $G$', 'B', N), ('Merged list', 'D', len(merged)))])
    p = paired(resolved['A'], resolved['D'])
    text.add('(b) Native candidates to merged list', f'{p.n} pairs, {p.diff:+.1f} points')

    # (c) oracle-excluded functions beside the targets
    rows, contrasts, changed = [], [], []
    for llm in LLMS:
        resolved, edits = variants(llm)
        for k, m in enumerate(('0', '20', '50')):
            diff = '---' if m == '0' else points(paired(resolved['0'], resolved[m]).diff)
            rows.append([LLM_NAMES[llm] if k == 0 else '', 'None' if m == '0' else m, solved(edits[m]), solved(resolved[m]), diff])
        outcomes = {m: resolved[str(m)] if llm == 'deepseek' else response(llm, m, 'unknown') for m in SIZES}
        for k, (a, b) in enumerate(((0, 10), (0, 20), (10, 20))):
            p = paired(outcomes[a], outcomes[b])
            contrasts.append([LLM_NAMES[llm] if k == 0 else '', f'$m={a} \\to m={b}$', p.n, p.first, p.second, points(p.diff)])
            changed.append((llm, p))
        if llm != 'glm':
            rows.append(None)
            contrasts.append(None)
    table('tab-added-functions', rows)
    rows = []
    for llm in LLMS:
        cells = []
        for m in (10, 20):
            used = [r for i in IDS if (r := ROWS.get((llm, i, m, 'unknown'))) and r['distractor_touch'] != '' and r['nonempty_patch'] == '1']
            hit = sum(r['distractor_touch'] == '1' for r in used)
            cells.append(f'{hit}/{len(used)} ({100 * hit / len(used):.1f})')
        rows.append([LLM_NAMES[llm], *cells])
    table('tab-candidate-composition', rows)
    table('tab-count-contrasts', contrasts)
    diffs = [p.diff for llm, p in changed if llm != 'glm']
    text.add('(c) DeepSeek and Qwen, differences between list sizes', f'{span(diffs, "{:+.1f}")} points, {sum(d > 0 for d in diffs)} of {len(diffs)} positive')
    text.add('Tasks resolved at only one of two list sizes', span([p.first + p.second for _, p in changed], '{}'))
    alone = response('glm', 0, 'unknown')
    for m in (10, 20):
        with_functions = response('glm', m, 'unknown')
        lost = [i for i in IDS if alone[i] and with_functions[i] is False]
        same = sum(ROWS['glm', i, m, 'unknown']['touch_g'] == '1' and ROWS['glm', i, m, 'unknown']['distractor_touch'] == '0' for i in lost)
        text.add(f'(c) GLM, tasks resolved at m=0 but not at m={m}, and those whose patch at m={m} edits a target and no oracle-excluded function', f'{len(lost)}, {same}')
    sympy = 'sympy__sympy-18211'
    resolved, _ = variants('glm')
    text.add('(c) GLM on SymPy task 18211, Unnamed', ', '.join(f'm={m} {"resolved" if resolved[m][sympy] else "failed"}' for m in ('0', '10', '15', '20', '50')))
    text.add('(c) GLM on SymPy task 18211, Named', f'm=10 {"resolved" if response("glm", 10, "known")[sympy] else "failed"}')

    # (d) repair systems with oracle locations
    data = {llm: systems(llm) for llm in ('deepseek', 'qwen')}
    rows, split = [], []
    for system in (*PIPELINES, 'mini-SWE-agent'):
        name = system if system == 'mini-SWE-agent' else f'\\textsc{{{system}}}'
        for k, config in enumerate(('baseline', 'oracle')):
            rows.append([name if k == 0 else '', ('w/o oracle', 'w/ oracle')[k], *(share(solved(data[llm][0][system, config]), N) for llm in data)])
        cells = []
        for llm, (out, reached) in data.items():
            hit = [i for i in IDS if i in reached[system]]
            for group in (hit, [i for i in IDS if i not in reached[system]]):
                cells += [len(group), f'{solved(out[system, "baseline"], group)} $\\to$ {solved(out[system, "oracle"], group)}']
        split.append([name, *cells])
    table('tab-oracle-main', rows)
    table('tab-baseline-span', split)
    for llm, (out, _) in data.items():
        text.add(f'(d) mini-SWE-agent with {LLM_NAMES[llm]}, more tasks with oracle locations', solved(out['mini-SWE-agent', 'oracle']) - solved(out['mini-SWE-agent', 'baseline']))

    # (e) graph evidence
    rows = []
    for llm, (out, _) in data.items():
        evidence = collections.defaultdict(dict)
        for r in read(f'system/single_run/{"" if llm == "qwen" else "deepseek_"}evidence_t0.csv'):
            evidence[r['condition']][r['instance_id']] = bool(boolean(r['resolved']))
        ids = sorted(evidence['added_kgcompass'])
        counts = [solved(out['Agentless', 'oracle'], ids), *(solved(evidence[f'{c}_kgcompass'], ids) for c in ('added', 'filler', 'wrong'))]
        rows.append([LLM_NAMES[llm], *(share(c, len(ids)) for c in counts)])
        text.add(f'(e) {LLM_NAMES[llm]}, tasks with evidence, and more tasks with graph evidence than without', f'{len(ids)}, {counts[1] - counts[0]}')
    table('tab-evidence-transfer', rows)
    text.close()


def rq2():
    text = Text('rq2')
    data = {llm: variants(llm) for llm in LLMS}
    rows = []
    names = {'50': '50', '20': '20', '15': '15', '10': '10', '5': '5', '0': '0', 'longcodezip_20': '20, LongCodeZip', 'llmlingua2_20': '20, LLMLingua-2',
             'longcodezip_50': '50, LongCodeZip', 'llmlingua2_50': '50, LLMLingua-2'}
    for condition, name in names.items():
        prefix = '\\addlinespace[2pt]\n' if condition == 'longcodezip_20' else ''
        rows.append([prefix + name, *(solved(data[llm][k][condition]) for llm in LLMS for k in (1, 0))])
    table('tab-ladder', rows)
    for llm in LLMS:
        resolved = data[llm][0]
        text.add(f'(a) {LLM_NAMES[llm]}, resolved tasks across the list sizes from 0 to 20', span([solved(resolved[m]) for m in ('0', '5', '10', '15', '20')], '{}'))
        kept = [i for i in IDS if resolved['20'].get(i)]
        text.add(f'(a) {LLM_NAMES[llm]}, tasks resolved at m=20 that are also resolved at m=0', f'{solved(resolved["0"], kept)} of {len(kept)}')
    text.add('(a) GLM, paired difference from m=20 to m=0', f'{paired(data["glm"][0]["20"], data["glm"][0]["0"]).diff:+.1f} points')
    for first, second, what in (('0', '20', 'with the targets alone but not at m=20'), ('20', '0', 'at m=20 but not with the targets alone')):
        both = [i for i in IDS if all(data[llm][0][first].get(i) and not data[llm][0][second].get(i) for llm in ('deepseek', 'qwen'))]
        text.add(f'(a) Tasks that both DeepSeek and Qwen resolve {what}', len(both))
    django = 'django__django-15569'
    for m in ('5', '15'):
        text.add(f'(a) Django task 15569 at m={m}', ', '.join(f'{LLM_NAMES[llm]} {"resolved" if data[llm][0][m][django] else "failed"}' for llm in ('deepseek', 'qwen')))
    prompts = collections.defaultdict(dict)
    for r in read('context/ladder50_qwen.csv') + read('context/compress50_qwen.csv'):
        if r['prompt_tokens']:
            prompts[r['condition']][r['instance_id']] = int(r['prompt_tokens'])
    text.add('(b) Qwen, median prompt tokens with 50 functions, LongCodeZip, and LLMLingua-2',
             ', '.join(f'{statistics.median(prompts[c][i] for i in IDS if i in prompts[c]):,.0f}' for c in ('m50', 'longcodezip_50', 'llmlingua2_50')))
    more = [solved(data[llm][1][f'{c}_{m}']) > solved(data[llm][1][m]) for llm in LLMS for c in ('longcodezip', 'llmlingua2') for m in ('20', '50')]
    text.add('(b) Settings in which compression leads more patches to edit a target', f'{sum(more)} of {len(more)}')
    for llm in ('qwen', 'glm'):
        text.add(f'(b) {LLM_NAMES[llm]}, paired differences of LongCodeZip and LLMLingua-2 from 50 uncompressed functions',
                 ' and '.join(f'{paired(data[llm][0]["50"], data[llm][0][f"{c}_50"]).diff:+.1f}' for c in ('longcodezip', 'llmlingua2')))
    text.close()


def rq3():
    text, t = Text('rq3'), tasks()
    # (a) naming the targets when the code is visible
    rows, named = [], []
    for llm in ('deepseek', 'qwen'):
        data = native(llm)
        res = {c: {i: boolean(data[i, c]['resolved']) for i in IDS} for c in 'BC'}
        edits = {c: sum(boolean(data[i, c]['final_gt_any']) is True for i in IDS) for c in 'BC'}
        present = [i for i in IDS if data[i, 'A']['coverage'] == 'covered']
        groups = [paired(res['B'], res['C'], ids) for ids in (IDS, present, [i for i in IDS if i not in set(present)])]
        named.append(groups[2].diff)
        rows.append([LLM_NAMES[llm], edits['B'], share(solved(res['B']), N), edits['C'], share(solved(res['C']), N), *(f'{points(p.diff)} ({p.n})' for p in groups)])
    table('tab-native-naming', rows)
    text.add('(a) Naming after the target code was added, tasks with missing targets', f'{span(named, "{:+.1f}")} points')

    outcomes, strata, effect, edit_rise, resolution_rise, unnamed, with_names, only_named, both_edit, levels = [], [], [], [], [], [], [], [], [], collections.defaultdict(list)
    for llm in LLMS:
        for m in SIZES:
            u, k = response(llm, m, 'unknown'), response(llm, m, 'known')
            p = paired(u, k)
            effect.append(p.diff)
            name = LLM_NAMES[llm] if m == 0 else ''
            outcomes.append([name, m, share(solved(u), N), share(solved(k), N), p.first, p.second, points(p.diff)])
            cells = []
            for level in ('full', 'none'):
                q = paired(u, k, [i for i in IDS if t[i]['issue_names_target'] == level])
                levels[level].append(q.diff)
                cells += [q.n, points(q.diff)]
            strata.append([name, m, *cells])
            n, edit_u, edit_k, res_u, res_k = edit_and_resolution(llm, m)
            edit_rise.append(100 * (edit_k - edit_u) / n)
            resolution_rise.append(100 * (res_k - res_u) / n)
            unnamed.append(100 * edit_u / n)
            with_names.append(100 * edit_k / n)
            if (llm, m) == ('glm', 20):
                text.add('(a) GLM at m=20, patches that edit a target and resolved tasks, Unnamed to Named', f'{edit_u} to {edit_k} and {res_u} to {res_k}')
            pairs = mapped_pairs(llm, m)
            gain = {g: 100 * sum(outcome(b) - outcome(a) for a, b in pairs.values() if (a['touch_g'] == '1', b['touch_g'] == '1') == g) / len(scored_pairs(llm, m)) for g in ((False, True), (True, True))}
            only_named.append(gain[False, True])
            both_edit.append(gain[True, True])
        if llm != 'glm':
            outcomes.append(None)
            strata.append(None)
    table('tab-candidate-outcomes', outcomes)
    table('tab-issue-strata', strata)
    text.add('(a) Rise of the resolution rate with the names, 9 settings', f'{span(effect)} points')
    text.add('(a) Figure 2, rise of the target-edit rate', f'{span(edit_rise)} points')
    text.add('(a) Figure 2, rise of the resolution rate', f'{span(resolution_rise)} points')
    text.add('(a) Pairs in which the Unnamed patch already edits a target', f'{span(unnamed)} percent')
    text.add('(a) Pairs in which the Named patch edits a target', f'{span(with_names)} percent')
    text.add('(a) Contribution of the pairs in which only the Named patch edits a target', f'{span(only_named)} points')
    text.add('(a) Contribution of the pairs in which both patches edit a target', f'{span(both_edit, "{:+.1f}")} points')
    for llm in LLMS:
        missed = [ROWS[llm, i, 0, 'unknown'] for i in IDS if ROWS[llm, i, 0, 'unknown']['touch_g'] != '1']
        empty = {c: sum(ROWS[llm, i, 0, c]['nonempty_patch'] != '1' for i in IDS) for c in ('unknown', 'known')}
        text.add(f'(a) {LLM_NAMES[llm]} at m=0, Unnamed responses that edit no target, of these without a usable patch, and Named responses without a usable patch',
                 f'{len(missed)}, {sum(r["nonempty_patch"] != "1" for r in missed)}, {empty["known"]}')
    text.add('(a) Differences when the issue names all targets', f'{span(levels["full"], "{:+.1f}")} points')
    full = [i for i in IDS if t[i]['issue_names_target'] == 'full']
    u, k = response('glm', 0, 'unknown'), response('glm', 0, 'known')
    lost = [i for i in full if u[i] and k[i] is False]
    text.add('(a) GLM at m=0, issue names all targets: resolved only without and only with the names', f'{len(lost)} and {paired(u, k, full).second}')
    text.add('(a) Of the tasks resolved only without the names, both patches edit a target', sum(all(ROWS['glm', i, 0, c]['touch_g'] == '1' for c in ('unknown', 'known')) for i in lost))

    # (b) agent
    rows = []
    for llm in LLMS:
        u, k = agent(llm, 'unmarked'), agent(llm, 'marked')
        value = {f: [{i: boolean(r[f]) for i, r in runs.items()} for runs in (u, k)] for f in ('resolved', 'touch_g')}
        steps = [[int(r['first_target_file_step']) for r in runs.values() if r['first_target_file_step'] not in ('', 'None')] for runs in (u, k)]
        calls = [statistics.median(int(r['n_calls']) for r in runs.values()) for runs in (u, k)]
        arrow = lambda a, b: f'${a:g} \\to {b:g}$'  # noqa: E731
        rows.append([LLM_NAMES[llm], arrow(*(solved(v) for v in value['resolved'])), points(paired(*value['resolved']).diff), points(paired(*value['touch_g']).diff),
                     arrow(*map(len, steps)), arrow(*map(statistics.median, steps)), arrow(*calls)])
        text.add(f'(b) {LLM_NAMES[llm]}, more tasks resolved with the names', solved(value['resolved'][1]) - solved(value['resolved'][0]))
    table('tab-agent-outcomes', rows)

    # (c) position
    rows, moved = [], []
    for llm in LLMS:
        resolved, edits = variants(llm)
        cells = [[solved(d[c]) for c in ('20', 'targets_first', 'targets_last')] for d in (edits, resolved)]
        rows.append([LLM_NAMES[llm], *cells[0], *cells[1]])
        moved += [100 * (cells[1][j] - cells[1][0]) / N for j in (1, 2)]
        text.add(f'(c) {LLM_NAMES[llm]}, more patches that edit a target, and more resolved tasks, with the targets first than last', f'{cells[0][1] - cells[0][2]}, {cells[1][1] - cells[1][2]}')
    table('tab-order', rows)
    text.add('(c) Differences from the original order', f'at most {max(map(abs, moved)):.1f} points, {sum(d > 0 for d in moved)} positive and {sum(d < 0 for d in moved)} negative')
    text.close()


CAUSES = {'no_output': 'no_usable_patch', 'issue_underspecified': 'issue_reading', 'misread_issue': 'issue_reading', 'side_effect': 'side_effect',
          'distracted': 'other', 'other': 'other'}


def causes():
    """The cause of each labeled response in the paper's categories."""
    out = {}
    for r in read('failure_labels.csv'):
        row = ROWS[r['model'], '__'.join(r['job_id'].split('__')[-4:-2]), int(r['condition'][1:]), r['treatment']]
        out[r['job_id']] = CAUSES.get(r['label'], 'wrong_or_incomplete_repair' if row['touch_all_g'] == '1' else 'missed_target')
    return out


def kappa(a, b):
    observed = sum(x == y for x, y in zip(a, b)) / len(a)
    ca, cb = collections.Counter(a), collections.Counter(b)
    chance = sum(ca[k] * cb[k] for k in ca) / len(a) ** 2
    return (observed - chance) / (1 - chance)


def failures():
    text = Text('failures')
    overlap = {(r['llm'], int(r['m']), r['instance_id']): r['category'] for r in read('candidate/statement_overlap.csv')}
    rows, total, shares = [], [0, 0, 0], []
    for llm in LLMS:
        for m in SIZES:
            c = [0, 0, 0]
            for i, (u, k) in scored_pairs(llm, m).items():
                if outcome(u) != outcome(k):
                    same = bool(k['g_edited']) and k['g_edited'] == u['g_edited']
                    c = [c[0] + 1, c[1] + same, c[2] + (same and overlap[llm, m, i] == 'same')]
            total = [a + b for a, b in zip(total, c)]
            shares.append(100 * c[1] / c[0])
            rows.append([LLM_NAMES[llm] if m == 0 else '', m, *c])
        rows.append(None)
    table('tab-discordant-sets', [*rows, ['All', '---', *total]])
    text.add('Pairs that edit the same targets', f'{total[1]} of {total[0]} ({pct(total[1], total[0])}), {span(shares)} percent per setting')
    text.add('Of these, pairs that also edit the same statements', f'{total[2]} ({pct(total[2], total[1])})')
    failed = [r for r in read('candidate/failed_test_counts.csv') if r['m'] == '20']
    broke = sum(int(r['previously_passing_failed']) > 0 for r in failed)
    text.add('Failed patches at m=20 that break a passing test', f'{broke} of {len(failed):,} ({pct(broke, len(failed))})')
    done = [r for r in ROWS.values() if r['llm'] == 'deepseek' and r['finish_reason']]
    text.add('DeepSeek responses in the candidate experiment, without a patch, and with a patch that fails the AST processing',
             f'{len(done):,}, {sum(r["stage"] == "no_patch" for r in done)}, {sum(r["stage"] == "processing_failure" for r in done)}')

    labels, merged = read('failure_labels.csv'), causes()
    raw, count = collections.Counter(r['label'] for r in labels), collections.Counter(merged.values())
    cell = lambda k: f'{count[k]} & {100 * count[k] / len(labels):.1f}'  # noqa: E731
    table('tab-failure-causes', repair=cell('wrong_or_incomplete_repair'), missed=cell('missed_target'), no_patch=cell('no_usable_patch'),
          reading=cell('issue_reading'), side=cell('side_effect'), other=cell('other'), unstated=raw['issue_underspecified'], misread=raw['misread_issue'],
          distracted=raw['distracted'], none=raw['other'])
    groups = [r['groups'].split('+') for r in labels]
    text.add('Responses of the first rule, the second rule, and both without duplicates', f'{sum("G1" in g for g in groups)}, {sum("G2" in g or "G3" in g for g in groups)}, {len(labels)}')
    text.add('Responses without a patch, and responses that GPT-6.1 labels', f'{sum(r["labeler"] != "gpt" for r in labels)}, {sum(r["labeler"] == "gpt" for r in labels)}')
    sample = read('failure_annotation.csv')
    label = {'A': [r['label_A'] for r in sample], 'B': [r['label_B'] for r in sample], 'GPT-6.1': [merged[r['job_id']] for r in sample]}
    weight = [int(r['stratum_size']) / int(r['drawn']) for r in sample]
    for x, y in (('A', 'B'), ('A', 'GPT-6.1'), ('B', 'GPT-6.1')):
        same = [a == b for a, b in zip(label[x], label[y])]
        text.add(f'Annotation, {x} and {y}', f'{sum(same)} of {len(same)}, kappa {kappa(label[x], label[y]):.2f}, weighted agreement '
                 f'{100 * sum(w for w, s in zip(weight, same) if s) / sum(weight):.1f}%')
    controls = read('failure_controls.csv')
    text.add(f'GPT-6.1 on {len(controls)} responses with known answers, correct on target edits, fail-to-pass outcomes, and naming a target before the first edit',
             ', '.join(str(sum(r[f'gpt_{q}'] == r[f'fact_{q}'] for r in controls)) for q in ('touches_target', 'target_tests_pass', 'mentions_target_before_first_diff')))
    text.close()


def takeaways(n=100, samples=2000, threshold=3, seed=20261024):
    text = Text('takeaways')
    for llm in LLMS:
        resolved, rng, hits = variants(llm)[0], random.Random(seed), 0
        for _ in range(samples):
            drawn = rng.sample(IDS, n)
            hits += 100 * (solved(resolved['50'], drawn) - solved(resolved['0'], drawn)) / n <= -threshold
        text.add(f'{LLM_NAMES[llm]}, share of {samples:,} random samples of {n} tasks in which 50 oracle-excluded functions lower the resolution rate by at least {threshold} points',
                 f'{100 * hits / samples:.0f}%')
    text.close()


PARTS = {f.__name__: f for f in (setup, rq1, rq2, rq3, failures, takeaways)}

if __name__ == '__main__':
    for part in sys.argv[1:] or PARTS:
        print(f'\n===== {part} =====')
        PARTS[part]()
