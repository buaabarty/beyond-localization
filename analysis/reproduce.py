#!/usr/bin/env python3
"""Print further breakdowns of the results that the paper does not report, for example by benchmark.

The tables and numbers of the paper come from paper.py, which rq0_setup.sh to discussion.sh run.

Usage: python analysis/reproduce.py [name ...]
Without arguments, every breakdown is printed.
"""
import collections
import csv
import random
import statistics
import sys
from math import comb
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import DATA, LLM_NAMES, boolean, candidate, outcome, read, task_sets, tasks, view_rows  # noqa: E402
from stats import bootstrap_ci_multinomial, holm, mcnemar, paired  # noqa: E402

SYSTEMS = ('Agentless', 'KGCompass', 'ExpeRepair')
ORACLE_POOLS = {'Agentless': 'Agentless-best-patch', 'KGCompass': 'KGCompass-best-patch', 'ExpeRepair': 'ExpeRepair-v1.0-best-patch'}
# The comparisons by task set: 5 main comparisons, then the other Qwen and GLM views.
VIEWS = [('deepseek', 'lite', 10), ('deepseek', 'lite', 20), ('deepseek', 'verified', 20), ('deepseek', 'non_lite', 20),
         ('qwen', 'lite', 20), ('qwen', 'verified', 20), ('qwen', 'non_lite', 20), ('glm', 'lite', 20), ('glm', 'verified', 20),
         ('glm', 'non_lite', 20)]
VIEW_NAMES = {'lite': 'Lite', 'verified': 'Verified', 'non_lite': 'non-Lite', 'other232': '232 other Verified', 'all': 'All distinct 413'}
# The full fixed-prompt grid: 3 LLMs, 2 filtered task sets, and 0, 10, or 20 oracle-excluded functions.
GRID = [(llm, view, m) for llm in ('deepseek', 'qwen', 'glm') for view in ('lite', 'verified') for m in (0, 10, 20)]
SPLITS = (('lite', 'Lite 181'), ('verified', 'Verified 274'))
ROWS = candidate()


def pairs(llm, view, m):
    base = 'verified' if view in ('non_lite', 'other232') else view
    rows = view_rows(ROWS, llm, base, m)
    keep = set(task_sets()[view])
    return {i: v for i, v in rows.items() if i in keep}


def label(llm, view, m=None):
    return f'{LLM_NAMES[llm]} / {VIEW_NAMES[view]}' + (f', m={m}' if m is not None else '')


def tested(row):
    return row is not None and row['stage'] == 'tested'


def frequencies(name, folder='system/sample_frequencies'):
    with open(DATA / folder / f'{name}.csv', encoding='utf-8-sig') as f:
        return {r['instance_id']: int(r['resolved_in_samples']) for r in csv.DictReader(f)}


def expected(freq, k):
    return sum(1 - comb(10 - s, k) / comb(10, k) for s in freq.values())


def fmt_ci(ci):
    return f'[{ci[0]:.1f},{ci[1]:.1f}]'


def tab_candidate_outcomes():
    print('Table tab-candidate-outcomes: resolved, share of all scheduled tasks, and tasks without a score')
    for llm, view, m in GRID:
        p = pairs(llm, view, m)
        cells = []
        for idx in (0, 1):
            values = [outcome(v[idx]) for v in p.values()]
            scored = [v for v in values if v is not None]
            cells.append(f'{"UK"[idx]} {sum(scored)} ({100 * sum(scored) / len(p):.1f}), unscored {len(p) - len(scored)}')
        print(f'  {label(llm, view, m):24s} {cells[0]:28s} {cells[1]}')


def tab_count_contrasts():
    print('Table tab-count-contrasts: unknown prompts, second candidate count minus first '
          '(DeepSeek from the 8,192-token ladder in data/context/ladder_deepseek.csv)')
    tests = []
    ladder, _ = _context('ladder_deepseek.csv')
    for llm in ('deepseek', 'qwen', 'glm'):
        for view in ('lite', 'verified', 'all'):
            if llm == 'deepseek':
                runs = {m: {i: ladder[str(m)].get(i) for i in view_pairs(llm, view, m)} for m in (0, 10, 20)}
            else:
                runs = {m: {i: outcome(u) for i, (u, _) in view_pairs(llm, view, m).items()} for m in (0, 10, 20)}
            for a, b in ((0, 10), (0, 20), (10, 20)):
                r = paired(runs[a], runs[b])
                tests.append(r['p'])
                print(f'  {label(llm, view)}, m={a} vs m={b}: pairs {r["pairs"]}, first only {r["a_only"]}, second only {r["b_only"]}, '
                      f'{r["diff_pp"]:+.1f} {fmt_ci(r["ci_pp"])} p={r["p"]:.3f}')
    print(f'  Holm over the {len(tests)} contrasts: smallest adjusted p {min(holm(tests)):.3f}')


def view_pairs(llm, view, m):
    """pairs() for one task set, or for all 413 distinct tasks when view is 'all'."""
    if view == 'all':
        return {**pairs(llm, 'verified', m), **pairs(llm, 'lite', m)}
    return pairs(llm, view, m)


def identity(llm, view, m):
    p = view_pairs(llm, view, m)
    return paired({i: outcome(u) for i, (u, k) in p.items()}, {i: outcome(k) for i, (u, k) in p.items()})


def tab_identity_effects():
    print('Identity effects (not tabulated in the paper): Named minus Unnamed on complete pairs')
    results = []
    for llm, view, m in GRID:
        r = identity(llm, view, m)
        results.append(r)
        print(f'  {label(llm, view, m):24s} pairs {r["pairs"]} Named-only {r["b_only"]} Unnamed-only {r["a_only"]} '
              f'{r["diff_pp"]:+.1f} {fmt_ci(r["ci_pp"])} p={r["p"]:.3f}')
    adjusted = holm([r['p'] for r in results])
    print(f'  Holm over the {len(results)} naming comparisons: smallest adjusted p {min(adjusted):.3f}')
    for (llm, view, m), r, a in sorted(zip(GRID, results, adjusted), key=lambda x: x[1]['p'])[:3]:
        print(f'    {label(llm, view, m)}: raw p {r["p"]:.3f}, adjusted p {a:.3f}')
    print('  All 413 distinct tasks')
    for llm in ('deepseek', 'qwen', 'glm'):
        for m in (0, 10, 20):
            r = identity(llm, 'all', m)
            print(f'  {LLM_NAMES[llm]} all m={m}: pairs {r["pairs"]} Named-only {r["b_only"]} Unnamed-only {r["a_only"]} {r["diff_pp"]:+.1f}')
    print('  Naming effect minus DeepSeek\'s on the Lite tasks at m=20 that both LLMs score in both conditions')
    def effects(llm):
        return {i: int(bool(outcome(k))) - int(bool(outcome(u))) for i, (u, k) in pairs(llm, 'lite', 20).items()
                if outcome(u) is not None and outcome(k) is not None}
    base = effects('deepseek')
    for llm in ('qwen', 'glm'):
        e = effects(llm)
        common = sorted(set(e) & set(base))
        print(f'  {LLM_NAMES[llm]}: tasks {len(common)}, difference {100 * sum(e[i] - base[i] for i in common) / len(common):+.1f}')
    print('  The same comparison on the Verified tasks outside full Lite (not in the Holm family)')
    for llm in ('deepseek', 'qwen', 'glm'):
        for m in (0, 10, 20):
            r = identity(llm, 'non_lite', m)
            print(f'  {label(llm, "non_lite", m):24s} pairs {r["pairs"]} Named-only {r["b_only"]} Unnamed-only {r["a_only"]} {r["diff_pp"]:+.1f} p={r["p"]:.3f}')


def tab_loop_counts():
    print('Repetition loops (not tabulated in the paper): DeepSeek responses that end at the length limit')
    for view, m in (('lite', 10), ('lite', 20), ('other232', 20)):
        p = pairs('deepseek', view, m)
        loops = {c: sum(1 for u, k in p.values() if (u if c == 0 else k) and (u if c == 0 else k)['finish_reason'] == 'length') for c in (0, 1)}
        resp = {c: sum(1 for u, k in p.values() if (u if c == 0 else k) and (u if c == 0 else k)['finish_reason']) for c in (0, 1)}
        print(f'  {VIEW_NAMES[view]}, m={m}: U {loops[0]} / {resp[0]}, K {loops[1]} / {resp[1]}, '
              f'success {identity("deepseek", view, m)["diff_pp"]:+.1f}')


