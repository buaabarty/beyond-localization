# Beyond Localization

Code and data for the paper *Beyond Localization: Context Engineering for Repository-Level Program Repair*

For program repair with large language models (LLMs), fault localization no longer provides only a code region to modify.
It builds a *repair context*, which consists of candidate functions to read, target functions to focus on, and additional analysis results about the issue.
The study measures how 3 properties of this context affect repair:

- **Sufficiency**: whether the context contains the information that the repair needs.
- **Precision**: whether the context avoids code that the repair does not need.
- **Clarity**: whether the context indicates which functions the LLM should modify.

The targets are the functions that the developer patch modifies.
The other candidate functions in a prompt are called *oracle-excluded functions*.

The experiments use **SWE-bench Refined**, a dataset of 413 distinct repository-level repair tasks that we select from SWE-bench Lite and SWE-bench Verified.
Its tasks are the rows of `data/tasks.csv` with a 1 in `in_screened_lite` or `in_screened_verified`, and the target functions of each task are listed in `data/target_functions.csv`.

This repository contains the per-task outcomes behind the paper, the scripts that recompute its tables and Figure 2, and archives of prompts, LLM responses, agent trajectories, patches, and test reports.

## Quick start

Python 3.10 or newer is enough to recompute every table.

```bash
pip install -r requirements.txt
python analysis/reproduce.py              # all tables
python analysis/reproduce.py all-tasks    # Tables 2, 5, 9, 11, 12, 13, 16, 17 and Figure 2 on the 413 tasks
python analysis/reproduce.py agent order  # selected tables
python analysis/figures.py                # Figure 2 into figures/
```

The raw archives are stored with Git LFS.
Clone with Git LFS installed, or run `git lfs pull` after cloning, to fetch them.

## Experiments

| Experiment | Setting | Size |
|---|---|---|
| Candidate experiment | 181 screened SWE-bench Lite tasks and 274 screened SWE-bench Verified tasks, 0, 10, or 20 oracle-excluded functions, known and unknown prompts, which the paper calls Named and Unnamed | 7,434 response slots from DeepSeek Flash, Qwen3-Coder-30B-A3B-Instruct, and GLM-4.5-Air |
| Native localizer candidates | The function-level localization output of Agentless on the 413 tasks, conditions A, B, and C, with the same LLM as localizer and generator | 1,239 task-condition cells with Qwen3-Coder-30B-A3B-Instruct and 1,239 with DeepSeek Flash |
| Agent experiment | mini-SWE-agent 2.4.6 on the 413 tasks of SWE-bench Refined, marked and unmarked task text, which the paper calls Named and Unnamed | 2,478 runs with Qwen3-Coder-30B-A3B-Instruct, GLM-4.5-Air, and DeepSeek Flash |
| System experiments | Agentless, KGCompass, and mini-SWE-agent on the 413 tasks of SWE-bench Refined with Qwen3-Coder-30B-A3B-Instruct and with DeepSeek Flash, one temperature-0 patch per task under native and oracle localization, and added graph evidence on the Agentless interface | 413 tasks per condition |
| Context variants | On the 413 tasks of SWE-bench Refined, Unnamed prompts, temperature 0, 8,192-token output limit: candidates merged from Agentless, the top 10 KGCompass functions, and the top 10 BM25 functions (Qwen3-Coder); all targets with the first 0, 5, 10, 15, 20, or 50 oracle-excluded functions (DeepSeek Flash and Qwen3-Coder); the targets placed first or last among 20 oracle-excluded functions (both LLMs); the 20 or 50 oracle-excluded functions compressed by LongCodeZip (commit 617a30b4) and LLMLingua-2 (llmlingua 0.2.2) to the length of 5 (both LLMs, same prompts). Qwen3-Coder uses a 131,072-token context window for the lists built from 50 functions | One response per task and condition |
| Robustness checks | Lite 181 tasks: DeepSeek Flash with a 8,192-token output limit (R1), 60 Lite tasks with 4 sampled Qwen3-Coder repeats per prompt (R2), and 3 prompt variants with Qwen3-Coder-30B-A3B-Instruct and GLM-4.5-Air (R3) | 724, 480, and 1,086 responses |
| Statement overlap | Known and unknown patches that differ in outcome and edit the same developer-modified functions, compared statement by statement | 608 pairs over the 27 identity views |
| Failure labels | Failure causes of 257 failed candidate responses, labeled by GPT-6.1 (`gpt-6.1-sol`, high reasoning effort) through the Codex CLI with an 8-cause codebook, and sub-labels for the 2 largest causes | 257 labels, 191 sub-labels, and 100 control responses |
| Human annotation | Two annotators label a stratified sample of the 231 responses that GPT-6.1 labeled, with the causes of Table 17 and without seeing the GPT-6.1 labels | 80 responses |

