#!/usr/bin/env python3
"""Draw Figure 2 of the paper into figures/screened-reference-touch.pdf.

It plots the Named-minus-Unnamed change of the target-edit rate and of the resolution rate on SWE-bench Refined.
Usage: python analysis/figures.py
"""
import os
import sys
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import LLM_NAMES  # noqa: E402
from reproduce import all_pairs, edit_counts  # noqa: E402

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
    """Plot, for each LLM and list size, the change of both rates on the pairs with a score and mapped edits in both conditions."""
    rows = []
    for llm in ('deepseek', 'qwen', 'glm'):
        for m in (0, 10, 20):
            n, tu, tk, su, sk = edit_counts(all_pairs(llm, m))
            rows.append((llm, m, 100 * (tk - tu) / n, 100 * (sk - su) / n))
    bio = 'Linux Biolinum O'
    font = {'fontfamily': bio} if any(x.name == bio for x in font_manager.fontManager.ttflist) else {}
    fig, ax = plt.subplots(figsize=(5.53, 2.55))
    ypos = {(r[0], r[1]): -i - 1.15 * (i // 3) for i, r in enumerate(rows)}
    ax.axvline(0, color='black', lw=1.0, zorder=1)
    for llm, m, edit, res in rows:
        ax.plot([edit, res], [ypos[(llm, m)]] * 2, color='0.75', lw=1.2, zorder=2)
    ax.scatter([r[3] for r in rows], [ypos[(r[0], r[1])] for r in rows], marker='s', s=28, color='#c4581f', label='Resolution rate', zorder=4)
    ax.scatter([r[2] for r in rows], [ypos[(r[0], r[1])] for r in rows], marker='o', s=75, facecolor='white', edgecolor='#173f6b', linewidth=1.8,
               label='Target-edit rate', zorder=3)
    ax.set_xlim(-2, 10)
    ax.set_xticks(range(-2, 11, 2))
    ax.set_yticks([])
    ax.spines[['top', 'right', 'left']].set_visible(False)
    for x in ax.get_xticklabels():
        x.set(fontsize=8, **font)
    left = ax.get_yaxis_transform()
    for (llm, m), y in ypos.items():
        ax.text(-0.03, y, str(m), transform=left, ha='center', va='center', fontsize=8, **font)
        if m == 10:
            ax.text(-0.215, y, LLM_NAMES[llm], transform=left, ha='left', va='center', fontsize=9, **font)
    ax.text(-0.215, 1.03, 'LLM', transform=ax.transAxes, fontsize=9.5, fontweight='bold', **font)
    ax.text(-0.03, 1.03, 'm', transform=ax.transAxes, ha='center', fontsize=9.5, fontweight='bold', fontstyle='italic', **font)
    handles, names = ax.get_legend_handles_labels()
    fig.legend(handles[::-1], names[::-1], frameon=False, loc='upper center', ncol=2, bbox_to_anchor=(0.6, 1.02), prop={'size': 9, **({'family': bio} if font else {})})
    ax.set_xlabel('Named minus Unnamed (percentage points)', fontsize=9, **font)
    fig.subplots_adjust(left=0.22, right=0.985, top=0.86, bottom=0.18)
    fig.savefig(OUT / 'screened-reference-touch.pdf', metadata={'CreationDate': None})
    plt.close(fig)


if __name__ == '__main__':
    OUT.mkdir(exist_ok=True)
    use_body_font()
    reference_touch()