def tab_stage_transitions():
    print('Stage transitions (not tabulated in the paper): wins split by whether the losing response reached the tests')
    for llm, view, m in VIEWS:
        st = collections.Counter()
        complete = 0
        for u, k in pairs(llm, view, m).values():
            ou, ok = outcome(u), outcome(k)
            if ou is None or ok is None:
                continue
            complete += 1
            if ok and not ou:
                st['K_U_tested' if tested(u) else 'K_U_untested'] += 1
            if ou and not ok:
                st['U_K_tested' if tested(k) else 'U_K_untested'] += 1
        print(f'  {label(llm, view, m):32s} pairs {complete}: Named-only {st["K_U_tested"]}/{st["K_U_untested"]}, '
              f'Unnamed-only {st["U_K_tested"]}/{st["U_K_untested"]}  (loser tested/untested)')


def touch(row):
    return None if row is None else boolean(row['touch_g'])


def tab_reference_success():
    print('Target edits and success per task set (Figure 2 pools them, see all-tasks): reference touch and success on common pairs, and the decomposition of the effect')
    for llm, view, m in GRID:
        groups = collections.defaultdict(lambda: [0, 0, 0])
        ref = [0, 0, 0, 0, 0]
        complete = 0
        for u, k in pairs(llm, view, m).values():
            ou, ok = outcome(u), outcome(k)
            if ou is None or ok is None:
                continue
            complete += 1
            tu, tk = touch(u), touch(k)
            if tu is None or tk is None:
                g = 'mapping_unknown'
            else:
                g = 'both' if tu and tk else 'known_only' if tk else 'unknown_only' if tu else 'neither'
                ref = [ref[0] + 1, ref[1] + tu, ref[2] + tk, ref[3] + ou, ref[4] + ok]
            groups[g][0] += 1
            groups[g][1] += ok
            groups[g][2] += ou
        contrib = {g: 100 * (v[1] - v[2]) / complete for g, v in groups.items()}
        print(f'  {label(llm, view, m):28s} pairs {ref[0]} touch {ref[1]} / {ref[2]} success {ref[3]} / {ref[4]}; '
              f'known-only {contrib.get("known_only", 0):+.1f} both {contrib.get("both", 0):+.1f}')


def tab_discordant_sets():
    print('Table tab-discordant-sets: edit sets of the final patches in pairs whose outcomes differ')
    total = collections.Counter()
    for llm, view, m in [(llm, view, m) for llm in ('deepseek', 'qwen', 'glm') for view in ('lite', 'non_lite', 'verified') for m in (0, 10, 20)]:
        d = same = every = exact = files = 0
        for u, k in pairs(llm, view, m).values():
            ou, ok = outcome(u), outcome(k)
            if ou is None or ok is None or ou == ok:
                continue
            d += 1
            files += bool(k['files'] and u['files'] and set(k['files'].split(';')) == set(u['files'].split(';')))
            if k['g_edited'] and k['g_edited'] == u['g_edited']:
                same += 1
                if k['touch_all_g'] == '1' and u['touch_all_g'] == '1':
                    every += 1
                    exact += k['outside_g'] == '0' and u['outside_g'] == '0'
        print(f'  {label(llm, view, m):32s} pairs {d} same G {same} all G {every} exactly G {exact} same files {files}')
        if view != 'verified':
            for scope in ('all', view, llm, f'm={m}'):
                total[(scope, 'pairs')] += d
                total[(scope, 'same')] += same
                total[(scope, 'every')] += every
                total[(scope, 'exact')] += exact
                total[(scope, 'files')] += files
    print('  Pooled over the task-disjoint sets (Lite and Verified outside full Lite)')
    for scope in ('all', 'lite', 'non_lite', 'deepseek', 'qwen', 'glm', 'm=0', 'm=10', 'm=20'):
        d = total[(scope, 'pairs')]
        print(f'    {scope:9s} pairs {d} same G {total[(scope, "same")]} ({100 * total[(scope, "same")] / d:.1f}%) all G {total[(scope, "every")]} '
              f'exactly G {total[(scope, "exact")]} same files {total[(scope, "files")]}')


def tab_candidate_composition():
    print('Table tab-candidate-composition: Unnamed patches that edit an oracle-excluded function, and the mixed-minus-same-file interaction')
    comp = collections.defaultdict(dict)
    for r in read('candidate/composition.csv'):
        comp[(r['llm'], r['view'], int(r['m']))][r['instance_id']] = r['file_stratum']
    names = {'lite': 'Lite181', 'verified': 'Verified274', 'non_lite': 'Verified_nonoverlap222'}
    for llm, view, m in GRID:
        if m == 0:
            continue
        usable = [u for u, _ in pairs(llm, view, m).values() if u is not None and u['distractor_touch'] != '']
        nonempty = [u for u in usable if u['nonempty_patch'] == '1']
        touched = sum(u['distractor_touch'] == '1' for u in usable)
        print(f'  {label(llm, view, m):32s} touch {touched}/{len(usable)} ({100 * touched / len(usable):.1f}%) and '
              f'{touched}/{len(nonempty)} ({100 * touched / len(nonempty):.1f}%)')
    print('  Mixed-minus-same-file interaction for the settings with recorded candidate files')
    for llm, view, m in VIEWS[:5]:
        p = pairs(llm, view, m)
        usable = [u for u, _ in p.values() if u is not None and u['distractor_touch'] != '']
        nonempty = [u for u in usable if u['nonempty_patch'] == '1']
        touched = sum(u['distractor_touch'] == '1' for u in usable)
        strata = comp[(llm, names[view], m)]
        d = {s: [int(outcome(k)) - int(outcome(u)) for i, (u, k) in p.items()
                 if strata.get(i) == s and outcome(u) is not None and outcome(k) is not None] for s in ('all_same_file', 'mixed_files')}
        import numpy as np
        rng = np.random.default_rng(20261024)

        def draws(values):
            v = np.asarray(values, dtype=float)
            uniq, cnt = np.unique(v, return_counts=True)
            return rng.multinomial(len(v), cnt / cnt.sum(), size=10000) @ uniq / len(v)
        diff = draws(d['mixed_files']) - draws(d['all_same_file'])
        lo, hi = np.quantile(diff, [.025, .975])
        effect = sum(d['mixed_files']) / len(d['mixed_files']) - sum(d['all_same_file']) / len(d['all_same_file'])
        print(f'  {label(llm, view, m):32s} touch {touched}/{len(usable)} and {touched}/{len(nonempty)}, '
              f'interaction {100 * effect:+.1f} [{100 * lo:.1f},{100 * hi:.1f}]')


def tab_issue_strata():
    print('Table tab-issue-strata: identity effect by whether the issue names the developer-modified functions')
    t = tasks()
    for llm, view, m in VIEWS[:5]:
        p = pairs(llm, view, m)
        out = []
        for level in ('full', 'none'):
            sub = {i: v for i, v in p.items() if t[i]['issue_names_target'] == level}
            d = [int(outcome(k)) - int(outcome(u)) for u, k in sub.values() if outcome(u) is not None and outcome(k) is not None]
            ci = bootstrap_ci_multinomial(d)
            out.append(f'{level}: pairs {len(d)} {100 * sum(d) / len(d):+.1f} [{100 * ci[0]:.1f},{100 * ci[1]:.1f}]')
        print(f'  {label(llm, view, m):32s} ' + '; '.join(out))
    lite = task_sets()['lite']
    counts = collections.Counter(t[i]['issue_names_target'] for i in lite)
    ver = collections.Counter(t[i]['issue_names_target'] for i in task_sets()['verified'])
    print(f'  Lite strata {dict(counts)}; Verified strata {dict(ver)}')


def tab_native_candidates():
    print('Tables tab-native-coverage (A/B) and tab-native-naming (B/C)')
    for split, llm, name in (('Lite', 'deepseek', 'native/deepseek_responses.csv'), ('Lite', 'qwen', 'native/responses.csv'),
                             ('Verified', 'deepseek', 'native/verified_deepseek_responses.csv'), ('Verified', 'qwen', 'native/verified_responses.csv')):
        print(f' {LLM_NAMES[llm]}, filtered {split}')
        _native_candidates(read(name))