## Paper tables and figures

`reproduce.py all-tasks` prints the values of Tables 2, 5, 9, 11, 12, 13, 16, and 17 and of Figure 2 on the 413 tasks.
The arguments in the table below print the same analyses with more detail, such as the results on the Lite and Verified tasks separately.

| Paper | `reproduce.py` argument | Data |
|---|---|---|
| Tables 2 and 11 | `all-tasks`, `native-candidates` | `data/native/` |
| Table 3 | `union` | `data/context/union_qwen.csv`, `data/context/union_coverage_qwen.csv` |
| Tables 4 and 10 | `ladder` | `data/context/ladder_*.csv`, `data/context/ladder50_*.csv`, `data/context/compress_*.csv`, `data/context/compress50_qwen.csv`, `data/context/context_glm.csv` |
| Table 5 | `all-tasks`, `candidate-composition` | `data/candidate/responses.csv`, `data/candidate/composition.csv` |
| Table 6 | `count-contrasts` | `data/candidate/responses.csv`, `data/context/ladder_deepseek.csv` |
| Tables 7 and 8 | `oracle-main` | `data/system/single_run/`, `data/agent/runs.csv`, `data/system/final_predictions.csv` (localization ranks) |
| Table 9 | `all-tasks`, `evidence` | `data/system/single_run/` |
| Table 12 | `all-tasks`, `candidate-outcomes` | `data/candidate/responses.csv` |
| Figure 2 | `all-tasks`, `reference-success`, `figures.py` | `data/candidate/responses.csv` |
| Table 13 | `all-tasks`, `issue-strata` | `data/candidate/responses.csv`, `data/tasks.csv` |
| Table 14 | `agent` | `data/agent/runs.csv` |
| Table 15 | `order` | `data/context/order_deepseek.csv`, `data/context/order_qwen.csv`, `data/context/context_glm.csv` |
| Table 16 | `all-tasks`, `discordant-sets`, `statement-overlap` | `data/candidate/responses.csv`, `data/candidate/statement_overlap.csv` |
| Table 17 | `all-tasks`, `failure-causes` | `data/failure_labels.csv`, `data/failure_sublabels.csv`, `data/candidate/failed_test_counts.csv` |
| Annotator agreement in the text on Table 17 | `annotation` | `data/failure_annotation.csv`, `data/failure_labels.csv`, `data/failure_sublabels.csv` |
| Pilot samples in the Takeaways | `pilot` | `data/context/ladder_*.csv`, `data/context/ladder50_*.csv`, `data/context/context_glm.csv` |

Table 1 lists the experiment settings, and Figures 1 and 3 are illustrations.

The script also prints analyses that the paper does not report:

| Analysis | `reproduce.py` argument | Data |
|---|---|---|
| Named-minus-Unnamed effects per task set, with Holm adjustment | `identity-effects` | `data/candidate/responses.csv` |
| Robustness runs | `robustness` | `data/robustness/` |
| Second temperature-0 run of the oracle conditions | `oracle-main` | `data/system/single_run/second_run_oracle.csv` |
| Pruning without protecting the targets, random subsets | `context-extra` | `data/context/prune_deepseek.csv`, `data/context/prune_qwen.csv`, `data/context/random_subsets_qwen.csv` |
| Repetition loops, stage transitions, and DeepSeek completion reasons | `loop-counts`, `stage-transitions`, `output-tail` | `data/candidate/responses.csv` |
| Earlier multi-sample system runs | `earlier-final`, `earlier-samples`, `earlier-evidence` | `data/system/` |

