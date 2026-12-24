# Paper 1: case definition

**Status: proposal for the freeze (issue #3).** The decisions in §3 are proposals until
the team approves the pull request that adds this file.

**Sources.** Statements about the data refer to the merged v2 log
`results/merged_v2/event_log.csv` (Zenodo record 23614607, SHA-256 in
`paper1/data/CHECKSUMS.txt`) and to its OCEL 2.0 export
`results/merged_v2/event_log.ocel.sqlite` (Git LFS). They are checked by
`paper1/scripts/check_cases.py`, which also writes the tables referred to below;
`paper1/scripts/test_check_cases.py` breaks the data on purpose and confirms that each
check catches the fault:

```bash
git lfs pull --include="results/merged_v2/event_log.ocel.sqlite"   # once, 1.5 GB
python paper1/scripts/check_cases.py        # exits with status 1 if a check fails
python paper1/scripts/test_check_cases.py   # exits with status 1 if a fault goes unnoticed
```

Terms and decisions D1–D6 are those of [research_questions.md](research_questions.md).

## 1. The case key

A **case** is one complete compilation of one circuit by one toolchain under one
configuration in one repetition. In the merged log its identifier is

```
case_id = <run>/<toolchain>__<circuit_id>__r<rep>
```

and its key has nine attributes: `run`, `toolchain`, `circuit_id`, `topology`,
`opt_level`, `seed` and `rep` are columns of `event_log.csv`; `device_qubits` and
`mem_traced` are attributes of the case's `compilation` object in the OCEL export, which
`merge_logs.py` copies from the run folders' `cases.csv` (its `ocel:oid` is the
`case_id`). The case ID does not encode the configuration (`opt_level`, `topology`,
`seed`); the run folder does, because every setting has its own run folder.
`check_cases.py` asserts on the full log (1,773,352 events, 18,947 cases) and the 18,947
OCEL compilation objects that:

| Check | Result |
|---|---|
| no event has a missing or empty `case_id`, `run`, `toolchain`, `circuit_id`, `topology`, `opt_level`, `seed`, `rep`, `run_token`, `num_qubits`, `selection_tier` or `status` | ✓ 1,773,352 events |
| no OCEL compilation object has a missing `run`, `opt_level`, `seed`, `rep`, `topology`, `device_qubits` or `mem_traced` | ✓ 18,947 objects |
| every case has exactly one outcome event | ✓ 18,947 |
| the attributes above are constant within a case | ✓ |
| `case_id` is exactly `<run>/<toolchain>__<circuit_id>__r<rep>` | ✓ |
| each `case_id` maps to exactly one combination of the nine key attributes, and each combination to one `case_id` | ✓ 18,947 keys |
| `run_token` is unique per case | ✓ |
| each run holds one configuration per toolchain | ✓ 55 (run, toolchain) pairs |
| the OCEL has exactly one compilation object per case and no other | ✓ |
| the OCEL's `run`, `opt_level`, `seed`, `rep` and `topology` equal the CSV's | ✓ |
| `device_qubits` equals `run_all.device(num_qubits, topology)` | ✓ 22 device sizes |
| `mem_traced` is `False` for every case | ✓ 18,947 |

The missing-value checks are needed because the constancy check alone does not see a
value that is missing in every event of a case. `device_qubits` depends only on
`topology` and `num_qubits` (`all` and `line`: n; `grid`: the smallest rows × cols grid
with cols = ⌈√n⌉), so the recorded values must equal what `run_all.device()` computes.

`test_check_cases.py` changes the data in 12 ways and confirms that the matching check
fails each time: `seed` removed from a whole case, `seed` set to an empty string,
`run_token` removed, `seed` changed in one event, two cases with the same key, a
repetition in a factor run, a Kirin case in `v1`, a wrong or missing `device_qubits`, a
`mem_traced` that is `True` or missing, and an OCEL object for an unknown case. The
unchanged data passes every check.

## 2. Run folders

The log was merged from **52 run folders**. `v1` holds four toolchains, so there are 55
(run, toolchain) rows. The full list is in `paper1/outputs/tables/runs.csv` and in the
appendix; the columns are run, toolchain, the factor it varies against the toolchain
default (`default` if none), `opt_level`, `topology`, `seed`, circuit set, circuits,
repetitions, cases, ok and failed. Summary:

