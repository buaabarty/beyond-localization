#!/usr/bin/env python3
"""Draw the data figures of the paper into figures/.

Figure screened-reference-touch plots the Named-minus-Unnamed differences of Table tab-reference-success.
Figure frontier-overlap draws the solved-task overlap of the 3 repair systems on the 181 filtered Lite tasks.
Usage: python analysis/figures.py
"""
import os
import sys
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402
from matplotlib.patches import Circle  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import boolean, outcome, task_sets  # noqa: E402
from reproduce import GRID, LLM_NAMES, ORACLE_POOLS, SYSTEMS, final_predictions, frequencies, pairs  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / 'figures'


def use_body_font():
    """Use Linux Libertine, the body font of the ACM template, when it is installed."""
    extra = os.environ.get('PAPER_FONT_DIR')  # for example the libertine folder of a TeX installation
    for path in font_manager.findSystemFonts() + (font_manager.findSystemFonts(fontpaths=[extra]) if extra else []):
        if 'LinLibertine' in path or 'LinBiolinum' in path:
            font_manager.fontManager.addfont(path)
    if any('Linux Libertine' in f.name for f in font_manager.fontManager.ttflist):
        plt.rcParams.update({'font.family': 'Linux Libertine O', 'mathtext.fontset': 'custom',
                             'mathtext.it': 'Linux Libertine O:italic', 'mathtext.rm': 'Linux Libertine O'})
    plt.rcParams.update({'pdf.fonttype': 42, 'font.size': 10})


def reference_touch():
    rows = []
    for llm, view, m in GRID:
        n = tu = tk = su = sk = 0
        for u, k in pairs(llm, view, m).values():
            if outcome(u) is None or outcome(k) is None or u['touch_g'] == '' or k['touch_g'] == '':
                continue
            n += 1
            tu += u['touch_g'] == '1'
            tk += k['touch_g'] == '1'
            su += outcome(u)
            sk += outcome(k)
        rows.append((llm, view, m, 100 * (tk - tu) / n, 100 * (sk - su) / n))
    bio = 'Linux Biolinum O'
    font = {'fontfamily': bio} if any(x.name == bio for x in font_manager.fontManager.ttflist) else {}
    fig, axes = plt.subplots(1, 2, figsize=(5.53, 3.05), sharex=True, sharey=True)
    ypos = {(llm, m): -(4 * i + j) * 0.9 - (0.15 * i) for i, llm in enumerate(('deepseek', 'qwen', 'glm')) for j, m in enumerate((0, 10, 20))}
    for ax, (view, title) in zip(axes, (('lite', 'Lite'), ('verified', 'Verified'))):
        ax.axvline(0, color='black', lw=0.8, zorder=1)
        part = [r for r in rows if r[1] == view]
        for llm, _, m, edit, res in part:
            ax.plot([edit, res], [ypos[(llm, m)]] * 2, color='0.75', lw=0.9, zorder=2)
        ax.scatter([r[3] for r in part], [ypos[(r[0], r[2])] for r in part], marker='o', s=30, color='#173f6b', label='Target-edit rate', zorder=3)
        ax.scatter([r[4] for r in part], [ypos[(r[0], r[2])] for r in part], marker='s', s=24, color='#c4581f', label='Resolution rate', zorder=3)
        ax.set_title(title, fontsize=9.5, fontweight='bold', **font)
        ax.set_xlim(-4, 16)
        ax.set_xticks(range(-4, 17, 4))
        ax.set_yticks([])
        ax.spines[['top', 'right', 'left']].set_visible(False)
        for x in ax.get_xticklabels():
            x.set(fontsize=8, **font)
    left = axes[0].get_yaxis_transform()
    for (llm, m), y in ypos.items():
        axes[0].text(-0.04, y, str(m), transform=left, ha='center', va='center', fontsize=8, **font)
        if m == 10:
            axes[0].text(-0.33, y, LLM_NAMES[llm], transform=left, ha='left', va='center', fontsize=9, **font)
    axes[0].text(-0.33, 1.045, 'LLM', transform=axes[0].transAxes, fontsize=9.5, fontweight='bold', **font)
    axes[0].text(-0.04, 1.045, 'm', transform=axes[0].transAxes, ha='center', fontsize=9.5, fontweight='bold', fontstyle='italic', **font)
    handles, names = axes[0].get_legend_handles_labels()
    fig.legend(handles, names, frameon=False, loc='upper center', ncol=2, bbox_to_anchor=(0.55, 1.02), prop={'size': 9, **({'family': bio} if font else {})})
    fig.text(0.56, 0.01, 'Named minus Unnamed (percentage points)', ha='center', fontsize=9, **font)
    fig.subplots_adjust(left=0.14, right=0.985, top=0.83, bottom=0.15, wspace=0.11)
    fig.savefig(OUT / 'screened-reference-touch.pdf')
    plt.close(fig)


def venn():
    fp = final_predictions()
    lite = set(task_sets()['lite'])
    solved = {'baseline': [{i for i, r in fp[(s, 'baseline')].items() if boolean(r['resolved']) and i in lite} for s in SYSTEMS],
              'oracle': [{i for i, r in fp[(s, 'oracle')].items() if boolean(r['resolved']) and i in lite} for s in SYSTEMS],
              'best_of_k': [{i for i, v in frequencies(ORACLE_POOLS[s]).items() if v > 0 and i in lite} for s in SYSTEMS]}
    colors = ('#1f5a96', '#c4581f', '#3a8a3a')
    centers = ((-0.55, 0.32), (0.55, 0.32), (0.0, -0.62))
    spots = {(1, 0, 0): (-1.05, 0.62), (0, 1, 0): (1.05, 0.62), (0, 0, 1): (0.0, -1.25), (1, 1, 0): (0.0, 0.75),
             (1, 0, 1): (-0.68, -0.38), (0, 1, 1): (0.68, -0.38), (1, 1, 1): (0.0, 0.0)}
    for stem, sets in solved.items():
        fig, ax = plt.subplots(figsize=(2.6, 2.4))
        for (cx, cy), c in zip(centers, colors):
            ax.add_patch(Circle((cx, cy), 1.0, facecolor=c, alpha=0.22, edgecolor=c, lw=1.0))
        for key, (x, yy) in spots.items():
            region = set.intersection(*[sets[i] for i in range(3) if key[i]])
            region -= set().union(*[sets[i] for i in range(3) if not key[i]])
            ax.text(x, yy, str(len(region)), ha='center', va='center', fontsize=10)
        ax.text(-1.25, 1.5, SYSTEMS[0], ha='center', fontsize=10)
        ax.text(1.25, 1.5, SYSTEMS[1], ha='center', fontsize=10)
        ax.text(0.0, -1.85, SYSTEMS[2], ha='center', va='top', fontsize=10)
        ax.set_xlim(-1.8, 1.8)
        ax.set_ylim(-2.05, 1.75)
        ax.set_aspect('equal')
        ax.axis('off')
        fig.savefig(OUT / f'rq3_venn_progression_{stem}.pdf', bbox_inches='tight', pad_inches=0.02)
        plt.close(fig)
        print(f'{stem}: no success on {len(lite) - len(set().union(*sets))} of the {len(lite)} filtered Lite tasks')


if __name__ == '__main__':
    OUT.mkdir(exist_ok=True)
    use_body_font()
    reference_touch()
    venn()
