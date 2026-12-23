"""Check the case definition of the merged log and write the run table (issue #3).

    python paper1/scripts/check_cases.py

A case is one compilation of one circuit by one toolchain under one configuration
in one repetition. Its key has nine attributes: run, toolchain, circuit_id,
topology, opt_level, seed, rep (columns of event_log.csv) and device_qubits,
mem_traced (attributes of the compilation objects in event_log.ocel.sqlite, which
merge_logs.py copies from the run folders' cases.csv).

The script asserts that every key value is present, that case_id is a unique key,
that the OCEL compilation objects agree with the CSV, that the log holds no memory
repetitions, and that Kirin comes from one run only. It then writes

- paper1/outputs/tables/runs.csv            one row per (run, toolchain)
- paper1/outputs/tables/rep_variability.csv leaf-view sequence changes across repetitions

and exits with status 1 if any check fails. See paper1/docs/case_definition.md.
The OCEL file is in Git LFS:
    git lfs pull --include="results/merged_v2/event_log.ocel.sqlite"
"""
import os
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pandas as pd  # noqa: E402
from load_log import ROOT, load_log  # noqa: E402
from traces import make_trace  # noqa: E402

sys.path.insert(0, ROOT)
from run_all import device  # noqa: E402  (the function the runs used; stdlib only)

OUT = os.path.join(ROOT, "paper1", "outputs", "tables")
OCEL = os.environ.get("QCM_OCEL",
                      os.path.join(ROOT, "results", "merged_v2", "event_log.ocel.sqlite"))
LOG_KEY = ["run", "toolchain", "circuit_id", "topology", "opt_level", "seed", "rep"]
OCEL_KEY = ["device_qubits", "mem_traced"]
KEY = LOG_KEY + OCEL_KEY
CASE_CONSTANT = LOG_KEY + ["run_token", "num_qubits", "selection_tier", "status"]
SHARED = ["run", "opt_level", "seed", "rep", "topology"]  # in both the CSV and the OCEL
# default configuration of each toolchain (README; research_questions.md, D1)
DEFAULTS = {"qiskit": ("2", "grid", "42"), "cirq": ("1", "grid", "42"),
            "bqskit": ("1", "grid", "42"), "pennylane": ("default", "grid", "42"),
            "kirin": ("default", "grid", "42")}
TIMING_COMPILATIONS = 18_947  # README: 18,947 timing compilations + 1,363 memory repetitions


def missing(s):
    """Missing or empty: NaN/NA, or a string that is blank."""
    return s.isna() | s.astype("string").str.strip().eq("").fillna(False)


def as_int(s, name):
    x = pd.to_numeric(s, errors="raise")
    if (x.dropna() % 1 != 0).any():
        raise ValueError(f"OCEL {name} has non-integer values")
    return x.astype("Int64")


def load_ocel_cases(path=OCEL):
    """The compilation objects of the OCEL file, one row per case_id."""
    if not os.path.exists(path):
        raise SystemExit(f"OCEL file not found: {path}")
    with open(path, "rb") as fh:
        if fh.read(40).startswith(b"version https://git-lfs"):
            raise SystemExit(f"{path} is a Git LFS pointer; run: git lfs pull "
                             '--include="results/merged_v2/event_log.ocel.sqlite"')
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        o = pd.read_sql("SELECT ocel_id AS case_id, " + ", ".join(SHARED + OCEL_KEY)
                        + " FROM object_Compilation", con)
    finally:
        con.close()
    for c in ["case_id", "run", "opt_level", "seed", "topology"]:
        o[c] = o[c].astype("string")
    o["rep"] = as_int(o["rep"], "rep")
    o["device_qubits"] = as_int(o["device_qubits"], "device_qubits")
    o["mem_traced"] = o["mem_traced"].map({0: False, 1: True}).astype("boolean")
    return o


def case_table(log, ocel):
    cases = (log[log.phase == "outcome"]
             .drop_duplicates("case_id")[["case_id"] + CASE_CONSTANT].reset_index(drop=True))
    return cases.merge(ocel[["case_id"] + OCEL_KEY].drop_duplicates("case_id"),
                       on="case_id", how="left")


def check_missing(log, ocel):
    res = []
    bad = {c: int(missing(log[c]).sum()) for c in ["case_id"] + CASE_CONSTANT}
    bad = {c: n for c, n in bad.items() if n}
    res.append(("no missing value in case_id or any key column, in any event", not bad,
                ", ".join(f"{c}: {n:,}" for c, n in bad.items())
                or f"{len(CASE_CONSTANT) + 1} columns x {len(log):,} events"))
    bad = {c: int(missing(ocel[c]).sum()) for c in ["case_id"] + SHARED + OCEL_KEY}
    bad = {c: n for c, n in bad.items() if n}
    res.append(("no missing value in the OCEL compilation objects", not bad,
                ", ".join(f"{c}: {n:,}" for c, n in bad.items()) or f"{len(ocel):,} objects"))
    return res