def _native_candidates(rows):
    by = collections.defaultdict(dict)
    cover = {}
    for r in rows:
        by[r['condition']][r['instance_id']] = boolean(r['resolved'])
        cover[r['instance_id']] = r['coverage']
    print('  coverage: ' + ', '.join(f'{k} {v}' for k, v in sorted(collections.Counter(cover.values()).items())))
    for c in 'ABC':
        s = sum(bool(v) for v in by[c].values())
        print(f'  {c}: success {s}, unsuccessful {len(by[c]) - s}, {100 * s / len(by[c]):.1f}%')
    groups = {'Missing G': [i for i, c in cover.items() if c != 'covered'], 'All': list(cover),
              'Covered G': [i for i, c in cover.items() if c == 'covered'], 'Complete miss': [i for i, c in cover.items() if c == 'all_miss'],
              'Partial miss': [i for i, c in cover.items() if c == 'partial_miss']}
    for c in 'AB':
        print(f'  {c} resolved on tasks with missing G: {sum(bool(by[c][i]) for i in groups["Missing G"])}')
    for a, b, g in (('A', 'B', 'Missing G'), ('B', 'C', 'All'), ('B', 'C', 'Covered G'), ('B', 'C', 'Missing G'),
                    ('A', 'B', 'Complete miss'), ('A', 'B', 'Partial miss')):
        ids = groups[g]
        r = paired({i: by[a][i] for i in ids}, {i: by[b][i] for i in ids})
        print(f'  {a}/{b} {g}: pairs {r["pairs"]} second only {r["b_only"]} first only {r["a_only"]} '
              f'{r["diff_pp"]:+.1f} {fmt_ci(r["ci_pp"])} p={r["p"]:.3f}')
    print('  final patches touching G: ' + ', '.join(f'{c} {sum(r["final_gt_any"] == "true" for r in rows if r["condition"] == c)}' for c in 'ABC'))


def _context(name):
    """Map condition to task id to resolved and to target edit, for a file in data/context/."""
    res, edit = collections.defaultdict(dict), collections.defaultdict(dict)
    for r in read('context/' + name):
        c = r.get('m') or r.get('level') or r['condition']
        c = c[1:] if c.startswith('m') and c[1:].isdigit() else c
        res[c][r['instance_id']] = boolean(r['resolved'])
        edit[c][r['instance_id']] = boolean(r.get('touch_g') or r.get('final_gt_any'))
    return res, edit


def _views():
    """The two filtered task sets and all 413 distinct tasks, where a task in both sets counts once."""
    sets = task_sets()
    views = [(sets[key], title) for key, title in SPLITS]
    return views + [(sorted(set(sets[SPLITS[0][0]]) | set(sets[SPLITS[1][0]])), 'All distinct 413')]


def _context_many(*names):
    res, edit = collections.defaultdict(dict), collections.defaultdict(dict)
    for name in names:
        r, e = _context(name)
        for c in r:
            res[c].update(r[c])
            edit[c].update(e[c])
    return res, edit


def _context_table(name, conds, base):
    res, edit = _context_many(*name) if isinstance(name, tuple) else _context(name)
    for ids, title in _views():
        print(f'  {title}')
        for c in conds:
            line = (f'    {c:22s} edits G {sum(bool(edit[c].get(i)) for i in ids):3d} '
                    f'resolved {sum(bool(res[c].get(i)) for i in ids):3d}')
            if c != base:
                r = paired({i: res[base].get(i) for i in ids}, {i: res[c].get(i) for i in ids})
                line += f' | vs {base}: pairs {r["pairs"]} {c} only {r["b_only"]} {base} only {r["a_only"]} {r["diff_pp"]:+.1f} p={r["p"]:.3f}'
            print(line)
    return res


def tab_union():
    print('Table tab-union: Qwen with native candidates (A), oracle-completed candidates (B), and merged localizers (D)')
    cov = collections.defaultdict(collections.Counter)
    for r in read('context/union_coverage_qwen.csv'):
        for k in ('agentless', 'kg', 'bm25', 'union'):
            cov[(r['task_set'], k)][r['coverage_' + k]] += 1
    for ts in ('lite181', 'verified274'):
        print(f'  coverage {ts}: ' + '; '.join(f'{k} {dict(cov[(ts, k)])}' for k in ('agentless', 'kg', 'bm25', 'union')))
    _context_table('union_qwen.csv', ('A', 'B', 'C', 'D'), 'A')
    res, _ = _context('union_qwen.csv')
    for ids, title in _views():
        r = paired({i: res['B'].get(i) for i in ids}, {i: res['D'].get(i) for i in ids})
        print(f'  {title} D vs B: pairs {r["pairs"]} D only {r["b_only"]} B only {r["a_only"]} {r["diff_pp"]:+.1f} p={r["p"]:.3f}')


def tab_ladder():
    print('Table tab-ladder: targets plus the first m oracle-excluded functions, Unnamed, 8,192-token output limit')
    for llm in ('deepseek', 'qwen'):
        print(f' {LLM_NAMES[llm]} (m=50 from ladder50_{llm}.csv)')
        res = _context_table((f'ladder_{llm}.csv', f'ladder50_{llm}.csv'), ('50', '20', '15', '10', '5', '0'), '20')
        print('  tab-added-functions: against the targets alone')
        _context_table((f'ladder_{llm}.csv', f'ladder50_{llm}.csv'), ('0', '20', '50'), '0')
        for ids, title in _views():
            solved = {c: {i for i in ids if res[c].get(i)} for c in ('0', '20')}
            print(f'  {title}: resolved at m=20 and at m=0 {len(solved["20"] & solved["0"])} of {len(solved["20"])}')
    both = {llm: _context_many(f'ladder_{llm}.csv', f'ladder50_{llm}.csv')[0] for llm in ('deepseek', 'qwen')}
    ids = _views()[2][0]
    def prefer(llm, i):
        r0, r20 = bool(both[llm]['0'].get(i)), bool(both[llm]['20'].get(i))
        return 'targets alone' if r0 and not r20 else 'twenty' if r20 and not r0 else None
    for side in ('targets alone', 'twenty'):
        shared = [i for i in ids if prefer('deepseek', i) == prefer('qwen', i) == side]
        print(f'  both LLMs resolve only with {side} (m=0 vs m=20): {len(shared)} {shared}')
    print(' Qwen, oracle-excluded functions compressed to the length of five (rows of tab-ladder), against m=20 and m=50')
    names = ('compress_qwen.csv', 'compress50_qwen.csv', 'ladder50_qwen.csv')
    _context_table(names, ('20', 'longcodezip', 'llmlingua2', 'longcodezip_50', 'llmlingua2_50'), '20')
    _context_table(names, ('50', 'longcodezip_50', 'llmlingua2_50'), '50')
    print(' DeepSeek, the same compressed prompts (rows of tab-ladder), against m=20 and m=50')
    names = ('compress_deepseek.csv', 'ladder_deepseek.csv', 'ladder50_deepseek.csv')
    _context_table(names, ('20', 'longcodezip_20', 'llmlingua2_20'), '20')
    _context_table(names, ('50', 'longcodezip_50', 'llmlingua2_50'), '50')
    print(' GLM, all context variants from context_glm.csv (m=0, 10, 20 are the Unnamed rows of data/candidate)')
    res = _context_table('context_glm.csv', ('50', '20', '15', '10', '5', '0'), '20')
    print('  tab-added-functions: against the targets alone')
    _context_table('context_glm.csv', ('0', '20', '50'), '0')
    for ids, title in _views():
        solved = {c: {i for i in ids if res[c].get(i)} for c in ('0', '20')}
        print(f'  {title}: resolved at m=20 and at m=0 {len(solved["20"] & solved["0"])} of {len(solved["20"])}')
    _context_table('context_glm.csv', ('20', 'longcodezip_20', 'llmlingua2_20', 'longcodezip_50', 'llmlingua2_50'), '20')
    _context_table('context_glm.csv', ('50', 'longcodezip_50', 'llmlingua2_50'), '50')
    rows = read('context/compress_qwen.csv') + read('context/compress50_qwen.csv') + read('context/ladder50_qwen.csv')
    for c in ('m0', 'm5', 'm20', 'm50', 'longcodezip', 'llmlingua2', 'longcodezip_50', 'llmlingua2_50'):
        for ids, title in _views():
            ids = set(ids)
            toks = [int(r['prompt_tokens']) for r in rows if r['condition'] == c and r['instance_id'] in ids and r['prompt_tokens']]
            print(f'  {title} {c}: median prompt tokens {statistics.median(toks):.0f}')