Paired comparisons use exact two-sided McNemar tests and percentile 95% task-bootstrap intervals with 10,000 replicates and seed 20261024, as implemented in `analysis/stats.py`.

## Data

`data/tasks.csv` lists 522 tasks, namely the 300 tasks of SWE-bench Lite and the 222 screened Verified tasks outside Lite. It marks the 181 screened Lite tasks and the 274 screened Verified tasks, which share 42 tasks and together form the 413 tasks of SWE-bench Refined. It also records whether the issue names all, some, or none of the developer-modified functions.

`data/target_functions.csv` maps each developer patch to the functions that it modifies. It has 516 rows, one per target function of the 413 tasks.

| Column | Meaning |
|---|---|
| `instance_id` | SWE-bench task id |
| `path` | File path in the repository before the developer patch |
| `function` | Qualified function name |
| `start_line`, `end_line` | First and last line of the function before the developer patch |

`data/candidate/responses.csv` has a row per response slot of the candidate experiment.

| Column | Meaning |
|---|---|
| `llm`, `cohort` | `deepseek`, `qwen`, or `glm`; `C1` for the 181 Lite tasks and `C3` for the other 232 Verified tasks |
| `m`, `condition` | Number of oracle-excluded functions; `known` or `unknown`, which the paper calls Named and Unnamed |
| `finish_reason`, `output_tokens` | Completion reason and, for DeepSeek, output tokens |
| `stage` | `tested`, `no_patch`, `processing_failure`, `test_timeout`, or `no_response` |
| `resolved` | Official test outcome, empty when unscored |
| `touch_g`, `touch_all_g`, `outside_g` | Whether the final patch edits at least 1, all, or none outside the developer-modified functions |
| `distractor_touch`, `nonempty_patch` | Whether the final patch edits an oracle-excluded function in the prompt, and whether it is nonempty |
| `g_edited`, `files` | Edited developer-modified functions and edited files |

The control pools of the earlier added-evidence experiments, `*-exact-filler.csv` and `*-irrelevant-hn.csv` in `data/system/sample_frequencies/`, have the same columns as the other frequency files.

The 42 tasks shared by the 2 screened sets reuse their Lite responses in the Verified views.

`data/robustness/` holds the per-response outcomes of the robustness checks in the columns of `responses.csv`.
`r1_deepseek_bounded.csv` has the DeepSeek Lite responses at `m` of 10 and 20 with an 8,192-token limit and the same messages as the candidate experiment.
`r2_qwen_repeats.csv` adds a `repeat` column, 1 to 4, for the sampled Qwen3-Coder responses at temperature 0.2 and seeds 20261026 to 20261029, because vLLM decoding at temperature 0 ignores the seed.
`r3_variants.csv` has the responses to the 3 prompt variants in `condition`, namely `a` for a sentence that locates the bug in the named candidates, `b` for a list of the same functions without an instruction, and `c` for a neutral sentence that names no function, with the candidate code and order of the unknown prompt.
`data/candidate/statement_overlap.csv` has a row per pair of the statement-overlap analysis.

| Column | Meaning |
|---|---|
| `view`, `llm`, `m` | Identity view (`lite`, `verified`, or `non_lite`), LLM, and number of oracle-excluded functions |
| `category` | `same` when both patches edit the same statements, `overlap` when they share some, `disjoint` when they edit different statements of the same functions, `unmapped` when a patch boundary is ambiguous |
| `winner`, `jaccard`, `identical_patch` | Which prompt solved the task, the Jaccard index of the edited statement sets, and whether the 2 patches are identical |
| `known_hits_dev`, `unknown_hits_dev` | Whether the patch of each prompt edits at least 1 statement that the developer patch edits |

