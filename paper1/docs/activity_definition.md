# Paper 1 activity definition

A process activity is one recorded execution of a compiler pass, transformer, router or
rewrite iteration during `phase == "compile"`. One trace belongs to one run-prefixed
`case_id`. Read its events in ascending integer `event_index` order, retaining every
repetition and the original indices. A directly-follows edge joins adjacent rows of the
selected view **within the same case**.

## Which events enter the model?

| Phase | Recorded events | Treatment |
|---|---:|---|
| `compile` | 1,753,919 | Eligible for all three views, subject to the nesting rule below. |
| `load` | 486 | Count in the vocabulary. Exclude from every compilation view so input loading has the same boundary across toolchains. |
| `outcome` | 18,947 | Count once per case for status and failure rates. Exclude from every compilation view. |

Only Kirin logged passes during loading. All 486 are
`Fixpoint[DeadBlock+DuplicatedBranch+SkipBlock+CFGEdge]` in nine successful cases
covering three circuits. The same label occurs 3,756 times during compilation.
The loader marks the phase around `q2.loads` and switches to `compile` before running
the configured pipeline. [Kirin recorder](../../toolchains/kirin/run_corpus.py)

The outcome rows record 17,546 successes, 926 load errors, 405 compile errors, 66
timeouts and 4 crashes. The failure denominator is 18,947 cases. Each view retains the
observed compile events of whichever cases the caller supplies. In the complete log,
96 Kirin compile-error cases contribute 126,123 partial-trace events. The other
1,305 failed cases have empty compilation traces and contribute zero rows to the
views. Use the outcome rows to retain these cases in case-level denominators. For a
successful-run analysis, select complete cases with `status == "ok"` before comparing
variants. [Outcome producer](../../merge_logs.py)

## Trace views and research questions

| View | Event membership |
|---|---|
| `full` | Every compilation event, including enclosing passes and their children. |
| `leaf` | Each compilation event with no observed child execution. Membership is decided for each invocation. |
| `top` | Every compilation event with `nesting_depth == 0`, including top-level containers. Qiskit’s `stage:…` parent labels still have depth zero. |

| Research question | View used for each measure |
|---|---|
| RQ1 · Behavioral structure | Use `leaf` for executed sequences, directly-follows graphs (DFGs), variants, trace lengths and repeated activities. Use `full` to reconstruct nesting, parent–child relationships and fixpoint rounds. Use `top` to compare observed and declared pipelines. For conditional execution, use the view of the activity being studied and report the case denominator. |
| RQ2 · Redundant work | Use `leaf` for pass-level rates, repeated leaf analyses, and summed or attributed `duration_ns`. Use `full` for enclosing-pass execution counts, loop boundaries and intervening state-change evidence. Attribute each qualifying leaf once when reporting round or pass costs. Waste classification follows the paper’s separate taxonomy and IR-change criteria. |
| RQ3 · Concentration and stability | Use `leaf` for waste concentration, DFG and variant stability, and native-pass versus coarse-stage comparisons. For stability of nesting or round counts, repeat the RQ1 `full` measure. For a declared-pipeline comparison, repeat its `top` measure. Hold the view fixed across cohorts and subsamples. |

The research questions specify the analysis cohorts, compiler factors and repetitions.
A trace view selects events within those cases. [Research questions and measures](research_questions.md)

### Recognizing a leaf in the released log

The recorders number events on entry. In the ordered compilation trace, an increase
in depth at the next event of the same case identifies an enclosing execution. The raw
`parent_activity` and `is_container` fields remain available for auditing. Three details
affect the counts.

- **BQSKit.** The tracer marks a pass as a container when its workflow has configured
  children. Of 234,278 `IfThenElsePass` executions, 1,783 have no recorded child and
  enter `leaf`. They represent the observed cost of checking the branch. All 383,010
  `Workflow` events enclose other executions. [BQSKit tracer](../../toolchains/bqskit/bqskit_trace.py)
- **Kirin passes.** Rewrite iterations do not increment the pass tracer’s child
  counter. The observed depth increase removes 2,469 enclosing executions flagged
  `is_container == False` from `leaf` (855 `QASM2Py`, 855 `UnrollIfs`, 759
  `UOpToParallel`). The 96 childless `UOpToParallel` executions in failed cases
  remain leaves. [Kirin recorder](../../toolchains/kirin/run_corpus.py)
