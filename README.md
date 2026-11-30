# Beyond Localization

Code and data for the paper *How Fault Localization Shapes Edits and Test Outcomes in Repository-Level Program Repair*

Repair systems localize first and then ask an LLM to write the patch.
This study measures whether naming the functions to modify still helps once their code is already in the prompt.
Paired prompts keep the candidate code and its order fixed and differ only in whether they name the developer-modified functions.
The repository contains every per-response outcome behind the paper, the scripts that recompute its tables and figures, and the raw prompts, responses, agent trajectories, and test reports.

## Quick start

Python 3.10 or newer is enough to recompute every table.

```bash
pip install -r requirements.txt
python analysis/reproduce.py              # all tables
python analysis/reproduce.py identity-effects agent   # selected tables
python analysis/reproduce.py robustness statement-overlap
python analysis/figures.py                # Figures 2 and 4 into figures/
```

The raw archives are stored with Git LFS.
Clone with Git LFS installed, or run `git lfs pull` after cloning, to fetch them.

## Experiments

| Experiment | Setting | Size |
|---|---|---|
| Candidate experiment | 181 screened SWE-bench Lite tasks and 274 screened SWE-bench Verified tasks, 0, 10, or 20 other candidate functions, known and unknown prompts | 7,434 response slots from DeepSeek Flash, Qwen3-Coder-30B-A3B-Instruct, and GLM-4.5-Air |
| Native localizer candidates | The function-level localization output of Agentless with Qwen3-Coder-30B-A3B-Instruct on the 181 Lite tasks, conditions A, B, and C | 543 task-condition cells with Qwen3-Coder-30B-A3B-Instruct |
| Agent experiment | mini-SWE-agent 2.4.6 on the 413 distinct screened tasks, marked and unmarked task text, which the paper calls Named and Unnamed | 1,652 runs with Qwen3-Coder-30B-A3B-Instruct and GLM-4.5-Air |
| System experiments | Agentless, KGCompass, and ExpeRepair on the 413 distinct screened tasks with Qwen3-Coder-30B-A3B-Instruct, final predictions and 10-sample Oracle pools with added evidence | 413 tasks per condition |
| Robustness checks | Lite 181 tasks: DeepSeek Flash with a 8,192-token output limit (R1), 60 Lite tasks with 4 sampled Qwen3-Coder repeats per prompt (R2), and 3 prompt variants with Qwen3-Coder-30B-A3B-Instruct and GLM-4.5-Air (R3) | 724, 480, and 1,086 responses |
| Statement overlap | Known and unknown patches that differ in outcome and edit the same developer-modified functions, compared statement by statement | 608 pairs over the 27 identity views |
| Failure labels | Failure causes of 257 failed candidate responses, labeled by GPT-6.1 through the Codex CLI with an 8-cause codebook, and sub-labels for the 2 largest causes | 257 labels, 191 sub-labels, and 100 control responses |

## Paper tables and figures

| Paper | `reproduce.py` argument | Data |
|---|---|---|
| Tables 2 and 3 | `native-candidates` | `data/native/responses.csv` |
| Table 4 | `candidate-outcomes` | `data/candidate/responses.csv` |
| Table 5 | `count-contrasts` | `data/candidate/responses.csv` |
| Table 6 | `candidate-composition` | `data/candidate/responses.csv`, `data/candidate/composition.csv` |
| Tables 7 and 8 | `oracle-main` | `data/system/final_predictions.csv` |
| Table 9 and the Holm families | `identity-effects` | `data/candidate/responses.csv` |
| Table 10 and Figure 2 | `reference-success`, `figures.py` | `data/candidate/responses.csv` |
| Table 11 | `issue-strata` | `data/candidate/responses.csv`, `data/tasks.csv` |
| Tables 12 and 13 | `agent` | `data/agent/runs.csv` |
| Tables 14 and 19, and the control comparisons of RQ3 | `evidence` | `data/system/sample_frequencies/`, `data/system/experepair_tolerant/` |
| Table 15 | `discordant-sets`, `statement-overlap` | `data/candidate/responses.csv`, `data/candidate/statement_overlap.csv` |
| Table 16 | `failure-causes` | `data/failure_labels.csv`, `data/failure_sublabels.csv` |
| Tables 17 and 18 | `samples` | `data/system/sample_frequencies/`, `data/system/final_predictions.csv` |
| Figure 4 | `figures.py` | `data/system/final_predictions.csv`, `data/system/sample_frequencies/` |
| Robustness runs in Threats to Validity | `robustness` | `data/robustness/` |