| Toolchain | Run folders | Default cell (runs, circuits × timing repetitions) | Factor runs | Cases |
|---|---:|---|---|---:|
| qiskit | 37 | `v1` (CORE, 176 × 3) + `qiskit-L2-grid-s42-ext` (EXTENDED, 161 × 3) | 35, all 337 circuits × 1 | 12,806 |
| cirq | 7 | `v1` (CORE, 176 × 3) + `cirq-p1-grid-ext` (EXTENDED, 161 × 3) | 5, all 337 circuits × 1 | 2,696 |
| bqskit | 8 | `v1` (CORE, 176 × 3) + `bqskit-L1-grid-s42-ext` (EXTENDED, 161 × 1) | 6, CORE 176 × 1 | 1,745 |
| pennylane | 2 | `v1` (CORE, 176 × 3) + `pennylane-grid-ext` (EXTENDED, 161 × 1) | – | 689 |
| kirin | 1 | `kirin-fixpoint` (337 × 3) | – | 1,011 |
| **all** | **55 (52 distinct; `v1` counted once per toolchain)** | | **46** | **18,947** |

The case counts are **cases in the merged log**. They exclude the 1,363 memory
repetitions and the v1 Kirin cases, which `merge_logs.py` did not merge (§3.1, §3.2), so
they are smaller than the number of cases in some run folders.

## 3. Decisions

### 3.1 Kirin v1 events

**Decision: exclude.** The v1 Kirin events predate fixpoint tracing and are superseded by
`results/v2/kirin-fixpoint` (dataset README). They are already absent from the merged
log: `v1` contains Qiskit, Cirq, PennyLane and BQSKit only, and all 1,011 Kirin cases come
from `kirin-fixpoint` (checked). Analyses of Kirin use `kirin-fixpoint` only.

### 3.2 Memory repetitions

**Decision: memory repetitions are used only for memory measures, never for timing or
control flow** (as proposed in D6). Memory tracing (`tracemalloc`) slows passes down.

The merged log contains none of them. Directly: `mem_traced` is `False` in all 18,947
OCEL compilation objects. Supporting evidence from the CSV alone:

- `merge_logs.py` drops cases with `mem_traced == True` unless it is given
  `--include-mem-reps`, and the release command does not pass it;
- the log has 18,947 cases, the dataset README's number of **timing** compilations; the
  1,363 memory repetitions are listed separately there;
- `mem_peak_bytes`, which is filled only in memory repetitions, is empty in every event;
- `rep > 0` occurs only in the four runs that hold a default cell (`v1`,
  `qiskit-L2-grid-s42-ext`, `cirq-p1-grid-ext`, `kirin-fixpoint`), each with the complete
  set of repetitions for every circuit. The other 48 runs (the 46 factor runs and the
  EXTENDED default runs of BQSKit and PennyLane) have `rep == 0` only.

`check_cases.py` asserts the `mem_traced` values and all of these except the first. A
repetition number alone does not identify a memory repetition: `run_all.py` sets `mem_traced = rep >= reps`, so the memory
repetition is `rep == 3` in a run with three timing repetitions but would be `rep == 1` in
a run with one. Memory analyses must therefore use the `mem_traced` column of the run
folders' `cases.csv`, or a merge with `--include-mem-reps` (whose OCEL export then
carries `mem_traced == True` for them), not a filter on `rep`.

### 3.3 Timing repetitions

**Decision:**