`data/candidate/composition.csv` records how many presented candidates share a file with the developer-modified functions.
`data/candidate/failed_test_counts.csv` counts, for each failed candidate response with an official report, the failing target tests and the failing previously passing tests.
The DeepSeek rows of Table 6 use the 8,192-token ladder in `data/context/ladder_deepseek.csv`, and the other DeepSeek candidate tables use the responses in `data/candidate/responses.csv`.
`data/native/` and `data/agent/runs.csv` hold the outcomes of the native-candidate and agent experiments. In `data/native/`, `responses.csv` and `deepseek_responses.csv` cover the 181 screened Lite tasks with Qwen and with DeepSeek, and `verified_responses.csv` and `verified_deepseek_responses.csv` cover the 274 screened Verified tasks.
`data/system/single_run/` holds the system results that the paper reports. The files without a prefix are the Qwen runs, and `deepseek_final_t0.csv` and `deepseek_evidence_t0.csv` are the DeepSeek Flash runs in the same format. The column `baseline_oracle_rank` of `deepseek_final_t0.csv` is the rank of the first developer-changed region in the Baseline localization, and 9999 means that the localization contains none. `final_t0.csv` has one temperature-0 patch per task and setting for Agentless and KGCompass, `evidence_t0.csv` has one temperature-0 patch per task for the Agentless interface with KGCompass graph evidence and its filler and wrong-evidence controls, and `second_run_oracle.csv` has a second temperature-0 run of both Oracle variants. The mini-SWE-agent rows of the system tables come from the Qwen and DeepSeek runs in `data/agent/runs.csv`, where `unmarked` is Baseline and `marked` is Oracle.
The other files in `data/system/` come from earlier multi-sample runs of Agentless, KGCompass, and ExpeRepair with Qwen3-Coder-30B-A3B-Instruct: final predictions after each pipeline's own patch selection, 10-sample success counts, and added-evidence pools. The paper does not report them. `final_predictions.csv` also supplies the localization rank that defines the subset of Table 8.
`data/system/experepair_tolerant/` holds ExpeRepair's results under a second, format-tolerant extraction rule, and `format_table.csv` counts the output formats of its samples.
`data/context/` holds the context variants. Each CSV has one row per task and condition with the official outcome (`resolved`) and whether the final patch edits a developer-modified function (`touch_g`). In the ladder files, `m` or `level` gives the number of oracle-excluded functions, and every shorter list keeps the first functions of the same ranking, while each list size uses its own seeded placement. For DeepSeek, responses of the earlier runs that exceeded 8,192 output tokens were regenerated at that limit (53 at m=0, 67 at m=10, 66 at m=20), and the other rows are reused. `ladder50_*.csv` hold the lists with 50 oracle-excluded functions, whose first 20 equal the 20-function lists. `compress_qwen.csv` and `compress50_qwen.csv` hold Qwen's compressed 20- and 50-function lists. `compress_deepseek.csv` holds DeepSeek's outcomes on the same compressed prompts. Its two rows with an empty `resolved` (scikit-learn-14710 with LongCodeZip) have no official test report, count as unresolved in the totals, and are left out of the pairs. `context_glm.csv` holds GLM on every context variant except the merged list. Its conditions are `m0` to `m50`, `targets_first`, `targets_last`, and the four compressed lists. The rows for m=0, 10, and 20 are GLM's Unnamed responses of the candidate experiment, and GLM's other requests equal Qwen's requests with only the LLM changed. GLM's new context runs used 8-way tensor parallelism, and the lists built from 50 oracle-excluded functions used a 131,072-token context window. Five rows with an empty `resolved` timed out in the official tests, count as unresolved in the totals, and are left out of the pairs. `compressed_blocks_*.jsonl` and `compressed_blocks_50_*.jsonl` hold the compressed blocks of oracle-excluded functions, with the token budget per task. The context tables also report the 413 distinct tasks, where a task in both screened sets counts once. The two compression methods keep the issue and the targets verbatim, which adapts their original setting, and LLMLingua-2 ran on CPU for the 20-function lists.