def tab_order():
    print('Table tab-order: targets in their original slots, first, or last, with twenty oracle-excluded functions')
    for llm in ('deepseek', 'qwen'):
        print(f' {LLM_NAMES[llm]}')
        _context_table(f'order_{llm}.csv', ('original_m20', 'targets_first', 'targets_last'), 'original_m20')
    print(' GLM')
    _context_table('context_glm.csv', ('20', 'targets_first', 'targets_last'), '20')


def tab_pilot(n=100, samples=2000, threshold=3.0, seed=20261024):
    print(f'Takeaways: {samples} random samples of {n} of the 413 distinct tasks, share of samples in which the list '
          f'lowers the resolution rate against the targets alone by at least {threshold:g} percentage points')
    import random
    files = {'deepseek': ('ladder_deepseek.csv', 'ladder50_deepseek.csv'), 'qwen': ('ladder_qwen.csv', 'ladder50_qwen.csv'),
             'glm': ('context_glm.csv',)}
    ids = _views()[2][0]
    for m in ('20', '50'):
        line = []
        for llm in ('deepseek', 'qwen', 'glm'):
            res = _context_many(*files[llm])[0]
            rng = random.Random(seed)
            hits = 0
            for _ in range(samples):
                s = rng.sample(ids, n)
                diff = 100 * sum(bool(res[m].get(i)) - bool(res['0'].get(i)) for i in s) / n
                hits += diff <= -threshold
            line.append(f'{LLM_NAMES[llm]} {100 * hits / samples:.0f}%')
        print(f'  m=0 -> m={m}: ' + ', '.join(line))


def tab_context_extra():
    print('Not tabulated in the paper: pruning to five functions without protecting the targets, and random subsets')
    for llm in ('deepseek', 'qwen'):
        print(f' {LLM_NAMES[llm]} pruning')
        _context_table(f'prune_{llm}.csv', ('original_m20', 'bm25_top5', 'llm_select5'), 'original_m20')
    res, _ = _context('random_subsets_qwen.csv')
    ids = task_sets()['lite']
    print(' Qwen random subsets of five oracle-excluded functions, Lite 181')
    for c in sorted(res):
        if c == 'original_m20':
            continue
        r = paired({i: res['original_m20'].get(i) for i in ids}, {i: res[c].get(i) for i in ids})
        print(f'  {c}: resolved {sum(bool(res[c].get(i)) for i in ids)} vs m=20 {r["b_only"]}/{r["a_only"]} p={r["p"]:.3f}')


def tab_agent():
    print('Table tab-agent-outcomes')
    runs = read('agent/runs.csv')
    for llm in ('qwen', 'glm', 'deepseek'):
        by = {c: {r['instance_id']: r for r in runs if r['llm'] == llm and r['condition'] == c} for c in ('unmarked', 'marked')}
        for c, rs in by.items():
            vals = list(rs.values())
            steps = [int(r['first_target_file_step']) for r in vals if r['first_target_file_step'] not in ('', 'None')]
            print(f'  {LLM_NAMES[llm]} {c}: resolved {sum(boolean(r["resolved"]) for r in vals)}, '
                  f'diff submitted {sum(r["submission_kind"] == "diff" for r in vals)}, names a G file {len(steps)}, '
                  f'first G step {statistics.median(steps):g}, LLM calls {statistics.median(int(r["n_calls"]) for r in vals):g}, '
                  f'step limit without submission {sum(r["exit_status"] == "LimitsExceeded" and r["submission_kind"] != "diff" for r in vals)}')
        def value(r, field):
            if field == 'working_tree':
                return boolean(r['worktree_resolved'] or r['resolved'])
            return boolean(r[field])
        for field in ('resolved', 'working_tree', 'touch_g'):
            a = {i: value(r, field) for i, r in by['unmarked'].items()}
            b = {i: value(r, field) for i, r in by['marked'].items()}
            r = paired(a, b)
            print(f'    {field}: pairs {r["pairs"]} Named-only {r["b_only"]} Unnamed-only {r["a_only"]} {r["diff_pp"]:+.1f} '
                  f'{fmt_ci(r["ci_pp"])} p={r["p"]:.3f}')
        only = [i for i, r in by['marked'].items() if boolean(r['resolved']) and not boolean(by['unmarked'][i]['resolved'])]
        limit = sum(by['unmarked'][i]['exit_status'] == 'LimitsExceeded' for i in only)
        print(f'    marked-only successes {len(only)}, of which the unmarked run hit the step limit {limit}')


def final_predictions(path='system/final_predictions.csv'):
    out = collections.defaultdict(dict)
    for r in read(path):
        out[(r['system'], r['config'])][r['instance_id']] = r
    return out


def _oracle_main(fp, systems):
    sets = task_sets()
    for view, name in SPLITS:
        ids = sets[view]
        print(f'  {name}')
        ps = []
        lines = []
        for s in systems:
            line = []
            for cfg in ('baseline', 'oracle'):
                rows = [fp[(s, cfg)][i] for i in ids]
                res = sum(bool(boolean(r['resolved'])) for r in rows)
                comp = sum(bool(boolean(r['completed'])) for r in rows)
                line.append(f'{cfg} resolved {res} ({100 * res / len(ids):.1f}), completed {comp} ({100 * comp / len(ids):.1f}), '
                            f'pass among completed {100 * res / comp:.1f}')
            r = paired({i: bool(boolean(fp[(s, 'baseline')][i]['resolved'])) for i in ids},
                       {i: bool(boolean(fp[(s, 'oracle')][i]['resolved'])) for i in ids})
            ps.append(r['p'])
            hit = [i for i in ids if fp[(s, 'baseline')][i]['oracle_rank'] and float(fp[(s, 'baseline')][i]['oracle_rank']) < 9999]
            b = sum(bool(boolean(fp[(s, 'baseline')][i]['resolved'])) for i in hit)
            o = sum(bool(boolean(fp[(s, 'oracle')][i]['resolved'])) for i in hit)
            h = paired({i: bool(boolean(fp[(s, 'baseline')][i]['resolved'])) for i in hit},
                       {i: bool(boolean(fp[(s, 'oracle')][i]['resolved'])) for i in hit})
            lines.append((s, line, r, f'    span hit {len(hit)}: baseline {b} ({100 * b / len(hit):.1f}), oracle {o} ({100 * o / len(hit):.1f}), '
                                      f'oracle only {h["b_only"]}, baseline only {h["a_only"]}, p={h["p"]:.3f}'))
        for (s, line, r, hit), a in zip(lines, holm(ps)):
            print(f'    {s}: ' + '; '.join(line))
            print(f'    oracle only {r["b_only"]}, baseline only {r["a_only"]}, {r["diff_pp"]:+.1f} pp, p={r["p"]:.2g}, Holm over the systems {a:.2g}')
            print(hit)


SINGLE_RUN_FILES = {'qwen': ('system/single_run/final_t0.csv', 'system/single_run/evidence_t0.csv'),
                    'deepseek': ('system/single_run/deepseek_final_t0.csv', 'system/single_run/deepseek_evidence_t0.csv')}


def _single_run(llm='qwen'):
    """One temperature-0 patch per task and setting: the 2 pipelines and mini-SWE-agent with one LLM."""
    out = collections.defaultdict(dict)
    for r in read(SINGLE_RUN_FILES[llm][0]):
        out[(r['system'], r['config'])][r['instance_id']] = (bool(boolean(r['has_patch'])), bool(boolean(r['resolved'])))
    for r in read('agent/runs.csv'):
        if r['llm'] == llm:
            cfg = {'unmarked': 'baseline', 'marked': 'oracle'}[r['condition']]
            out[('mini-SWE-agent', cfg)][r['instance_id']] = (r['submission_kind'] == 'diff', bool(boolean(r['resolved'])))
    return out


def tab_oracle_main():
    for llm in ('qwen', 'deepseek'):
        _tab_oracle_main(llm)


