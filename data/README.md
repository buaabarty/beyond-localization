# Data files

Each CSV file has one row per task and condition.
`resolved` is the official test outcome.
It is empty when a run has no test outcome, and such a run counts as unresolved in the totals.

## Names

| In the files | In the paper |
|---|---|
| `known`, `marked` | Named |
| `unknown`, `unmarked` | Unnamed |
| `m`, `level` | Number of oracle-excluded functions |
| `touch_g` | The patch edits at least 1 target function |
| `added`, `filler`, `wrong` | Graph evidence, filler, evidence of another issue |
| `baseline`, `oracle` | Native localization, oracle localization |

## Files

| Path | Contents |
|---|---|
| `tasks.csv` | The 522 tasks considered, their membership in SWE-bench Refined, and whether the issue names the targets |
| `screening.csv` | Selection labels of the tasks of SWE-bench Lite and Verified |
| `target_functions.csv` | Path, name, and lines of each target function before the developer patch |
| `candidate/responses.csv` | Outcomes of the candidate experiment. `cohort` is `C1` for the 181 Lite tasks and `C3` for the other 232 Verified tasks |
| `candidate/composition.csv` | Number of candidates that share a file with the targets |
| `candidate/statement_overlap.csv` | Overlap of the edited statements when only one of two patches resolves a task |
| `candidate/failed_test_counts.csv` | Failing target tests and failing previously passing tests of each failed patch |
| `native/` | Outcomes with the candidates of the Agentless localizer, conditions A, B, and C |
| `context/` | Outcomes for the number (`ladder*`), order (`order_*`), compression (`compress*`), and pruning of functions, and for merged localizers (`union_*`) |
| `agent/runs.csv` | Outcomes of mini-SWE-agent |
| `system/single_run/` | Outcomes of Agentless and KGCompass, and of the graph-evidence experiment |
| `robustness/` | Outcomes with a shorter output limit, repeated samples, and other prompt wordings |
| `failure_labels.csv`, `failure_sublabels.csv` | Failure cause of each labeled response |
| `failure_controls.csv` | Labels of 100 responses with known answers |
| `failure_annotation.csv` | Labels of the two annotators for 80 responses |

The other files in `system/` and the folder `earlier_deepseek_v3/` hold earlier multi-sample runs.
`system/final_predictions.csv` provides the localization ranks for Table 8.