`data/earlier_deepseek_v3/` holds earlier runs of the system and native-candidate experiments with DeepSeek-V3 localization on the 300 Lite tasks. The paper does not report them, and `reproduce.py` does not read them.
`data/failure_labels.csv` holds the failure cause and the labeler's explanation for each labeled response.
`data/failure_sublabels.csv` holds a sub-label for each of the 191 responses labeled `wrong_mechanism` or `incomplete_fix`. `assigned_by` is `script` when a recorded fact decides the sub-label and `labeler` when GPT-6.1 answers the codebook's yes/no questions, `labeler_answer` is the labeler's answer before the fixed mapping to the reported sub-label, and `evidence_quote` is a verified quote from the response or the patch.

`data/failure_annotation.csv` holds the human labels of the 80 sampled responses. `reproduce.py annotation` computes the agreement between the annotators and of each annotator with GPT-6.1, and redraws the sample from its seed.

| Column | Meaning |
|---|---|
| `sample_id`, `job_id` | Sample id in the annotation materials and response id in `data/failure_labels.csv` |
| `stratum`, `stratum_size`, `drawn` | GPT-6.1 label or sub-label that defines the stratum, number of responses in it, and number of responses drawn from it |
| `label_A`, `label_B` | Label of each annotator |
| `confidence_A`, `confidence_B` | 3 for certain, 2 for mostly certain, 1 for undecided between 2 causes |
| `evidence_A`, `evidence_B` | Lines of the annotation material that support the label |
| `note_A`, `note_B` | Reason for the label, translated from Chinese |

## Raw archives

| Archive | Contents |
|---|---|
| `archives/candidate_sets.tar.gz` | Candidate sets of every task and the screening labels |
| `archives/candidate_responses.tar.gz` | Request, raw API response, and output text of every candidate response |
| `archives/candidate_evaluations.tar.gz` | Evaluated patch, official report, and test output of every candidate response |
| `archives/candidate_named_m0.tar.gz` | Request, raw API response, output text, evaluated patch, official report, and test output of the DeepSeek known prompts with no oracle-excluded function, and the statement overlap of their pairs with opposite outcomes |
| `archives/native_candidates.tar.gz` | For Qwen on the 181 Lite tasks: Agentless's localization output, the native-candidate prompts and responses, and the evaluated patches |
| `archives/native_candidates_qwen_verified.tar.gz` | For Qwen on the 274 Verified tasks: the localization output, the request, rendered prompt, raw API response, output text, and evaluated patch of each response, and the official report of each patch |
| `archives/native_candidates_deepseek.tar.gz` | For DeepSeek on both task sets: the same files, with the official report of each patch |
| `archives/agent_runs.tar.gz` | Trajectories of mini-SWE-agent with Qwen and GLM, and the official reports of the submitted and working-tree diffs |
| `archives/agent_runs_deepseek.tar.gz` | The 826 trajectories of mini-SWE-agent with DeepSeek and the official reports. A working-tree report exists for the runs whose submission is not a diff |
| `archives/system_runs_deepseek.tar.gz` | Agentless and KGCompass with DeepSeek, one folder per condition and task: localization output, prompts and responses, evaluated patches, and official reports. The Agentless folder also has the graph-evidence, filler, and other-issue-evidence conditions |
| `archives/system_runs_qwen.tar.gz` | The same files for Qwen on Agentless and KGCompass, with the same folders, and the KGCompass token usage |
| `archives/robustness_runs.tar.gz` | Request, raw response, evaluated patch, and official report of every robustness response |
| `archives/failure_labels.tar.gz` | Codebook, labeling prompts, and the labeler's raw outputs |
| `archives/failure_sublabels.tar.gz` | Second-level codebook, pilot, labeling prompts, the labeler's raw outputs of both passes, and the scripts that assign and verify the sub-labels |
| `archives/failure_annotation.tar.gz` | Annotation manual, sampling design, and the materials that the annotators read for the 80 samples and 5 practice samples |
| `archives/context_runs.tar.gz` | Request, raw API response, output text, evaluated patch, and official report of every new context-variant response, grouped by experiment (`merged_localizers`, `ladder` including the 50-function lists, `ladder_8192_reruns`, `order`, `compression`, `pruning`, `random_subsets`) and LLM, together with the merged candidate lists and the generation and compression scripts |
| `archives/context_compression_deepseek.tar.gz` | The same files for DeepSeek on the compressed lists. It unpacks into `context_runs/compression/deepseek/` |
| `archives/context_runs_glm.tar.gz` | The same files for GLM on the resized lists with 5, 15, and 50 oracle-excluded functions, the reordered lists, and the compressed lists. It unpacks into `context_runs/{ladder,order,compression}/glm/` |