def _tab_oracle_main(llm):
    print(f'Tables tab-oracle-main and tab-baseline-span: one temperature-0 patch per task and setting with {LLM_NAMES[llm]}')
    run = _single_run(llm)
    agent = {r['instance_id']: r for r in read('agent/runs.csv') if r['llm'] == llm and r['condition'] == 'unmarked'}
    second = collections.defaultdict(dict)
    if llm == 'qwen':
        fp = final_predictions()
        rank = {s: {i: r['oracle_rank'] for i, r in fp[(s, 'baseline')].items()} for s in ('Agentless', 'KGCompass')}
        for r in read('system/single_run/second_run_oracle.csv'):
            second[r['system']][r['instance_id']] = bool(boolean(r['resolved']))
    else:
        rank = collections.defaultdict(dict)
        for r in read(SINGLE_RUN_FILES[llm][0]):
            if r['config'] == 'baseline':
                rank[r['system']][r['instance_id']] = r['baseline_oracle_rank']
    for ids, name in _views():
        print(f'  {name}')
        results = []
        for s in ('Agentless', 'KGCompass', 'mini-SWE-agent'):
            line = []
            for cfg in ('baseline', 'oracle'):
                vals = [run[(s, cfg)].get(i, (False, False)) for i in ids]
                res, sub = sum(v[1] for v in vals), sum(v[0] for v in vals)
                line.append(f'{cfg} resolved {res} ({100 * res / len(ids):.1f}), patch submitted {sub} ({100 * sub / len(ids):.1f}), '
                            f'resolved among submitted {100 * res / sub:.1f}')
            base = {i: run[(s, 'baseline')].get(i, (False, False))[1] for i in ids}
            orac = {i: run[(s, 'oracle')].get(i, (False, False))[1] for i in ids}
            if s == 'mini-SWE-agent':
                hit = [i for i in ids if agent[i]['first_target_file_step'] not in ('', 'None')]
            else:
                hit = [i for i in ids if rank[s][i] and float(rank[s][i]) < 9999]
            results.append((s, line, paired(base, orac), hit, base, orac))
        for (s, line, r, hit, base, orac), a in zip(results, holm([x[2]['p'] for x in results])):
            print(f'    {s}: ' + '; '.join(line))
            print(f'    oracle only {r["b_only"]}, baseline only {r["a_only"]}, {r["diff_pp"]:+.1f} pp, p={r["p"]:.2g}, Holm over the systems {a:.2g}')
            b, o = sum(base[i] for i in hit), sum(orac[i] for i in hit)
            print(f'    Baseline run reaches the developer-changed code on {len(hit)}: baseline {b} ({100 * b / len(hit):.1f}), '
                  f'oracle {o} ({100 * o / len(hit):.1f})')
            hit_set = set(hit)
            miss = [i for i in ids if i not in hit_set]
            b, o = sum(base[i] for i in miss), sum(orac[i] for i in miss)
            print(f'    Baseline run does not reach it on {len(miss)}: baseline {b}, oracle {o}')
            if s in second:
                again = sum(second[s].get(i, False) for i in ids)
                print(f'    second temperature-0 Oracle run resolves {again} (first run {sum(orac.values())}, gain over baseline {sum(orac.values()) - sum(base.values())})')


def tab_evidence_single():
    for llm in ('qwen', 'deepseek'):
        _tab_evidence_single(llm)


def _tab_evidence_single(llm):
    print(f'Table tab-evidence-transfer: one temperature-0 patch per condition with {LLM_NAMES[llm]}, Agentless interface with KGCompass graph evidence')
    run, sets = _single_run(llm), task_sets()
    ev = collections.defaultdict(dict)
    for r in read(SINGLE_RUN_FILES[llm][1]):
        ev[r['condition']][r['instance_id']] = bool(boolean(r['resolved']))
    for view, name in SPLITS:
        ids = [i for i in sets[view] if i in ev['added_kgcompass']]
        cond = {'native': {i: run[('Agentless', 'oracle')][i][1] for i in ids}}
        cond.update({c: {i: ev[c + '_kgcompass'][i] for i in ids} for c in ('added', 'filler', 'wrong')})
        print(f'  {name}: tasks {len(ids)}; ' + ', '.join(f'{c} {sum(v.values())} ({100 * sum(v.values()) / len(ids):.1f})' for c, v in cond.items()))
        tests = [(c, paired(cond[c], cond['added'])) for c in ('filler', 'wrong')]
        for (c, r), a in zip(tests, holm([r['p'] for _, r in tests])):
            print(f'    added vs {c}: added only {r["b_only"]}, {c} only {r["a_only"]}, p={r["p"]:.2g}, Holm over the 2 controls {a:.2g}')
        r = paired(cond['native'], cond['added'])
        print(f'    added vs native: added only {r["b_only"]}, native only {r["a_only"]}, p={r["p"]:.2g}')


def tab_earlier_final():
    print('Multi-sample final predictions of Agentless, KGCompass, and ExpeRepair with Qwen3-Coder (not reported in the paper)')
    _oracle_main(final_predictions(), SYSTEMS)
    print('ExpeRepair under the format-tolerant extraction (data/system/experepair_tolerant, not tabulated in the paper)')
    _oracle_main(final_predictions('system/experepair_tolerant/final_predictions.csv'), ('ExpeRepair',))


def tab_samples():
    print('10-sample Oracle pools of the multi-sample runs (not reported in the paper)')
    sets = task_sets()
    fp = final_predictions()
    for view, name in SPLITS:
        ids = sets[view]
        print(f'  {name}')
        for s in SYSTEMS:
            full = frequencies(ORACLE_POOLS[s])
            f = {i: full.get(i, 0) for i in ids}
            bins = [sum(v == 0 for v in f.values()), sum(1 <= v <= 4 for v in f.values()), sum(5 <= v <= 9 for v in f.values()), sum(v == 10 for v in f.values())]
            final = {i: bool(boolean(fp[(s, 'oracle')][i]['resolved'])) for i in ids}
            missed = sum(1 for i, v in f.items() if v > 0 and not final[i])
            low = [i for i, v in f.items() if 1 <= v <= 4]
            print(f'    {s}: expected1 {expected(f, 1):.1f}, expected5 {expected(f, 5):.1f}, solved10 {sum(v > 0 for v in f.values())} '
                  f'({100 * sum(v > 0 for v in f.values()) / len(ids):.1f}); bins 0/1-4/5-9/10 {bins}; final {sum(final.values())}, '
                  f'pool success but final failure {missed}, final success on 1-4 tasks {sum(final[i] for i in low)} of {len(low)}')
        union = {}
        for cfg in ('baseline', 'oracle'):
            union[cfg] = {i for i in ids if any(boolean(fp[(s, cfg)][i]['resolved']) for s in SYSTEMS)}
        union['pool'] = {i for i in ids if any(frequencies(ORACLE_POOLS[s]).get(i, 0) > 0 for s in SYSTEMS)}
        print(f'    any system: baseline finals {len(union["baseline"])}, oracle finals {len(union["oracle"])}, oracle pools {len(union["pool"])} '
              f'({100 * len(union["pool"]) / len(ids):.1f}), no pool success {len(ids) - len(union["pool"])}')
        for cfg, key in (('baseline finals', 'baseline'), ('oracle finals', 'oracle'), ('oracle pools', 'pool')):
            solved = {}
            for s in SYSTEMS:
                if key == 'pool':
                    f = frequencies(ORACLE_POOLS[s])
                    solved[s] = {i for i in ids if f.get(i, 0) > 0}
                else:
                    solved[s] = {i for i in ids if boolean(fp[(s, key)][i]['resolved'])}
            a, k, e = (solved[s] for s in SYSTEMS)
            regions = {'A': a - k - e, 'K': k - a - e, 'E': e - a - k, 'AK': (a & k) - e, 'AE': (a & e) - k, 'KE': (k & e) - a, 'AKE': a & k & e}
            print(f'      {cfg}: ' + ', '.join(f'{n} {len(v)}' for n, v in regions.items()) + f'; totals A {len(a)} K {len(k)} E {len(e)}')


EVIDENCE = {'Agentless': (('KGCompass', 'Agentless-agentless-kg', 'Agentless-agentless-kg'),
                          ('ExpeRepair', 'Agentless-agentless-expe', 'Agentless-agentless-expe'),
                          ('UnionContext', 'Agentless-unionprompt', 'Agentless-agentless-union')),
            'ExpeRepair': (('KGCompass', 'ExpeRepair-experepair-kg', 'ExpeRepair-experepair-kg'),
                           ('Agentless', 'ExpeRepair-experepair-agentless', 'ExpeRepair-experepair-agentless'),
                           ('UnionContext', 'ExpeRepair-unionprompt', 'ExpeRepair-experepair-union'))}


