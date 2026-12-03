"""Check the case definition of the merged log and write the run table (issue #3).

    python paper1/scripts/check_cases.py

A case is one compilation of one circuit by one toolchain under one configuration
in one repetition. This script asserts that the merged log's ``case_id`` is such a
key, that the log holds no memory repetitions, and that Kirin comes from one run
only. It then writes

- paper1/outputs/tables/runs.csv            one row per (run, toolchain)
- paper1/outputs/tables/rep_variability.csv pass-sequence changes across repetitions

and exits with status 1 if any check fails. See paper1/docs/case_definition.md.

Two key attributes named in issue #3 are not columns of event_log.csv:
- device_qubits is a fixed function of topology and num_qubits (run_all.device()),
  so it cannot change the uniqueness result and is not checked here;
- mem_traced is dropped by merge_logs.py, which also drops the memory repetitions;
  check_no_memory_reps() tests that consequence instead.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pandas as pd  # noqa: E402
from load_log import ROOT, load_log  # noqa: E402

OUT = os.path.join(ROOT, "paper1", "outputs", "tables")
KEY = ["run", "toolchain", "circuit_id", "topology", "opt_level", "seed", "rep"]
CASE_CONSTANT = KEY + ["run_token", "num_qubits", "selection_tier", "status"]
# default configuration of each toolchain (README; research_questions.md, D1)
DEFAULTS = {"qiskit": ("2", "grid", "42"), "cirq": ("1", "grid", "42"),
            "bqskit": ("1", "grid", "42"), "pennylane": ("default", "grid", "42"),
            "kirin": ("default", "grid", "42")}
TIMING_COMPILATIONS = 18_947  # README: 18,947 timing compilations + 1,363 memory repetitions

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))


def as_tuples(ev):
    """One pass sequence per case as plain Python tuples (works on pandas 2 and 3)."""
    s = ev.groupby("case_id", sort=False)["activity"].agg(list)
    return pd.Series([tuple(v) for v in s], index=s.index, dtype=object)


def check_key(log, cases):
    n_out = log[log.phase == "outcome"].case_id.value_counts()
    check("every case has exactly one outcome event",
          n_out.max() == 1 and set(n_out.index) == set(log.case_id.unique()),
          f"{len(n_out):,} outcome events for {log.case_id.nunique():,} cases")
    varying = log.groupby("case_id")[CASE_CONSTANT].nunique(dropna=False).max()
    varying = varying[varying > 1]
    check("case attributes are constant within a case", varying.empty,
          "varying: " + ", ".join(varying.index) if len(varying) else ", ".join(CASE_CONSTANT))
    expected = (cases.run + "/" + cases.toolchain + "__" + cases.circuit_id
                + "__r" + cases.rep.astype(str))
    bad = cases.case_id[expected != cases.case_id]
    check("case_id == <run>/<toolchain>__<circuit_id>__r<rep>", bad.empty,
          f"{len(bad)} mismatches, e.g. {list(bad[:3])}" if len(bad) else "")
    dup = cases.duplicated(KEY, keep=False)
    check("each case_id maps to exactly one (" + ", ".join(KEY) + ") and back",
          not dup.any() and cases.case_id.is_unique,
          f"{int(dup.sum())} cases share a key" if dup.any() else f"{len(cases):,} keys")
    check("run_token is unique per case", cases.run_token.is_unique)
    cfg = cases.groupby(["run", "toolchain"])[["opt_level", "topology", "seed"]].nunique()
    many = cfg[(cfg > 1).any(axis=1)]
    check("each run holds one configuration per toolchain", many.empty,
          f"{len(cfg)} (run, toolchain) pairs" if many.empty else str(list(many.index)))


def check_no_memory_reps(log, cases):
    check("number of cases equals the README's timing compilations",
          len(cases) == TIMING_COMPILATIONS, f"{len(cases):,} vs {TIMING_COMPILATIONS:,}")
    check("mem_peak_bytes is empty in every event (it is filled only for memory repetitions)",
          log.mem_peak_bytes.isna().all(), f"{int(log.mem_peak_bytes.notna().sum()):,} filled")
    # where rep > 0 occurs, every circuit has the same complete set 0..n-1 of repetitions
    bad = []
    multi = cases[cases.run.isin(cases.run[cases.rep > 0].unique())]
    for (run, tc), d in multi.groupby(["run", "toolchain"]):
        reps = d.groupby("circuit_id").rep.agg(lambda s: tuple(sorted(s)))
        if reps.nunique() != 1 or reps.iloc[0] != tuple(range(len(reps.iloc[0]))):
            bad.append(f"{run}/{tc}")
        if tuple(d[["opt_level", "topology", "seed"]].iloc[0]) != DEFAULTS[tc]:
            bad.append(f"{run}/{tc} (not a default configuration)")
    check("repetitions > 0 occur only in default runs, complete for every circuit",
          not bad, ", ".join(bad) or "runs with repetitions: " + ", ".join(sorted(multi.run.unique())))


def check_kirin(cases):
    runs = sorted(cases.run[cases.toolchain == "kirin"].unique())
    check("all Kirin cases come from kirin-fixpoint (no Kirin v1 events)",
          runs == ["kirin-fixpoint"], f"Kirin runs: {runs}")


def run_table(cases):
    def varies(row):
        d = DEFAULTS[row.toolchain]
        f = [n for n, v, dv in zip(("opt_level", "topology", "seed"),
                                   (row.opt_level, row.topology, row.seed), d) if v != dv]
        return "+".join(f) if f else "default"

    t = (cases.groupby(["run", "toolchain"])
         .agg(opt_level=("opt_level", "first"), topology=("topology", "first"),
              seed=("seed", "first"),
              circuit_set=("selection_tier", lambda s: "+".join(sorted(s.unique()))),
              circuits=("circuit_id", "nunique"), repetitions=("rep", "nunique"),
              cases=("case_id", "size"), ok=("status", lambda s: int((s == "ok").sum())))
         .reset_index())
    t["failed"] = t.cases - t.ok
    t.insert(2, "varies", t.apply(varies, axis=1))
    return t


def rep_variability(log, cases):
    """Per default run and toolchain: do pass sequences change across repetitions?"""
    multi = cases[cases.run.isin(cases.run[cases.rep > 0].unique())]
    ok = multi[multi.status == "ok"]
    ev = log[(log.phase != "outcome") & log.case_id.isin(ok.case_id)]
    seq = as_tuples(ev.sort_values(["case_id", "event_index"], kind="stable"))
    ok = ok.assign(seq=ok.case_id.map(seq))
    rows = []
    for (run, tc), d in multi.groupby(["run", "toolchain"]):
        n_rep = d.rep.nunique()
        o = ok[(ok.run == run) & (ok.toolchain == tc)]
        per = o.groupby("circuit_id").agg(n=("seq", "size"),
                                          variants=("seq", lambda s: len(set(s))))
        full = per[per.n == n_rep]
        status_varies = int((d.groupby("circuit_id").status.nunique() > 1).sum())
        rows.append({"run": run, "toolchain": tc, "repetitions": n_rep,
                     "circuits": d.circuit_id.nunique(), "ok_in_all_reps": len(full),
                     "sequence_changes": int((full.variants > 1).sum()),
                     "status_changes": status_varies,
                     "changing_circuits": " ".join(sorted(full.index[full.variants > 1]))})
    return pd.DataFrame(rows)


def main():
    log = load_log()
    cases = (log[log.phase == "outcome"]
             .drop_duplicates("case_id")[["case_id"] + CASE_CONSTANT].reset_index(drop=True))
    check_key(log, cases)
    check_no_memory_reps(log, cases)
    check_kirin(cases)

    os.makedirs(OUT, exist_ok=True)
    runs = run_table(cases)
    runs.to_csv(os.path.join(OUT, "runs.csv"), index=False)
    rv = rep_variability(log, cases)
    rv.to_csv(os.path.join(OUT, "rep_variability.csv"), index=False)

    print("| Check | Result | Detail |\n|---|---|---|")
    for name, ok, detail in RESULTS:
        print(f"| {name} | {'✓' if ok else '✗ FAIL'} | {detail} |")
    print(f"\nRun table: {runs.run.nunique()} runs, {len(runs)} (run, toolchain) rows, "
          f"{runs.cases.sum():,} cases -> paper1/outputs/tables/runs.csv")
    print("\nRepetitions (default runs; sequences of compilations that are ok in every repetition):")
    print(rv.drop(columns="changing_circuits").to_string(index=False))
    for _, r in rv[rv.sequence_changes > 0].iterrows():
        print(f"  {r.run}/{r.toolchain}: {r.changing_circuits}")
    print("\nStatus by toolchain:")
    print(pd.crosstab(cases.toolchain, cases.status, margins=True).to_string())
    sys.exit(0 if all(ok for _, ok, _ in RESULTS) else 1)


if __name__ == "__main__":
    main()