Response headers and runtime state files are not included.
In the native-candidate archives, condition B has no response of its own when the native candidates already cover the targets, because its prompt then equals the prompt of condition A.
The KGCompass location files in both `system_runs` archives leave out the field `formatted_content`, a text rendering of the entities that the same files list.
The KGCompass folders hold the responses but not the rendered repair prompts, which the pipeline does not store.
In the archives, the cluster account and project names are replaced by `user` and `project`.
In both context archives, an empty patch is unresolved without evaluation, so it has no report. The merged-localizer run records its official outcomes in `merged_localizers/qwen/reports/results_summary.jsonl`. The ladder rows with 0, 10, and 20 oracle-excluded functions reuse the candidate responses in `candidate_responses.tar.gz`, except the DeepSeek responses regenerated at 8,192 output tokens.

## Settings and accounting

These details complement the paper.

- DeepSeek Flash is the vendor service `deepseek-flash`, documented as DeepSeek-V4.1-Flash-1017 and called with temperature 0, top-p 1, thinking disabled, and a 393,216-token output limit.
- Qwen3-Coder-30B-A3B-Instruct runs at revision `b2cff646` in BF16 through vLLM. GLM-4.5-Air runs in BF16 through vLLM with 4-way tensor parallelism and its thinking mode disabled. Both use temperature 0, top-p 1, top-k -1, a repetition penalty of 1.0, an 8,192-token output limit, and seed 20261025.
- The candidate experiment has 7,434 response slots: 413 distinct tasks, 3 candidate counts, 2 conditions, and 3 LLMs. The Verified slots cover the 232 Verified tasks outside the screened Lite set. Among the 7,434 slots, 14 have an empty `resolved` value: 11 with stage `no_response` and 3 with stage `test_timeout`.
- A function is identified by its repository-relative path, qualified name, and pre-patch start line. Candidate sets exclude duplicate, overlapping, and containing source ranges. Patches whose mapping to functions is ambiguous at a boundary have empty edit columns.
- The native-candidate experiment has 543 task-condition cells and 405 distinct prompts, because condition B reuses condition A's response on the 138 tasks whose native candidates already cover the developer-modified functions. The 3 prompts of `matplotlib__matplotlib-23314` exceed the 65,536-token context window, so the task has no response and counts as unresolved. These counts describe Qwen on screened Lite. On screened Verified, Qwen has 822 cells and the 3 prompts of `sympy__sympy-24443` exceed the window.
- Official evaluation uses SWE-bench harness commit `726c5461e2ef52d83cf1ea2107870a8bb3328d57` with 1 CPU, 6 GiB of memory, a 600-second test limit, and a 750-second process limit.
- The 3 Verified identity views cover all 274 tasks, the 232 tasks outside the screened Lite set, and the 222 tasks outside the 300-task Lite split. Lite has 65, 6, and 110 tasks whose issue names all, some, or none of the developer-modified functions, and Verified has 119, 12, and 143.
- The failure codebook was fixed after a 20-response pilot. The second-level codebook splits `wrong_mechanism` and `incomplete_fix` and was fixed after a 40-response pilot. A script assigns `different_statements` when the patch shares no edited statement with the developer patch and `missed_function` when the patch leaves a developer-modified function unedited, which covers 49 of the 191 responses. GPT-6.1 answers yes/no questions in a fixed order for the other 142, and a fixed mapping merges its answers `no_behavior_change` and `suppress_symptom` into `faulty_logic_kept` and `wrong_condition` into `wrong_computation`. A second labeling pass on 40 randomly drawn responses assigns the same reported sub-label to all 40, and the labeler answers before the mapping agree on 25 of the 27 labeler-assigned responses. On 100 control responses, the labeler agrees with the automated facts on 100, 92, and 98 answers about whether the patch edits the developer-modified functions, whether its target tests pass, and whether the response names these functions before its first edit.
- The robustness responses are scored with the same harness commit and limits inside the per-task SWE-bench images run through Singularity on a cluster without Docker. The evaluator overlays the image's `/etc/localtime` with its UTC file because Singularity otherwise binds the host's time zone. On 413 developer patches, 409 resolve, and the 4 that fail are the same tasks that fail on the Docker host or are nondeterministic. Responses to those 4 tasks count as unresolved.
- Wrong-evidence controls longer than their informative prompt are truncated at the tail to the matched token budget.