def check_key(log, cases):
    res = []
    n_out = log[log.phase == "outcome"].case_id.value_counts()
    res.append(("every case has exactly one outcome event",
                n_out.max() == 1 and set(n_out.index) == set(log.case_id.unique()),
                f"{len(n_out):,} outcome events for {log.case_id.nunique():,} cases"))
    varying = log.groupby("case_id")[CASE_CONSTANT].nunique(dropna=False).max()
    varying = varying[varying > 1]
    res.append(("case attributes are constant within a case", varying.empty,
                "varying: " + ", ".join(varying.index) if len(varying) else ", ".join(CASE_CONSTANT)))
    expected = (cases.run + "/" + cases.toolchain + "__" + cases.circuit_id
                + "__r" + cases.rep.astype("string"))
    bad = cases.case_id[(expected != cases.case_id).fillna(True)]
    res.append(("case_id == <run>/<toolchain>__<circuit_id>__r<rep>", bad.empty,
                f"{len(bad)} mismatches, e.g. {list(bad[:3])}" if len(bad) else ""))
    dup = cases.duplicated(KEY, keep=False)
    res.append(("each case_id maps to exactly one (" + ", ".join(KEY) + ") and back",
                not dup.any() and cases.case_id.is_unique and not cases[KEY].isna().any().any(),
                f"{int(dup.sum())} cases share a key" if dup.any() else f"{len(cases):,} keys"))
    res.append(("run_token is unique per case", cases.run_token.is_unique, ""))
    cfg = cases.groupby(["run", "toolchain"])[["opt_level", "topology", "seed"]].nunique()
    many = cfg[(cfg > 1).any(axis=1)]
    res.append(("each run holds one configuration per toolchain", many.empty,
                f"{len(cfg)} (run, toolchain) pairs" if many.empty else str(list(many.index))))
    return res


def check_ocel(cases, ocel):
    res = []
    counts = ocel.case_id.value_counts()
    same = set(ocel.case_id) == set(cases.case_id)
    res.append(("the OCEL has exactly one compilation object per case, and no others",
                same and counts.max() == 1,
                f"{len(ocel):,} objects for {len(cases):,} cases"))
    m = cases.merge(ocel[["case_id"] + SHARED], on="case_id", suffixes=("", "_ocel"))
    diff = {c: int((m[c].astype("string") != m[c + "_ocel"].astype("string")).fillna(True).sum())
            for c in SHARED}
    diff = {c: n for c, n in diff.items() if n}
    res.append(("OCEL run, opt_level, seed, rep and topology equal the CSV", not diff,
                ", ".join(f"{c}: {n:,} differ" for c, n in diff.items())))
    want = [device(int(n), t)["num_qubits"] if pd.notna(n) and pd.notna(t) else None
            for n, t in zip(cases.num_qubits, cases.topology)]
    bad = int((cases.device_qubits != pd.array(want, dtype="Int64")).fillna(True).sum())
    res.append(("device_qubits equals run_all.device(num_qubits, topology)", bad == 0,
                f"{bad:,} differ" if bad else f"{cases.device_qubits.nunique()} distinct sizes"))
    n_mem = int(cases.mem_traced.fillna(True).sum())
    res.append(("mem_traced is False for every case (no memory repetitions)", n_mem == 0,
                f"{n_mem:,} not False" if n_mem else f"{len(cases):,} cases"))
    return res


def check_no_memory_reps(log, cases):
    """Supporting evidence from the CSV alone (the direct check is mem_traced above)."""
    res = [("number of cases equals the README's timing compilations",
            len(cases) == TIMING_COMPILATIONS, f"{len(cases):,} vs {TIMING_COMPILATIONS:,}"),
           ("mem_peak_bytes is empty in every event (it is filled only for memory repetitions)",
            bool(log.mem_peak_bytes.isna().all()),
            f"{int(log.mem_peak_bytes.notna().sum()):,} filled")]
    bad = []
    multi = cases[cases.run.isin(cases.run[cases.rep > 0].unique())]
    for (run, tc), d in multi.groupby(["run", "toolchain"]):
        reps = d.groupby("circuit_id").rep.agg(lambda s: tuple(sorted(s)))
        if reps.nunique() != 1 or reps.iloc[0] != tuple(range(len(reps.iloc[0]))):
            bad.append(f"{run}/{tc}")
        if tuple(d[["opt_level", "topology", "seed"]].iloc[0]) != DEFAULTS[tc]:
            bad.append(f"{run}/{tc} (not a default configuration)")
    res.append(("repetitions > 0 occur only in default runs, complete for every circuit",
                not bad, ", ".join(bad) or "runs with repetitions: "
                + ", ".join(sorted(multi.run.unique()))))
    return res