def _evidence(interface, folder, pool_folder=None):
    sets = task_sets()
    native_all = frequencies(ORACLE_POOLS[interface], pool_folder or folder)
    pools = {s: frequencies(ORACLE_POOLS[s]) for s in SYSTEMS}
    for view, name in SPLITS:
        split = sets[view]
        print(f'  {name}')
        rows = []
        for source, added_name, control_name in EVIDENCE[interface]:
            added = frequencies(added_name, folder)
            ids = [i for i in split if i in added]
            entry = {'source': source, 'ids': ids, 'added': added}
            for kind, suffix in (('filler', 'exact-filler'), ('wrong', 'irrelevant-hn')):
                ctrl = frequencies(f'{control_name}-{suffix}', folder)
                wins = sum(added[i] > 0 and ctrl[i] == 0 for i in ids)
                losses = sum(added[i] == 0 and ctrl[i] > 0 for i in ids)
                entry[kind] = (sum(ctrl[i] > 0 for i in ids), wins, losses, mcnemar(wins, losses))
            rows.append(entry)
        adj = {kind: holm([e[kind][3] for e in rows]) for kind in ('filler', 'wrong')}
        for n, e in enumerate(rows):
            ids, added = e['ids'], e['added']
            solved = sum(added[i] > 0 for i in ids)
            native = sum(native_all.get(i, 0) > 0 for i in ids)
            nw = sum(added[i] > 0 and native_all.get(i, 0) == 0 for i in ids)
            nl = sum(added[i] == 0 and native_all.get(i, 0) > 0 for i in ids)
            text = f'    {e["source"]:12s} tasks {len(ids)}: added {solved} ({100 * solved / len(ids):.1f}), native pool {native} ({100 * native / len(ids):.1f}) [gains {nw}, losses {nl}, p={mcnemar(nw, nl):.2g}]'
            for kind in ('filler', 'wrong'):
                c, w, l, p = e[kind]
                text += f'; {kind} {c} ({100 * c / len(ids):.1f}), added only {w}, {kind} only {l}, p={p:.2g}, Holm {adj[kind][n]:.2g}'
            print(text)
        union = {i for i in split if any(pools[s].get(i, 0) > 0 for s in SYSTEMS)}
        reached = set()
        for e in rows:
            ids, added = e['ids'], e['added']
            wins = [i for i in ids if added[i] > 0 and native_all.get(i, 0) == 0]
            frontier = [i for i in wins if i not in union]
            reached |= set(frontier)
            print(f'    reach, {e["source"]}: gains {len(wins)}, of which another native pool resolves {len(wins) - len(frontier)}, '
                  f'no native pool resolves {len(frontier)}')
        print(f'    tasks with no success in the 3 native Oracle pools: {len(split) - len(union)}; resolved by at least one added-evidence condition: {len(reached)}')


def tab_evidence():
    print('Solved@10 with added evidence, its controls, and the native Oracle pool (multi-sample runs, not reported in the paper)')
    print('Each condition is counted on the tasks for which the source evidence exists. Holm adjustment runs over the 3 sources of one interface, control, and task set.')
    print('Agentless as the receiving interface')
    _evidence('Agentless', 'system/sample_frequencies')
    print('ExpeRepair as the receiving interface, original extraction (not tabulated in the paper)')
    _evidence('ExpeRepair', 'system/sample_frequencies')
    print('ExpeRepair as the receiving interface, format-tolerant extraction (not tabulated in the paper)')
    _evidence('ExpeRepair', 'system/experepair_tolerant/sample_frequencies')
    print('Output formats of the ExpeRepair-interface samples (expe, sr, both, neither, empty; applicable under each extraction)')
    for r in read('system/experepair_tolerant/format_table.csv'):
        print(f'    {r["set"]:38s} {r["expe"]}/{r["sr"]}/{r["both"]}/{r["neither"]}/{r["empty"]}  applicable {r["orig_applicable"]} -> {r["tolerant_applicable"]} of {r["samples"]}')


def _pair_line(label, u, k):
    r = paired(u, k)
    return f'  {label}: pairs {r["pairs"]}, known-only {r["b_only"]}, unknown-only {r["a_only"]}, diff {r["diff_pp"]:+.1f} pp, p {r["p"]:.3f}'


def _rows(path, **keys):
    return [r for r in read(path) if all(r[k] == v for k, v in keys.items())]


def tab_robustness():
    print('Robustness checks (not reported in the paper): bounded DeepSeek output (R1), repeated Qwen sampling (R2), and prompt variants (R3)')
    print('R1: DeepSeek Lite, max_tokens 8192, Named minus Unnamed')
    r1 = read('robustness/r1_deepseek_bounded.csv')
    for m in ('10', '20'):
        sub = [r for r in r1 if r['m'] == m]
        u = {r['instance_id']: boolean(r['resolved']) for r in sub if r['condition'] == 'unknown'}
        k = {r['instance_id']: boolean(r['resolved']) for r in sub if r['condition'] == 'known'}
        touch = {c: sum(r['touch_g'] == '1' for r in sub if r['condition'] == c) for c in ('unknown', 'known')}
        length = {c: sum(r['finish_reason'] == 'length' for r in sub if r['condition'] == c) for c in ('unknown', 'known')}
        print(_pair_line(f'm={m}', u, k) + f'; touch G unknown {touch["unknown"]} known {touch["known"]}; length unknown {length["unknown"]} known {length["known"]}')
    print('R2: Qwen, 60 Lite tasks, m=20; repeat 0 is the original temperature-0 response, repeats 1 to 4 sample at temperature 0.2')
    r2 = read('robustness/r2_qwen_repeats.csv')
    ids = sorted({r['instance_id'] for r in r2})
    base = {(r['instance_id'], r['condition']): boolean(r['resolved']) for r in read('candidate/responses.csv')
            if r['llm'] == 'qwen' and r['cohort'] == 'C1' and r['m'] == '20' and r['instance_id'] in ids}
    print(_pair_line('repeat 0', {i: base.get((i, 'unknown')) for i in ids}, {i: base.get((i, 'known')) for i in ids}))
    for rep in sorted({r['repeat'] for r in r2}):
        sub = [r for r in r2 if r['repeat'] == rep]
        u = {r['instance_id']: boolean(r['resolved']) for r in sub if r['condition'] == 'unknown'}
        k = {r['instance_id']: boolean(r['resolved']) for r in sub if r['condition'] == 'known'}
        print(_pair_line(f'repeat {rep}', u, k) + f'; solved unknown {sum(v is True for v in u.values())} known {sum(v is True for v in k.values())}')
    print('R3: Lite 181 tasks, m=20; variants a (location sentence), b (function list), c (neutral sentence) against the existing prompts')
    r3 = read('robustness/r3_variants.csv')
    for llm in ('qwen', 'glm'):
        old = {(r['instance_id'], r['condition']): r for r in read('candidate/responses.csv')
               if r['llm'] == llm and r['cohort'] == 'C1' and r['m'] == '20'}
        tid = sorted({i for i, _ in old})
        print(f'  {LLM_NAMES[llm]} existing prompts: touch G unknown {sum(old[(i, "unknown")]["touch_g"] == "1" for i in tid)} '
              f'known {sum(old[(i, "known")]["touch_g"] == "1" for i in tid)} of {len(tid)}')
        for v in 'abc':
            sub = {r['instance_id']: r for r in r3 if r['llm'] == llm and r['condition'] == v}
            res = {i: boolean(sub[i]['resolved']) for i in tid if i in sub}
            for ref in ('unknown', 'known'):
                rr = {i: boolean(old[(i, ref)]['resolved']) for i in tid}
                print(_pair_line(f'{LLM_NAMES[llm]} variant {v} minus {ref}', rr, res)
                      + (f'; touch G {sum(r["touch_g"] == "1" for r in sub.values())} of {len(sub)}' if ref == 'unknown' else ''))