## Repair systems

The modified Agentless and KGCompass pipelines are archived on Zenodo at <https://doi.org/10.5281/zenodo.19232375>.
This repository contains the per-task outcomes of the system runs that the paper reports.

- **LLM and serving.** Agentless and KGCompass use Qwen3-Coder-30B-A3B-Instruct at revision `b2cff646` in BF16 through an online vLLM server, with a 65,536-token context window and an 8,192-token output limit. A request that does not fit the context window is not truncated and counts as a failed request. The mini-SWE-agent runs with Qwen and GLM use a 131,072-token context window.
- **Single run.** The paper scores one patch per task and setting, generated at temperature 0 with seed 20261025. For Agentless, this patch is sample 0 of its repair step after the usual postprocessing, without test-based patch selection. KGCompass calls the LLM once per setting. The outputs are recorded, not reproducible bit for bit, because the online server does not reproduce outputs under concurrent load. `second_run_oracle.csv` records a second temperature-0 run of the same Oracle prompts.
- **Tasks without a patch.** Agentless sends no repair request on 101 Baseline tasks, because its localization output contains no usable file content, and it writes an empty patch. `matplotlib__matplotlib-13989` and `sympy__sympy-20801` have no KGCompass graph output. All of these count as unresolved.
- **Test timeouts.** In the Qwen graph-evidence runs, four patches reached the 600-second test limit in their recorded evaluation, have an empty `resolved` value in `evidence_t0.csv`, and count as unresolved: `matplotlib__matplotlib-25498` with filler, and `scikit-learn__scikit-learn-14710` with graph evidence, filler, and other-issue evidence. The `native` rows of that file are not used in the comparison. The graph-evidence patch of `scikit-learn__scikit-learn-14710` was evaluated 7 times. The recorded evaluation and 2 others timed out, and the other 4 passed.
- **Evidence coverage.** KGCompass evidence exists for 411 of the 413 distinct tasks. The added-evidence comparison covers these tasks, and its native comparison is the Oracle patch of Agentless in `final_t0.csv`.
- **DeepSeek Flash runs.** The DeepSeek runs use the vendor API model `deepseek-flash` with thinking disabled, temperature 0, top-p 1, an 8,192-token output limit, and no retry. Every response reports the system fingerprint `bc19ba97cbe016479903222bb1578db6`. In these runs, Agentless draws its line-level localization once at temperature 0 and does not re-request a localization step that returns no valid location. Agentless sends no repair request on 78 Baseline tasks, because its repair step builds an empty code context from the localization. One filler patch, for `scikit-learn__scikit-learn-14710`, reached the test limit without a report and has an empty `resolved` value. The DeepSeek agent runs use Docker containers of the same SWE-bench images, and 9 of the 826 runs end without a submission. `data/native/deepseek_responses.csv` repeats the native-candidate conditions A, B, and C with the DeepSeek-based Agentless localization. The paper reports it beside the Qwen results in the native-candidate table.
- **KGCompass graph output.** The runs reuse the existing graph-mining output of each task and regenerate only the LLM steps.

## License

The code and data in this repository are released under the MIT License.
The candidate code and issue texts come from the SWE-bench benchmarks and their source repositories, which keep their own licenses.