Table 1 lists the experiment settings, and Figures 1 and 3 are illustrations.

The script also prints analyses that the paper does not tabulate: repetition-loop counts with `loop-counts`, stage transitions with `stage-transitions`, DeepSeek completion reasons with `output-tail`, ExpeRepair's final predictions under the format-tolerant extraction within `oracle-main`, and the conditions with ExpeRepair as the receiving interface under both extraction rules within `evidence`.

Paired comparisons use exact two-sided McNemar tests and percentile 95% task-bootstrap intervals with 10,000 replicates and seed 20261024, as implemented in `analysis/stats.py`.

## Data

`data/tasks.csv` lists every task with its membership in the 300-task Lite split, the 181 screened Lite tasks, and the 274 screened Verified tasks, and whether the issue names all, some, or none of the developer-modified functions.

`data/candidate/responses.csv` has a row per response slot of the candidate experiment.

| Column | Meaning |
|---|---|
| `llm`, `cohort` | `deepseek`, `qwen`, or `glm`; `C1` for the 181 Lite tasks and `C3` for the other 232 Verified tasks |
| `m`, `condition` | Number of other candidate functions; `known` or `unknown`, which the paper calls Named and Unnamed |
| `finish_reason`, `output_tokens` | Completion reason and, for DeepSeek, output tokens |
| `stage` | `tested`, `no_patch`, `processing_failure`, `test_timeout`, or `no_response` |
| `resolved` | Official test outcome, empty when unscored |
| `touch_g`, `touch_all_g`, `outside_g` | Whether the final patch edits at least 1, all, or none outside the developer-modified functions |
| `distractor_touch`, `nonempty_patch` | Whether the final patch edits another presented candidate, and whether it is nonempty |
| `g_edited`, `files` | Edited developer-modified functions and edited files |

The control pools of the added-evidence experiments, `*-exact-filler.csv` and `*-irrelevant-hn.csv` in `data/system/sample_frequencies/`, have the same columns as the other frequency files.

The 42 tasks shared by the 2 screened sets reuse their Lite responses in the Verified views.

`data/robustness/` holds the per-response outcomes of the robustness checks in the columns of `responses.csv`.
`r1_deepseek_bounded.csv` has the DeepSeek Lite responses at `m` of 10 and 20 with an 8,192-token limit and the same messages as the candidate experiment.
`r2_qwen_repeats.csv` adds a `repeat` column, 1 to 4, for the sampled Qwen3-Coder responses at temperature 0.2 and seeds 20261026 to 20261029, because vLLM decoding at temperature 0 ignores the seed.
`r3_variants.csv` has the responses to the 3 prompt variants in `condition`, namely `a` for a sentence that locates the bug in the named candidates, `b` for a list of the same functions without an instruction, and `c` for a neutral sentence that names no function, with the candidate code and order of the unknown prompt.
`data/candidate/statement_overlap.csv` has a row per pair of the statement-overlap analysis.

| Column | Meaning |
|---|---|
| `view`, `llm`, `m` | Identity view (`lite`, `verified`, or `non_lite`), LLM, and number of other candidate functions |
| `category` | `same` when both patches edit the same statements, `overlap` when they share some, `disjoint` when they edit different statements of the same functions, `unmapped` when a patch boundary is ambiguous |
| `winner`, `jaccard`, `identical_patch` | Which prompt solved the task, the Jaccard index of the edited statement sets, and whether the 2 patches are identical |
| `known_hits_dev`, `unknown_hits_dev` | Whether the patch of each prompt edits at least 1 statement that the developer patch edits |

