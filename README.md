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

## Reproduce every number in seconds, without a GPU

Python 3.10 or newer is enough. No API key or archive is needed.

```bash
pip install -r requirements.txt
./rq0_setup.sh    # selection of the 413 tasks
./rq1.sh          # RQ1, sufficiency
./rq2.sh          # RQ2, precision
./rq3.sh          # RQ3, clarity, and Figure 2
./discussion.sh   # failure causes and takeaways
git status --short tables   # empty when every number matches
```

Each script computes its results from `data/`, prints them, and writes them to `tables/`.
The `tab-*.tex` files are the tables of the paper, and the `text_*.txt` files hold the numbers in its text.

| Paper | Script | Output in `tables/` | Data |
|---|---|---|---|
| Section 3, task selection | `rq0_setup.sh` | `text_setup.txt` | `data/screening.csv` |
| Table 2 | `rq1.sh` | `tab-native-coverage.tex` | `data/native/` |
| Table 3 | `rq1.sh` | `tab-union.tex` | `data/context/` |
| Table 4 | `rq1.sh` | `tab-added-functions.tex` | `data/candidate/`, `data/context/` |
| Tables 5 and 6 | `rq1.sh` | `tab-candidate-composition.tex`, `tab-count-contrasts.tex` | `data/candidate/`, `data/context/` |
| Tables 7 and 8 | `rq1.sh` | `tab-oracle-main.tex`, `tab-baseline-span.tex` | `data/system/`, `data/agent/` |
| Table 9 | `rq1.sh` | `tab-evidence-transfer.tex` | `data/system/single_run/` |
| Table 10 | `rq2.sh` | `tab-ladder.tex` | `data/context/` |
| Table 11 | `rq3.sh` | `tab-native-naming.tex` | `data/native/` |
| Tables 12 and 13, Figure 2 | `rq3.sh` | `tab-candidate-outcomes.tex`, `tab-issue-strata.tex` | `data/candidate/` |
| Table 14 | `rq3.sh` | `tab-agent-outcomes.tex` | `data/agent/` |
| Table 15 | `rq3.sh` | `tab-order.tex` | `data/context/` |
| Tables 16 and 17 | `discussion.sh` | `tab-discordant-sets.tex`, `tab-failure-causes.tex` | `data/candidate/`, `data/failure_*.csv` |

## Trace the numbers back to the raw outputs

The archives are stored with Git LFS. Run `git lfs pull` after cloning to fetch them.

```bash
python analysis/records.py                        # data/ against the SWE-bench test reports
python rerun/extract.py --released ladder/qwen    # patches and target edits from the LLM responses
python rerun/collect.py ladder/qwen               # the target edits next to those in data/
```

## Rerun the experiments

`pipeline.sh` sends the released prompts to an OpenAI-compatible endpoint, extracts the patches, runs the SWE-bench tests, and prints the totals next to those in `data/`.
The tests need Docker and the SWE-bench harness.

```bash
pip install git+https://github.com/SWE-bench/SWE-bench@726c5461e2ef52d83cf1ea2107870a8bb3328d57
vllm serve Qwen/Qwen3-Coder-30B-A3B-Instruct --dtype bfloat16 --max-model-len 65536
./pipeline.sh ladder/qwen http://localhost:8000/v1
```

| Experiment | LLMs | Paper |
|---|---|---|
| `candidate` | `deepseek`, `qwen`, `glm` | Tables 5, 6, 12, 13, and 16 |
| `ladder` | `deepseek`, `qwen`, `glm` | Tables 4 and 10. The lists of 0, 10, and 20 functions for Qwen and GLM are in `candidate` |
| `compression` | `deepseek`, `qwen`, `glm` | Table 10 |
| `order` | `deepseek`, `qwen`, `glm` | Table 15 |
| `native` | `deepseek`, `qwen` | Tables 2 and 11 |
| `merged_localizers` | `qwen` | Table 3 |
| `agentless` | `deepseek`, `qwen` | Tables 7, 8, and 9 |
| `kgcompass` | `deepseek`, `qwen` | Tables 7 and 8 |

`ladder` and `compression` with 50 functions need `--max-model-len 131072`.
Options such as `--tasks` and `--conditions` select a part of an experiment, for example `--tasks django__django-11039`.

mini-SWE-agent (Tables 7 and 14):

```bash
pip install mini-swe-agent==2.4.6
python rerun/agent.py qwen --model hosted_vllm/Qwen/Qwen3-Coder-30B-A3B-Instruct --base-url http://localhost:8000/v1
python rerun/evaluate.py agent/qwen
python rerun/collect.py agent/qwen
```

The prompts of `agentless` and `kgcompass` contain the released localization results and graph evidence.
The outputs of each localization step are in `system_runs_qwen` and `system_runs_deepseek`.

## What is in the repository

| Path | Contents |
|---|---|
| `rq0_setup.sh` to `rq3.sh`, `discussion.sh` | One script for each part of the results |
| `pipeline.sh`, `rerun/` | Generation, patch extraction, evaluation, and the agent runs |
| `analysis/` | Computation of the tables, the numbers in the text, and Figure 2. `reproduce.py` prints further breakdowns |
| `tables/`, `figures/` | Generated tables, numbers, and Figure 2 |
| `data/` | Outcome of every task and condition, described in [data/README.md](data/README.md) |
| `archives/` | Prompts, LLM responses, agent trajectories, patches, and test reports |

## Raw archives

| Experiment | Files in `archives/` |
|---|---|
| Candidate functions | `candidate_sets`, `candidate_responses`, `candidate_evaluations`, `candidate_m0_m10_deepseek`, `candidate_m0_m10_qwen`, `candidate_m0_m10_glm`, `candidate_named_m0` |
| Native localizer candidates | `native_candidates`, `native_candidates_qwen_verified`, `native_candidates_deepseek` |
| Number, order, and compression of functions | `context_runs`, `context_runs_glm`, `context_compression_deepseek` |
| Agentless and KGCompass | `system_runs_qwen`, `system_runs_deepseek` |
| mini-SWE-agent | `agent_runs`, `agent_runs_deepseek` |
| Failure causes | `failure_labels`, `failure_sublabels`, `failure_annotation` |
| Robustness checks | `robustness_runs` |
| Source files that the prompts show, before the developer patch | `base_files` |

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
`rerun/agentless.py` contains code of [Agentless](https://github.com/OpenAutoCoder/Agentless), and `rerun/kgcompass.py` contains code of [KGCompass](https://github.com/GLEAM-Lab/KGCompass). Both are also under the MIT License.
The candidate code and issue texts come from SWE-bench and its source repositories, which keep their own licenses.