def check_kirin(cases):
    runs = sorted(cases.run[cases.toolchain == "kirin"].unique())
    return [("all Kirin cases come from kirin-fixpoint (no Kirin v1 events)",
             runs == ["kirin-fixpoint"], f"Kirin runs: {runs}")]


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


def leaf_sequences(log, case_ids):
    """Leaf-view activity sequence per case (#4: variants are computed on the leaf view)."""
    leaf = make_trace(log[log.case_id.isin(case_ids)], "leaf")
    s = leaf.groupby("case_id", sort=False)["activity"].agg(list)
    return pd.Series([tuple(v) for v in s], index=s.index, dtype=object)


def rep_variability(log, cases):
    """Per default run and toolchain: does the leaf-view sequence change across repetitions?"""
    multi = cases[cases.run.isin(cases.run[cases.rep > 0].unique())]
    ok = multi[multi.status == "ok"]
    ok = ok.assign(seq=ok.case_id.map(leaf_sequences(log, ok.case_id)))
    ok = ok.assign(seq=ok.seq.where(ok.seq.notna(), other=pd.Series([()] * len(ok), index=ok.index)))
    rows = []
    for (run, tc), d in multi.groupby(["run", "toolchain"]):
        n_rep = d.rep.nunique()
        o = ok[(ok.run == run) & (ok.toolchain == tc)]
        per = o.groupby("circuit_id").agg(n=("seq", "size"),
                                          variants=("seq", lambda s: len(set(s))))
        full = per[per.n == n_rep]
        changing = sorted(full.index[full.variants > 1])
        diffs, rep0_alone = [], 0
        for cid in changing:
            c = o[o.circuit_id == cid].set_index("rep").seq
            lens = c.map(len)
            diffs.append(int(lens.max() - lens.min()))
            rep0_alone += int((c.drop(index=0) != c.loc[0]).all())
        rows.append({"run": run, "toolchain": tc, "repetitions": n_rep,
                     "circuits": d.circuit_id.nunique(), "ok_in_all_reps": len(full),
                     "sequence_changes": len(changing),
                     "length_difference": f"{min(diffs)}-{max(diffs)}" if diffs else "",
                     "rep0_differs_from_all_others": rep0_alone,
                     "status_changes": int((d.groupby("circuit_id").status.nunique() > 1).sum()),
                     "changing_circuits": " ".join(changing)})
    return pd.DataFrame(rows)


def run_checks(log, ocel):
    cases = case_table(log, ocel)
    results = (check_missing(log, ocel) + check_key(log, cases) + check_ocel(cases, ocel)
               + check_no_memory_reps(log, cases) + check_kirin(cases))
    return cases, results


def main():
    log = load_log()
    ocel = load_ocel_cases()
    cases, results = run_checks(log, ocel)

    os.makedirs(OUT, exist_ok=True)
    runs = run_table(cases)
    runs.to_csv(os.path.join(OUT, "runs.csv"), index=False)
    rv = rep_variability(log, cases)
    rv.to_csv(os.path.join(OUT, "rep_variability.csv"), index=False)

    print("| Check | Result | Detail |\n|---|---|---|")
    for name, ok, detail in results:
        print(f"| {name} | {'✓' if ok else '✗ FAIL'} | {detail} |")
    print(f"\nRun table: {runs.run.nunique()} runs, {len(runs)} (run, toolchain) rows, "
          f"{runs.cases.sum():,} cases -> paper1/outputs/tables/runs.csv")
    print("\nRepetitions (default runs; leaf-view sequences of compilations ok in every repetition):")
    print(rv.drop(columns="changing_circuits").to_string(index=False))
    for _, r in rv[rv.sequence_changes > 0].iterrows():
        print(f"  {r.run}/{r.toolchain}: {r.changing_circuits}")
    print("\nStatus by toolchain:")
    print(pd.crosstab(cases.toolchain, cases.status, margins=True).to_string())
    sys.exit(0 if all(ok for _, ok, _ in results) else 1)


if __name__ == "__main__":
    main()