`data/candidate/composition.csv` records how many presented candidates share a file with the developer-modified functions.
`data/native/responses.csv` and `data/agent/runs.csv` hold the outcomes of the native-candidate and agent experiments.
`data/system/` holds the final predictions and 10-sample success counts of the 3 repair systems with Qwen3-Coder-30B-A3B-Instruct, and the added-evidence pools with their filler and wrong-evidence controls. An added-evidence file of the Agentless interface has a row for every task whose source produced evidence.
`data/system/experepair_tolerant/` holds ExpeRepair's results under a second, format-tolerant extraction rule, and `format_table.csv` counts the output formats of its samples.
`data/earlier_deepseek_v3/` holds earlier runs of the system and native-candidate experiments with DeepSeek-V3 localization on the 300 Lite tasks. The paper does not report them, and `reproduce.py` does not read them.
`data/failure_labels.csv` holds the failure cause and the labeler's explanation for each labeled response.
`data/failure_sublabels.csv` holds a sub-label for each of the 191 responses labeled `wrong_mechanism` or `incomplete_fix`. `assigned_by` is `script` when a recorded fact decides the sub-label and `labeler` when GPT-6.1 answers the codebook's yes/no questions, `labeler_answer` is the labeler's answer before the fixed mapping to the reported sub-label, and `evidence_quote` is a verified quote from the response or the patch.

## Raw archives

| Archive | Contents |
|---|---|
| `archives/candidate_sets.tar.gz` | Candidate sets of every task and the screening labels |
| `archives/candidate_responses.tar.gz` | Request, raw API response, and output text of every candidate response |
| `archives/candidate_evaluations.tar.gz` | Evaluated patch, official report, and test output of every candidate response |
| `archives/candidate_named_m0.tar.gz` | Request, raw API response, output text, evaluated patch, official report, and test output of the DeepSeek known prompts with no other candidate function, and the statement overlap of their pairs with opposite outcomes |
| `archives/native_candidates.tar.gz` | Agentless's localization output, the native-candidate prompts and responses, and the evaluated patches |
| `archives/agent_runs.tar.gz` | Agent trajectories and the official reports of the submitted and working-tree diffs |
| `archives/robustness_runs.tar.gz` | Request, raw response, evaluated patch, and official report of every robustness response |
| `archives/failure_labels.tar.gz` | Codebook, labeling prompts, and the labeler's raw outputs |
| `archives/failure_sublabels.tar.gz` | Second-level codebook, pilot, labeling prompts, the labeler's raw outputs of both passes, and the scripts that assign and verify the sub-labels |

Response headers and runtime state files are not included.
In agent trajectories, the cluster account and project names are replaced by `user` and `project`.

## Settings and accounting

These details complement the paper.

- DeepSeek Flash is the vendor service `deepseek-flash`, documented as DeepSeek-V4.1-Flash-1017 and accessed in October and November 2026 with temperature 0, top-p 1, thinking disabled, and a 393,216-token output limit.
- Qwen3-Coder-30B-A3B-Instruct runs at revision `b2cff646` in BF16 through vLLM. GLM-4.5-Air runs in BF16 through vLLM with 4-way tensor parallelism and its thinking mode disabled. Both use temperature 0, top-p 1, top-k -1, a repetition penalty of 1.0, an 8,192-token output limit, and seed 20261025.
- The candidate experiment has 7,434 response slots: 413 distinct tasks, 3 candidate counts, 2 conditions, and 3 LLMs. The Verified slots cover the 232 Verified tasks outside the screened Lite set. Among the 7,434 slots, 14 have an empty `resolved` value: 11 with stage `no_response` and 3 with stage `test_timeout`.
- A function is identified by its repository-relative path, qualified name, and pre-patch start line. Candidate sets exclude duplicate, overlapping, and containing source ranges. Patches whose mapping to functions is ambiguous at a boundary have empty edit columns.
- The native-candidate experiment has 543 task-condition cells and 405 distinct prompts, because condition B reuses condition A's response on the 138 tasks whose native candidates already cover the developer-modified functions. The 3 prompts of `matplotlib__matplotlib-23314` exceed the 65,536-token context window, so the task has no response and counts as unresolved.
- Official evaluation uses SWE-bench harness commit `726c5461e2ef52d83cf1ea2107870a8bb3328d57` with 1 CPU, 6 GiB of memory, a 600-second test limit, and a 750-second process limit.
- The 3 Verified identity views cover all 274 tasks, the 232 tasks outside the screened Lite set, and the 222 tasks outside the 300-task Lite split. Lite has 65, 6, and 110 tasks whose issue names all, some, or none of the developer-modified functions, and Verified has 119, 12, and 143.
- The failure codebook was fixed after a 20-response pilot. The second-level codebook splits `wrong_mechanism` and `incomplete_fix` and was fixed after a 40-response pilot. A script assigns `different_statements` when the patch shares no edited statement with the developer patch and `missed_function` when the patch leaves a developer-modified function unedited, which covers 49 of the 191 responses. GPT-6.1 answers yes/no questions in a fixed order for the other 142, and a fixed mapping merges its answers `no_behavior_change` and `suppress_symptom` into `faulty_logic_kept` and `wrong_condition` into `wrong_computation`. A second labeling pass on 40 randomly drawn responses assigns the same reported sub-label to all 40, and the labeler answers before the mapping agree on 25 of the 27 labeler-assigned responses. On 100 control responses, the labeler agrees with the automated facts on 100, 92, and 98 answers about whether the patch edits the developer-modified functions, whether its target tests pass, and whether the response names these functions before its first edit.
- The robustness responses are scored with the same harness commit and limits inside the per-task SWE-bench images run through Singularity on a cluster without Docker. The evaluator overlays the image's `/etc/localtime` with its UTC file because Singularity otherwise binds the host's time zone. On 413 developer patches, 409 resolve, and the 4 that fail are the same tasks that fail on the Docker host or are nondeterministic. Responses to those 4 tasks count as unresolved.
- Wrong-evidence controls longer than their informative prompt are truncated at the tail to the matched token budget.

