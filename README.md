# Beyond Localization

Code and data for the paper *Beyond Localization: Context Engineering for Repository-Level Program Repair*.

In program repair with large language models (LLMs), fault localization builds a *repair context*: candidate functions to read, target functions to focus on, and analysis results about the issue.
We study how the sufficiency, precision, and clarity of this context affect repair on **SWE-bench Refined**, 413 repository-level tasks selected from SWE-bench Lite and SWE-bench Verified.

## Main results

**Sufficiency.** With oracle locations, evidence from a code graph helps both LLMs resolve more tasks, and neither control does (411 tasks, Table 9).

| LLM | No evidence | Graph evidence | Filler | Evidence of another issue |
|---|---|---|---|---|
| DeepSeek Flash | 227 (55.2%) | **253 (61.6%)** | 226 (55.0%) | 225 (54.7%) |
| Qwen3-Coder | 176 (42.8%) | **200 (48.7%)** | 163 (39.7%) | 175 (42.6%) |

**Precision.** Resolved tasks when the prompt shows all targets plus 0 or 50 other functions (413 tasks, Tables 4 and 10).

| LLM | 0 functions | 50 functions |
|---|---|---|
| DeepSeek Flash | 247 | 243 |
| Qwen3-Coder | 176 | 157 |
| GLM-4.5-Air | 187 | 155 |

**Clarity.** Naming the targets in the prompt raises target-edit rates by up to 9.3 percentage points and resolution rates by less than 5 (Table 12 and Figure 2).

## Reproduce the tables and figures

Python 3.10 or newer is enough. No GPU, API key, or archive is needed.

```bash
pip install -r requirements.txt
python analysis/reproduce.py              # all tables
python analysis/reproduce.py all-tasks    # main tables on the 413 tasks
python analysis/reproduce.py agent order  # selected tables
python analysis/figures.py                # Figure 2 into figures/
```

| Paper | Argument of `reproduce.py` | Data |
|---|---|---|
| Tables 2 and 11 | `native-candidates` | `data/native/` |
| Table 3 | `union` | `data/context/` |
| Tables 4 and 10 | `ladder` | `data/context/` |
| Table 5 | `candidate-composition` | `data/candidate/` |
| Table 6 | `count-contrasts` | `data/candidate/`, `data/context/` |
| Tables 7 and 8 | `oracle-main` | `data/system/`, `data/agent/` |
| Table 9 | `evidence` | `data/system/single_run/` |
| Table 12 and Figure 2 | `candidate-outcomes`, `reference-success` | `data/candidate/` |
| Table 13 | `issue-strata` | `data/candidate/`, `data/tasks.csv` |
| Table 14 | `agent` | `data/agent/` |
| Table 15 | `order` | `data/context/` |
| Table 16 | `discordant-sets`, `statement-overlap` | `data/candidate/` |
| Table 17 | `failure-causes`, `annotation` | `data/failure_*.csv` |

## Repository layout

| Path | Contents |
|---|---|
| `analysis/` | Scripts that compute the tables, the statistics, and Figure 2 |
| `data/tasks.csv` | Tasks of SWE-bench Refined, marked by `in_screened_lite` and `in_screened_verified` |
| `data/target_functions.csv` | Target functions of each task |
| `data/` | Outcome of every task and condition, described in [data/README.md](data/README.md) |
| `archives/` | Prompts, LLM responses, agent trajectories, patches, and test reports |

## Raw archives

The archives are stored with Git LFS. Run `git lfs pull` after cloning to fetch them.

| Experiment | Files in `archives/` |
|---|---|
| Candidate functions | `candidate_sets`, `candidate_responses`, `candidate_evaluations`, `candidate_named_m0` |
| Native localizer candidates | `native_candidates`, `native_candidates_qwen_verified`, `native_candidates_deepseek` |
| Number, order, and compression of functions | `context_runs`, `context_runs_glm`, `context_compression_deepseek` |
| Agentless and KGCompass | `system_runs_qwen`, `system_runs_deepseek` |
| mini-SWE-agent | `agent_runs`, `agent_runs_deepseek` |
| Failure causes | `failure_labels`, `failure_sublabels`, `failure_annotation` |
| Robustness checks | `robustness_runs` |

The modified Agentless and KGCompass pipelines are on Zenodo at <https://doi.org/10.5281/zenodo.19232375>.

## Settings

| LLM | Version | Serving |
|---|---|---|
| DeepSeek Flash | DeepSeek-V4.1-Flash-1017 | Vendor API, thinking disabled |
| Qwen3-Coder-30B-A3B-Instruct | Revision `b2cff646` | vLLM, BF16 |
| GLM-4.5-Air | BF16 weights | vLLM, thinking disabled |

All main runs use temperature 0.
Patches are evaluated with the official SWE-bench harness at commit `726c5461`, with a 600-second test limit.

## License

The code and data are released under the MIT License.
The candidate code and issue texts come from SWE-bench and its source repositories, which keep their own licenses.