- **Kirin rewrites inside rewrites.** The stack records enclosing passes only.
  `AggressiveUnroll` applies `Fixpoint[CFGCompactify]`, whose region rewrite can
  invoke `Fixpoint[DeadBlock+DuplicatedBranch+SkipBlock+CFGEdge]`. On this path the
  tracer gives both rounds the same depth and parent. A CFGCompactify round immediately
  followed by this inner rule at the same depth under `AggressiveUnroll` in the same
  case is an enclosing execution. There are 1,017 such outer rounds and 1,179 inner
  rounds. The other 253,908 CFGCompactify rounds remain leaves. The same inner rule
  also occurs under `Fold` and during loading, so the parent and phase matter.
  [Bloqade 0.15.0 call site](https://github.com/QuEraComputing/bloqade-circuit/blob/059ac434059a2547c5ee1d354346e80bcea4bce6/src/bloqade/rewrite/passes/aggressive_unroll.py#L81-L86) ·
  [Kirin 0.22.14 nested rule](https://github.com/QuEraComputing/kirin/blob/1b9ce3b9d5ac2299d46a2677f6c6f5bb0f3d1b42/src/kirin/rewrite/compactify.py#L254-L298)

The merged v2 CSV contains timing repetitions. Leaf duration measures time recorded
for the selected executions. It omits work done
directly by enclosing passes. BQSKit measures wall time inside cooperative tasks, so
sibling executions can overlap even after enclosing passes are removed. Report its
sum as accumulated leaf duration. Use case-level timing for elapsed compilation time.
[Timing conventions](../../README.md#conventions-you-need-for-correct-analyses)

## Activity names

The vocabulary key is `(toolchain, activity_native, activity_module)`. The derived
`activity` column is the model label. Across all phases and all five toolchains, exactly
one native name occurs in multiple modules within a toolchain. Kirin’s `Fold` becomes
`bloqade.rewrite.passes.aggressive_unroll.Fold` (855 executions) or
`kirin.passes.fold.Fold` (1,929). All other native names are retained. For a child whose
raw `parent_activity` is `Fold`, read the enclosing event’s qualified label from
`full`. The logged `iteration` counts occurrences of the native name within the case.
A per-module occurrence count must group by the qualified label.

Kirin records one event per instrumented rewrite iteration. There are nine distinct
`Fixpoint[<rules>]` labels across 270,198 compile and 486 load events. The label
preserves the rule list exactly, including order and repeated rule names.
`activity_base` is `Fixpoint` on these events and otherwise equals the model label.
`fixpoint_rules` contains the text between the brackets, including any `+` separators,
and is missing for other activities. Thus `Fixpoint[_QASM2Py]` has base `Fixpoint` and
rules `_QASM2Py`. Use `activity` for rule-specific nodes or `activity_base` to pool them.
Qiskit’s `FixedPoint` keeps its own name.

The complete native vocabulary contains ten labels with digits. Inspection of all ten
found **zero labels with an embedded measurement**.

| Toolchain | Digit-bearing names or rule tokens | Meaning |
|---|---|---|
| BQSKit | `AutoRebase2QuditGatePass` | Fixed arity of the gates the pass handles. |
| Kirin | `QASM2Py`, `QASM2Fold`, `Fixpoint[_QASM2Py]` | QASM 2 dialect and conversion identifiers. |
| Kirin | `Call2Invoke` in two distinct fixpoint rule lists | A rewrite from a call to an invoke operation. |
| Qiskit | `Optimize1qGatesDecomposition`, `Split2QUnitaries` | Fixed gate arity. |
| Qiskit | `VF2Layout`, `VF2PostLayout` | Name of the graph-matching algorithm. |

## Vocabulary and reproduction

The input is the merged v2 CSV, 647,143,130 bytes, SHA-256
`cfb2fc7397130fe94659bf72dc0bc595974e16c38adf99dbf01d05d6cf49ff6a`.
The 110 vocabulary rows comprise 95 compilation identities and 15 toolchain-specific
outcome identities. Each original row contributes once to `n_events`. For every
identity, `n_events = n_load + n_outcome + n_full`. The three view columns count
membership independently, so a top-level leaf contributes to all three. `views` lists
each view with a positive count, or `none` for identities absent from all models.
[Input fingerprint](../data/CHECKSUMS.txt) · [Vocabulary CSV](../outputs/tables/activity_vocabulary.csv)

| Toolchain | Vocabulary rows | Load | Outcome | Full | Leaf | Top |
|---|---:|---:|---:|---:|---:|---:|
| BQSKit | 30 | 0 | 1,745 | 911,796 | 292,478 | 15,545 |
| Cirq | 13 | 0 | 2,696 | 73,176 | 65,952 | 19,264 |
| Kirin | 24 | 486 | 1,011 | 287,100 | 275,481 | 2,565 |
| PennyLane | 10 | 0 | 689 | 4,284 | 4,284 | 4,284 |
| Qiskit | 33 | 0 | 12,806 | 477,563 | 477,563 | 477,563 |
| **Total** | **110** | **486** | **18,947** | **1,753,919** | **1,115,758** | **519,221** |

From the repository root, with the Paper 1 dependencies installed, compare a fresh
copy with the delivered table. The loader accepts an external CSV through
`--log /path/to/event_log.csv` or `QCM_LOG`. Omit `--output` to regenerate the
repository table in place.

```bash
python paper1/scripts/traces.py --output /tmp/activity_vocabulary.csv
cmp /tmp/activity_vocabulary.csv paper1/outputs/tables/activity_vocabulary.csv
```

`make_trace(df, view)` returns a new event-level DataFrame. Supply complete cases and
apply individual activity filters after constructing the view so the child evidence
is present. An independent case-by-case stack traversal reproduced the vocabulary
counts and the exact ordered event identities in all three views, including when
`make_trace` received shuffled input.

```python
from paper1.scripts.load_log import load_log
from paper1.scripts.traces import make_trace

raw = load_log(cache=False)
leaf = make_trace(raw.loc[raw["status"].eq("ok")], "leaf")
sequences = leaf.groupby("case_id", sort=False)["activity"].agg(list)
```