## Repair systems

The modified Agentless, KGCompass, and ExpeRepair pipelines are archived on Zenodo at <https://doi.org/10.5281/zenodo.19232375>.
This repository contains the per-task outcomes of the system runs that the paper reports.

- **LLM and serving.** All 3 systems use Qwen3-Coder-30B-A3B-Instruct at revision `b2cff646` in BF16 through an online vLLM server, with a 65,536-token context window and an 8,192-token output limit. A request that does not fit the context window is not truncated and counts as a failed request.
- **Sampling.** Each pipeline keeps its own sampling settings. Agentless and KGCompass draw sample 0 at temperature 0 and the other samples at temperature 0.8 with top-p 0.95. ExpeRepair's client sends no temperature, so the server default of 1.0 applies. Sample `k` uses seed 20261025 + `k`. The samples are recorded, not reproducible bit for bit, because the online server does not reproduce per-request seeds under concurrent load.
- **Tasks without a result.** `matplotlib__matplotlib-25122` has no Agentless final prediction, because the pipeline's regression-test step stops on an empty test list. `matplotlib__matplotlib-13989` and `sympy__sympy-20801` have no KGCompass graph output. ExpeRepair stops before patch generation on 78 tasks: its Oracle setting still runs reproduction and the native search before it substitutes the oracle locations, and a failed reproduction or a search prompt beyond the context window ends the task. All of these count as unresolved.
- **Evidence coverage.** With Agentless as the receiving interface, KGCompass evidence exists for 411 of the 413 distinct tasks, ExpeRepair evidence for 335, and both for 334. Each condition is compared with its controls and with the native pool on the tasks it covers.
- **ExpeRepair as the receiving interface.** The inserted Agentless and KGCompass prompts carry SEARCH/REPLACE instructions, and Qwen then answers in that format instead of ExpeRepair's own. ExpeRepair's extraction parses almost none of these samples, and the filler controls keep ExpeRepair's format, so the conditions differ in output format as well as in content. `data/system/experepair_tolerant/` repeats the scoring with a rule that also accepts SEARCH/REPLACE blocks when the original extraction yields no patch. The rule was fixed before any outcome under it was computed and applies to every condition. The paper reports the added-evidence experiment for the Agentless interface only.
- **KGCompass graph output.** The runs reuse the existing graph-mining output of each task and regenerate only the LLM steps.

## License

The code and data in this repository are released under the MIT License.
The candidate code and issue texts come from the SWE-bench benchmarks and their source repositories, which keep their own licenses.