def tab_statement_overlap():
    print('Table tab-discordant-sets, statement-level overlap of the final patches in known/unknown pairs that differ in outcome and edit the same developer-modified functions')
    rows = read('candidate/statement_overlap.csv')
    views = []
    for r in rows:
        key = (r['llm'], r['view'], int(r['m']))
        if key not in views:
            views.append(key)

    def line(label, sub):
        c = collections.Counter(r['category'] for r in sub)
        win = [r['known_hits_dev' if r['winner'] == 'known' else 'unknown_hits_dev'] for r in sub]
        lose = [r['unknown_hits_dev' if r['winner'] == 'known' else 'known_hits_dev'] for r in sub]
        win, lose = [x for x in win if x], [x for x in lose if x]
        print(f'  {label}: pairs {len(sub)}, same statements {c["same"]}, overlapping {c["overlap"]}, disjoint {c["disjoint"]}, unmapped {c["unmapped"]}; '
              f'winner hits a developer statement {win.count("1")} of {len(win)}, loser {lose.count("1")} of {len(lose)}')
    for key in sorted(views, key=lambda k: VIEWS.index(k) if k in VIEWS else 99):
        line(label(*key), [r for r in rows if (r['llm'], r['view'], int(r['m'])) == key])
    disjoint = [r for r in rows if r['view'] != 'verified']
    line('pooled over the non-overlapping views (Lite and non-Lite)', disjoint)
    same = [r for r in disjoint if r['category'] == 'same']
    print(f'  among {len(same)} pairs with the same statements, the 2 patches are identical in {sum(r["identical_patch"] == "1" for r in same)} pairs; all others differ in the code written there')


def tab_output_tail():
    print('DeepSeek completion reasons (not tabulated in the paper)')
    rows = [r for r in ROWS.values() if r['llm'] == 'deepseek' and r['finish_reason']]
    for reason in ('stop', 'length'):
        sub = [r for r in rows if r['finish_reason'] == reason]
        res = sum(r['resolved'] == '1' for r in sub)
        print(f'  {reason}: responses {len(sub)}, resolved {res}, unresolved {len(sub) - res}, output tokens {sum(int(r["output_tokens"]) for r in sub)}')
    stages = collections.Counter(r['stage'] for r in rows)
    loops = [r for r in rows if r['finish_reason'] == 'length']
    print(f'  stages {dict(stages)}; loops without a testable patch {sum(r["stage"] != "tested" for r in loops)}')


def tab_failure_causes():
    print('Table tab-failure-causes: LLM labels of 257 failed responses')
    labels = collections.Counter(r['label'] for r in read('failure_labels.csv'))
    total = sum(labels.values())
    for k, v in labels.most_common():
        print(f'  {k}: {v} ({100 * v / total:.1f}%)')
    subs = read('failure_sublabels.csv')
    for parent in ('wrong_mechanism', 'incomplete_fix'):
        counts = collections.Counter((r['sublabel'], r['assigned_by']) for r in subs if r['label'] == parent)
        print(f'  sub-labels of {parent} ({sum(counts.values())}):')
        for (k, by), v in counts.most_common():
            print(f'    {k}: {v} ({100 * v / total:.1f}%), assigned by {by}')
    by_labeler = collections.Counter(r['labeler'] for r in read('failure_labels.csv') if r['label'] == 'no_output')
    print(f'  no_output by labeler: {dict(by_labeler)}')
    sets = task_sets()
    lite, verified = set(sets[SPLITS[0][0]]), set(sets[SPLITS[1][0]])
    failed = [r for r in read('candidate/failed_test_counts.csv') if r['m'] == '20' and
              ((r['llm'] == 'deepseek' and r['instance_id'] in lite | verified) or (r['llm'] == 'qwen' and r['instance_id'] in lite))]
    broke = sum(int(r['previously_passing_failed']) > 0 for r in failed)
    print(f'  failed m=20 patches with reports (DeepSeek Lite and Verified, Qwen Lite): {len(failed)}, '
          f'breaking a previously passing test {broke} ({100 * broke / len(failed):.1f}%)')
    print('  Patches that miss G at m=0, by cause (413 distinct tasks)')
    for llm in ('deepseek', 'qwen', 'glm'):
        for cond in ('unknown', 'known'):
            rows = [r for r in read('candidate/responses.csv') if r['llm'] == llm and r['m'] == '0' and r['condition'] == cond]
            miss = [r for r in rows if r['touch_g'] != '1']
            nopatch = sum(r['nonempty_patch'] != '1' for r in miss)
            print(f'    {LLM_NAMES[llm]} {cond}: miss {len(miss)}, no patch {nopatch}, '
                  f'outside only {sum(r["nonempty_patch"] == "1" and r["outside_g"] == "1" and r["touch_g"] == "0" for r in miss)}')


def _all_ids():
    return _views()[2][0]


def all_pairs(llm, m):
    """Map each of the 413 distinct tasks to its (Unnamed, Named) rows."""
    return {**pairs(llm, 'verified', m), **pairs(llm, 'lite', m)}


def _difference(a, b):
    """Count the tasks resolved in only one condition, over the tasks with a score in both."""
    both = [i for i in a if a[i] is not None and b[i] is not None]
    first, second = sum(a[i] and not b[i] for i in both), sum(b[i] and not a[i] for i in both)
    return len(both), first, second, 100 * (second - first) / len(both)


def edit_counts(p):
    """Pairs with a score and mapped edits in both conditions, and how many of their Unnamed and Named patches edit a target or resolve."""
    rows = [(u, k) for u, k in p.values() if outcome(u) is not None and outcome(k) is not None and touch(u) is not None and touch(k) is not None]
    return (len(rows), sum(touch(u) for u, _ in rows), sum(touch(k) for _, k in rows),
            sum(outcome(u) for u, _ in rows), sum(outcome(k) for _, k in rows))