1. **Control flow** (sequences, variants, DFGs, conditional execution) uses
   `rep == 0` in every cell, on the trace views of
   [activity_definition.md](activity_definition.md) (#4): `make_trace(df, "leaf")` for
   sequences and variants.
2. **Timing contrasts between cells** use `rep == 0` in every cell. Factor runs have only
   one timing repetition, so this is the only repetition all cells share (D1.5).
3. **Timing within a default cell** (for example stage time shares, or the run-to-run
   spread of a toolchain) may use the **median over the timing repetitions**: 3 for the
   CORE circuits, and for the EXTENDED circuits 3 for Qiskit, Cirq and Kirin but 1 for
   BQSKit and PennyLane. A figure that mixes medians with single repetitions says so.

Control flow is repeatable for four of the five toolchains. Among the compilations that
succeed in every repetition of a default cell, the leaf-view sequence never changes for
Qiskit (176 + 150 circuits), Cirq (169 + 132), PennyLane (162) or Kirin (253). The
status of a circuit never changes across repetitions either, for any toolchain
(`paper1/outputs/tables/rep_variability.csv`).

**BQSKit exception.** With the seed fixed at 42, the leaf-view sequence changes across the
three v1 repetitions for **15 of the 144 CORE circuits** that succeed in all three. Each of
the 15 has exactly two distinct sequences, which differ in length by 2 to 60 leaf events.
They are 4 QFT circuits (`qft_indep_n008`, `n010`, `n024`, `n032`), 10 exact QPE circuits
(`qpeexact_indep_n006` to `n032`) and `qwalk_indep_n005`. For 11 of the 15, rep 0 shares its
sequence with another repetition; for 4 it is the odd one out. Consequences:

- BQSKit control-flow results still use `rep == 0`, and every BQSKit variant count is
  reported together with this run-to-run variability (15 of 144 circuits).
- In BQSKit contrasts (opt_level, topology, seed), a sequence difference on these 15
  circuits cannot be attributed to the factor, because it also occurs with no factor
  change. Contrasts report the result with and without them.
- The cause is not identified here.

### 3.4 Failed cases

**Decision: keep failed cases in the log with their status.** 1,401 of the 18,947 cases
are not `ok`:

| Toolchain | ok | load_error | compile_error | timeout | crash | All |
|---|---:|---:|---:|---:|---:|---:|
| qiskit | 12,388 | 418 | 0 | 0 | 0 | 12,806 |
| cirq | 2,408 | 288 | 0 | 0 | 0 | 2,696 |
| bqskit | 1,379 | 29 | 309 | 28 | 0 | 1,745 |
| pennylane | 612 | 35 | 0 | 38 | 4 | 689 |
| kirin | 759 | 156 | 96 | 0 | 0 | 1,011 |
| **all** | **17,546** | **926** | **405** | **66** | **4** | **18,947** |

Each failed case keeps its outcome event, so it stays in case-level denominators such as
failure rates. How each analysis treats failures (dropping them, or using the partial
traces of Kirin's 96 compile errors) is decided in W1-06 (#6). The activity definition of
#4 ([activity_definition.md](activity_definition.md)) uses the same convention: outcome rows keep failed
cases in the denominators, and successful-run analyses select `status == "ok"`.

## 4. Summary for analyses

| Analysis | Cases |
|---|---|
| Control flow | `status == "ok"`, `rep == 0`, leaf view (`make_trace`); Kirin from `kirin-fixpoint`; BQSKit with the 15-circuit caveat |
| Timing contrasts | `status == "ok"`, `rep == 0` |
| Timing within a default cell | `status == "ok"`, median over timing repetitions (3 or 1, stated) |
| Memory | memory repetitions from the run folders (`mem_traced == True`), never the merged log |
| Failure and status rates | all 18,947 cases, by their outcome event |

## 5. Open items

- Identify the cause of BQSKit's run-to-run sequence changes (§3.3).

## Appendix: run table

Generated from `paper1/outputs/tables/runs.csv`.

| run | toolchain | varies | opt_level | topology | seed | circuit_set | circuits | repetitions | cases | ok | failed |
|---|---|---|---|---|---|---|---:|---:|---:|---:|---:|
| `bqskit-L1-all-s42` | bqskit | topology | 1 | all | 42 | CORE | 176 | 1 | 176 | 144 | 32 |
| `bqskit-L1-grid-s1` | bqskit | seed | 1 | grid | 1 | CORE | 176 | 1 | 176 | 144 | 32 |
| `bqskit-L1-grid-s2` | bqskit | seed | 1 | grid | 2 | CORE | 176 | 1 | 176 | 144 | 32 |
| `bqskit-L1-grid-s42-ext` | bqskit | default | 1 | grid | 42 | EXTENDED | 161 | 1 | 161 | 111 | 50 |
| `bqskit-L1-line-s42` | bqskit | topology | 1 | line | 42 | CORE | 176 | 1 | 176 | 144 | 32 |
| `bqskit-L2-grid-s42` | bqskit | opt_level | 2 | grid | 42 | CORE | 176 | 1 | 176 | 144 | 32 |
| `bqskit-L3-grid-s42` | bqskit | opt_level | 3 | grid | 42 | CORE | 176 | 1 | 176 | 116 | 60 |
| `cirq-p1-all` | cirq | topology | 1 | all | 42 | CORE+EXTENDED | 337 | 1 | 337 | 301 | 36 |
| `cirq-p1-grid-ext` | cirq | default | 1 | grid | 42 | EXTENDED | 161 | 3 | 483 | 396 | 87 |
| `cirq-p1-line` | cirq | topology | 1 | line | 42 | CORE+EXTENDED | 337 | 1 | 337 | 301 | 36 |
| `cirq-pconverge-all` | cirq | opt_level+topology | converge | all | 42 | CORE+EXTENDED | 337 | 1 | 337 | 301 | 36 |
| `cirq-pconverge-grid` | cirq | opt_level | converge | grid | 42 | CORE+EXTENDED | 337 | 1 | 337 | 301 | 36 |
| `cirq-pconverge-line` | cirq | opt_level+topology | converge | line | 42 | CORE+EXTENDED | 337 | 1 | 337 | 301 | 36 |
| `kirin-fixpoint` | kirin | default | default | grid | 42 | CORE+EXTENDED | 337 | 3 | 1011 | 759 | 252 |
| `pennylane-grid-ext` | pennylane | default | default | grid | 42 | EXTENDED | 161 | 1 | 161 | 126 | 35 |
| `qiskit-L0-all-s1` | qiskit | opt_level+topology+seed | 0 | all | 1 | CORE+EXTENDED | 337 | 1 | 337 | 326 | 11 |
| `qiskit-L0-all-s2` | qiskit | opt_level+topology+seed | 0 | all | 2 | CORE+EXTENDED | 337 | 1 | 337 | 326 | 11 |
| `qiskit-L0-all-s42` | qiskit | opt_level+topology | 0 | all | 42 | CORE+EXTENDED | 337 | 1 | 337 | 326 | 11 |
| `qiskit-L0-grid-s1` | qiskit | opt_level+seed | 0 | grid | 1 | CORE+EXTENDED | 337 | 1 | 337 | 326 | 11 |
| `qiskit-L0-grid-s2` | qiskit | opt_level+seed | 0 | grid | 2 | CORE+EXTENDED | 337 | 1 | 337 | 326 | 11 |
| `qiskit-L0-grid-s42` | qiskit | opt_level | 0 | grid | 42 | CORE+EXTENDED | 337 | 1 | 337 | 326 | 11 |
| `qiskit-L0-line-s1` | qiskit | opt_level+topology+seed | 0 | line | 1 | CORE+EXTENDED | 337 | 1 | 337 | 326 | 11 |
| `qiskit-L0-line-s2` | qiskit | opt_level+topology+seed | 0 | line | 2 | CORE+EXTENDED | 337 | 1 | 337 | 326 | 11 |
| `qiskit-L0-line-s42` | qiskit | opt_level+topology | 0 | line | 42 | CORE+EXTENDED | 337 | 1 | 337 | 326 | 11 |
| `qiskit-L1-all-s1` | qiskit | opt_level+topology+seed | 1 | all | 1 | CORE+EXTENDED | 337 | 1 | 337 | 326 | 11 |
| `qiskit-L1-all-s2` | qiskit | opt_level+topology+seed | 1 | all | 2 | CORE+EXTENDED | 337 | 1 | 337 | 326 | 11 |
| `qiskit-L1-all-s42` | qiskit | opt_level+topology | 1 | all | 42 | CORE+EXTENDED | 337 | 1 | 337 | 326 | 11 |
| `qiskit-L1-grid-s1` | qiskit | opt_level+seed | 1 | grid | 1 | CORE+EXTENDED | 337 | 1 | 337 | 326 | 11 |
| `qiskit-L1-grid-s2` | qiskit | opt_level+seed | 1 | grid | 2 | CORE+EXTENDED | 337 | 1 | 337 | 326 | 11 |
| `qiskit-L1-grid-s42` | qiskit | opt_level | 1 | grid | 42 | CORE+EXTENDED | 337 | 1 | 337 | 326 | 11 |
| `qiskit-L1-line-s1` | qiskit | opt_level+topology+seed | 1 | line | 1 | CORE+EXTENDED | 337 | 1 | 337 | 326 | 11 |
| `qiskit-L1-line-s2` | qiskit | opt_level+topology+seed | 1 | line | 2 | CORE+EXTENDED | 337 | 1 | 337 | 326 | 11 |
| `qiskit-L1-line-s42` | qiskit | opt_level+topology | 1 | line | 42 | CORE+EXTENDED | 337 | 1 | 337 | 326 | 11 |
| `qiskit-L2-all-s1` | qiskit | topology+seed | 2 | all | 1 | CORE+EXTENDED | 337 | 1 | 337 | 326 | 11 |
| `qiskit-L2-all-s2` | qiskit | topology+seed | 2 | all | 2 | CORE+EXTENDED | 337 | 1 | 337 | 326 | 11 |
| `qiskit-L2-all-s42` | qiskit | topology | 2 | all | 42 | CORE+EXTENDED | 337 | 1 | 337 | 326 | 11 |
| `qiskit-L2-grid-s1` | qiskit | seed | 2 | grid | 1 | CORE+EXTENDED | 337 | 1 | 337 | 326 | 11 |
| `qiskit-L2-grid-s2` | qiskit | seed | 2 | grid | 2 | CORE+EXTENDED | 337 | 1 | 337 | 326 | 11 |
| `qiskit-L2-grid-s42-ext` | qiskit | default | 2 | grid | 42 | EXTENDED | 161 | 3 | 483 | 450 | 33 |
| `qiskit-L2-line-s1` | qiskit | topology+seed | 2 | line | 1 | CORE+EXTENDED | 337 | 1 | 337 | 326 | 11 |
| `qiskit-L2-line-s2` | qiskit | topology+seed | 2 | line | 2 | CORE+EXTENDED | 337 | 1 | 337 | 326 | 11 |
| `qiskit-L2-line-s42` | qiskit | topology | 2 | line | 42 | CORE+EXTENDED | 337 | 1 | 337 | 326 | 11 |
| `qiskit-L3-all-s1` | qiskit | opt_level+topology+seed | 3 | all | 1 | CORE+EXTENDED | 337 | 1 | 337 | 326 | 11 |
| `qiskit-L3-all-s2` | qiskit | opt_level+topology+seed | 3 | all | 2 | CORE+EXTENDED | 337 | 1 | 337 | 326 | 11 |
| `qiskit-L3-all-s42` | qiskit | opt_level+topology | 3 | all | 42 | CORE+EXTENDED | 337 | 1 | 337 | 326 | 11 |
| `qiskit-L3-grid-s1` | qiskit | opt_level+seed | 3 | grid | 1 | CORE+EXTENDED | 337 | 1 | 337 | 326 | 11 |
| `qiskit-L3-grid-s2` | qiskit | opt_level+seed | 3 | grid | 2 | CORE+EXTENDED | 337 | 1 | 337 | 326 | 11 |
| `qiskit-L3-grid-s42` | qiskit | opt_level | 3 | grid | 42 | CORE+EXTENDED | 337 | 1 | 337 | 326 | 11 |
| `qiskit-L3-line-s1` | qiskit | opt_level+topology+seed | 3 | line | 1 | CORE+EXTENDED | 337 | 1 | 337 | 326 | 11 |
| `qiskit-L3-line-s2` | qiskit | opt_level+topology+seed | 3 | line | 2 | CORE+EXTENDED | 337 | 1 | 337 | 326 | 11 |
| `qiskit-L3-line-s42` | qiskit | opt_level+topology | 3 | line | 42 | CORE+EXTENDED | 337 | 1 | 337 | 326 | 11 |
| `v1` | bqskit | default | 1 | grid | 42 | CORE | 176 | 3 | 528 | 432 | 96 |
| `v1` | cirq | default | 1 | grid | 42 | CORE | 176 | 3 | 528 | 507 | 21 |
| `v1` | pennylane | default | default | grid | 42 | CORE | 176 | 3 | 528 | 486 | 42 |
| `v1` | qiskit | default | 2 | grid | 42 | CORE | 176 | 3 | 528 | 528 | 0 |