def tab_all_tasks():
    print('The paper tables on SWE-bench Refined, the 413 distinct tasks')
    ids, t = _all_ids(), tasks()
    llms = ('deepseek', 'qwen', 'glm')

    print(' tab-native-coverage (A to B) and tab-native-naming (B to C)')
    for llm, lite, verified in (('deepseek', 'deepseek_responses.csv', 'verified_deepseek_responses.csv'), ('qwen', 'responses.csv', 'verified_responses.csv')):
        rows = {(r['instance_id'], r['condition']): r for name in (verified, lite) for r in read('native/' + name)}
        res = {c: {i: boolean(rows[(i, c)]['resolved']) for i in ids} for c in 'ABC'}
        edits = {c: sum(boolean(rows[(i, c)]['final_gt_any']) is True for i in ids) for c in 'ABC'}
        covered = [i for i in ids if rows[(i, 'A')]['coverage'] == 'covered']
        missing = [i for i in ids if i not in set(covered)]
        print(f'  {LLM_NAMES[llm]}: covers G {len(covered)}; ' + ', '.join(f'{c} edits G {edits[c]} resolved {sum(map(bool, res[c].values()))}' for c in 'ABC'))
        for a, b, group, name in (('A', 'B', missing, 'missing'), ('B', 'C', ids, 'all'), ('B', 'C', covered, 'present'), ('B', 'C', missing, 'missing')):
            n, first, second, diff = _difference({i: res[a][i] for i in group}, {i: res[b][i] for i in group})
            print(f'    {a} to {b}, targets {name}: pairs {n}, resolved {sum(bool(res[a][i]) for i in group)} to {sum(bool(res[b][i]) for i in group)}, {diff:+.1f} pp')

    print(' tab-candidate-composition: Unnamed patches that edit an oracle-excluded function, out of the nonempty patches')
    for llm in llms:
        for m in (10, 20):
            rows = [u for u, _ in all_pairs(llm, m).values() if u is not None and u['distractor_touch'] != '' and u['nonempty_patch'] == '1']
            hit = sum(u['distractor_touch'] == '1' for u in rows)
            print(f'  {LLM_NAMES[llm]} m={m}: {hit}/{len(rows)} ({100 * hit / len(rows):.1f}%)')

    print(' tab-candidate-outcomes and Figure 2 (screened-reference-touch)')
    for llm in llms:
        for m in (0, 10, 20):
            p = all_pairs(llm, m)
            u, k = {i: outcome(v[0]) for i, v in p.items()}, {i: outcome(v[1]) for i, v in p.items()}
            n, first, second, diff = _difference(u, k)
            ref = edit_counts(p)
            print(f'  {LLM_NAMES[llm]} m={m}: Unnamed {sum(map(bool, u.values()))}, Named {sum(map(bool, k.values()))}, Unnamed only {first}, Named only {second}, '
                  f'{diff:+.1f} pp on {n} pairs; edits G {ref[1]} to {ref[2]} of {ref[0]} ({100 * (ref[2] - ref[1]) / ref[0]:+.1f} pp)')

    print(' tab-issue-strata: Named minus Unnamed by whether the issue names the targets')
    for llm in llms:
        for m in (0, 10, 20):
            p, out = all_pairs(llm, m), []
            for level, name in (('full', 'all'), ('none', 'none')):
                sub = {i: v for i, v in p.items() if t[i]['issue_names_target'] == level}
                n, _, _, diff = _difference({i: outcome(v[0]) for i, v in sub.items()}, {i: outcome(v[1]) for i, v in sub.items()})
                out.append(f'issue names {name}: pairs {n} {diff:+.1f} pp')
            print(f'  {LLM_NAMES[llm]} m={m}: ' + '; '.join(out))

    print(' tab-discordant-sets: pairs in which only one patch resolves the task')
    overlap = {(r['llm'], int(r['m']), r['instance_id']): r['category'] for r in read('candidate/statement_overlap.csv')}
    total = [0, 0, 0]
    for llm in llms:
        for m in (0, 10, 20):
            c = [0, 0, 0]
            for i, (u, k) in all_pairs(llm, m).items():
                if outcome(u) is None or outcome(k) is None or outcome(u) == outcome(k):
                    continue
                same = bool(k['g_edited']) and k['g_edited'] == u['g_edited']
                c = [c[0] + 1, c[1] + same, c[2] + (same and overlap[(llm, m, i)] == 'same')]
            total = [a + b for a, b in zip(total, c)]
            print(f'  {LLM_NAMES[llm]} m={m}: pairs {c[0]}, same G functions {c[1]}, same statements {c[2]}')
    print(f'  All: pairs {total[0]}, same G functions {total[1]} ({100 * total[1] / total[0]:.1f}%), same statements {total[2]} ({100 * total[2] / total[1]:.1f}%)')

    print(' tab-evidence-transfer: Agentless with oracle locations, on the tasks with evidence')
    for llm in ('deepseek', 'qwen'):
        ev = collections.defaultdict(dict)
        for r in read(SINGLE_RUN_FILES[llm][1]):
            ev[r['condition']][r['instance_id']] = bool(boolean(r['resolved']))
        native = _single_run(llm)[('Agentless', 'oracle')]
        cells = {'no evidence': {i: native[i][1] for i in ev['added_kgcompass']}, 'graph evidence': ev['added_kgcompass'],
                 'filler': ev['filler_kgcompass'], 'other-issue evidence': ev['wrong_kgcompass']}
        n = len(ev['added_kgcompass'])
        print(f'  {LLM_NAMES[llm]}, {n} tasks: ' + ', '.join(f'{k} {sum(v.values())} ({100 * sum(v.values()) / n:.1f}%)' for k, v in cells.items()))

    print(' tab-failure-causes: the codebook labels merged into the causes of the paper')
    merged = {'no_output': 'no usable patch', 'issue_underspecified': 'different reading of the issue', 'misread_issue': 'different reading of the issue',
              'side_effect': 'side effect', 'distracted': 'other', 'other': 'other'}
    causes = collections.Counter()
    for r in read('failure_labels.csv'):
        iid = '__'.join(r['job_id'].split('__')[-4:-2])
        cohort = 'C1' if iid in set(task_sets()['lite']) else 'C3'
        row = ROWS[(r['model'], cohort, iid, int(r['condition'][1:]), r['treatment'])]
        repair = 'wrong or incomplete repair' if row['touch_all_g'] == '1' else 'missed target'
        causes[merged.get(r['label'], repair)] += 1
    print('  ' + ', '.join(f'{k} {v} ({100 * v / sum(causes.values()):.1f}%)' for k, v in causes.most_common()))
    failed = [r for r in read('candidate/failed_test_counts.csv') if r['m'] == '20']
    broke = sum(int(r['previously_passing_failed']) > 0 for r in failed)
    print(f'  failed patches with a test report at m=20: {len(failed)}, of which {broke} ({100 * broke / len(failed):.1f}%) break a previously passing test')


def _annotated_causes():
    """The merged cause of each GPT-6.1 label in the annotated sample, in the label names of the annotation manual."""
    merged = {'no_output': 'no_usable_patch', 'issue_underspecified': 'issue_reading', 'misread_issue': 'issue_reading',
              'side_effect': 'side_effect', 'distracted': 'other', 'other': 'other'}
    out = {}
    for r in read('failure_labels.csv'):
        iid = '__'.join(r['job_id'].split('__')[-4:-2])
        cohort = 'C1' if iid in set(task_sets()['lite']) else 'C3'
        row = ROWS[(r['model'], cohort, iid, int(r['condition'][1:]), r['treatment'])]
        out[r['job_id']] = merged.get(r['label'], 'wrong_or_incomplete_repair' if row['touch_all_g'] == '1' else 'missed_target')
    return out


def _kappa(a, b):
    n = len(a)
    observed = sum(x == y for x, y in zip(a, b)) / n
    ca, cb = collections.Counter(a), collections.Counter(b)
    chance = sum(ca[k] * cb[k] for k in ca) / n ** 2
    return (observed - chance) / (1 - chance)


def draw_annotation_sample():
    """Redraw the stratified sample of the annotation from the 231 GPT-6.1 labels, in the order of the sample ids."""
    sub = {r['job_id']: r['sublabel'] for r in read('failure_sublabels.csv')}
    drawn = {r['stratum']: int(r['drawn']) for r in read('failure_annotation.csv')}
    strata = collections.defaultdict(list)
    for r in read('failure_labels.csv'):
        if r['labeler'] == 'gpt':
            strata[sub.get(r['job_id'], r['label'])].append(r['job_id'])
    rng, sample = random.Random(20261216), []
    for name in sorted(strata):
        jobs = sorted(strata[name])
        rng.shuffle(jobs)
        sample += jobs[:drawn[name]]
    rng.shuffle(sample)
    return sample


def tab_annotation():
    print('Human annotation of the failure causes: 80 of the 231 responses that GPT-6.1 labeled')
    rows, gpt = read('failure_annotation.csv'), _annotated_causes()
    a, b, g = [r['label_A'] for r in rows], [r['label_B'] for r in rows], [gpt[r['job_id']] for r in rows]
    weight = [int(r['stratum_size']) / int(r['drawn']) for r in rows]
    for name, x, y in (('annotator A and annotator B', a, b), ('annotator A and GPT-6.1', a, g), ('annotator B and GPT-6.1', b, g)):
        same = [i == j for i, j in zip(x, y)]
        print(f'  {name}: same label on {sum(same)} of {len(same)}, kappa {_kappa(x, y):.2f}, '
              f'agreement weighted by stratum size {100 * sum(w for w, s in zip(weight, same) if s) / sum(weight):.1f}%')
    print(f'  the seeded draw gives the same sample: {draw_annotation_sample() == [r["job_id"] for r in rows]}')


TABLES = {'all-tasks': tab_all_tasks,
          'candidate-outcomes': tab_candidate_outcomes, 'count-contrasts': tab_count_contrasts, 'identity-effects': tab_identity_effects,
          'loop-counts': tab_loop_counts, 'stage-transitions': tab_stage_transitions, 'reference-success': tab_reference_success,
          'discordant-sets': tab_discordant_sets, 'candidate-composition': tab_candidate_composition, 'issue-strata': tab_issue_strata,
          'native-candidates': tab_native_candidates, 'union': tab_union, 'ladder': tab_ladder, 'order': tab_order, 'pilot': tab_pilot, 'context-extra': tab_context_extra, 'agent': tab_agent, 'oracle-main': tab_oracle_main, 'evidence': tab_evidence_single,
          'earlier-final': tab_earlier_final, 'earlier-samples': tab_samples, 'earlier-evidence': tab_evidence, 'robustness': tab_robustness, 'statement-overlap': tab_statement_overlap, 'output-tail': tab_output_tail, 'failure-causes': tab_failure_causes, 'annotation': tab_annotation}

if __name__ == '__main__':
    for name in sys.argv[1:] or TABLES:
        TABLES[name]()
        print()
