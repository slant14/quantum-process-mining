"""Negative tests for check_cases.py: break the data on purpose, expect the check to fail.

    python paper1/scripts/test_check_cases.py

Each test changes a few values in place, runs all checks, verifies that the named
check fails, and restores the values. Exits with status 1 if a check does not catch
its fault, or if a check fails on the unchanged data.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pandas as pd  # noqa: E402
import check_cases as cc  # noqa: E402
from load_log import load_log  # noqa: E402

MISSING = "no missing value in case_id or any key column, in any event"
OCEL_MISSING = "no missing value in the OCEL compilation objects"
UNIQUE = "each case_id maps to exactly one ("
CONSTANT = "case attributes are constant within a case"
ONE_OBJECT = "the OCEL has exactly one compilation object per case, and no others"
DEVICE = "device_qubits equals run_all.device(num_qubits, topology)"
MEM = "mem_traced is False for every case (no memory repetitions)"
REPS = "repetitions > 0 occur only in default runs, complete for every circuit"
KIRIN = "all Kirin cases come from kirin-fixpoint (no Kirin v1 events)"


def failed(log, ocel):
    _, results = cc.run_checks(log, ocel)
    return [name for name, ok, _ in results if not ok]


def mutate(frame, rows, col, value):
    """Set frame.loc[rows, col] = value; return a function that restores it."""
    old = frame.loc[rows, col].copy()
    frame.loc[rows, col] = value
    return lambda: frame.__setitem__(col, frame[col].mask(frame.index.isin(rows), old.reindex(frame.index)))


def main():
    log, ocel = load_log(), cc.load_ocel_cases()
    case = "qiskit-L3-all-s1/qiskit__qft_indep_n008__r0"
    rows = log.index[log.case_id == case]
    other_case = "qiskit-L3-all-s1/qiskit__qft_indep_n010__r0"
    other = log.index[log.case_id == other_case]
    orow = ocel.index[ocel.case_id == case]
    tests = [
        # (description, frame, rows, column, value, checks that must fail), or
        # (description, [(frame, rows, column, value), ...], checks that must fail)
        ("seed removed from a whole case", log, rows, "seed", pd.NA, [MISSING, UNIQUE]),
        ("seed set to an empty string in a whole case", log, rows, "seed", "", [MISSING]),
        ("run_token removed from a whole case", log, rows, "run_token", pd.NA, [MISSING]),
        ("seed changes inside one case", log, rows[:1], "seed", "42", [CONSTANT]),
        ("two cases share a key (circuit_id and device_qubits copied)",
         [(log, other, "circuit_id", "qft_indep_n008"),
          (ocel, ocel.index[ocel.case_id == other_case], "device_qubits", 8)], [UNIQUE]),
        ("rep 1 in a factor run", log, rows, "rep", 1, [REPS]),
        ("a Kirin case in v1", log, log.index[log.case_id == "kirin-fixpoint/kirin__qft_indep_n008__r0"],
         "run", "v1", [KIRIN]),
        ("OCEL device_qubits wrong", ocel, orow, "device_qubits", 99, [DEVICE]),
        ("OCEL device_qubits missing", ocel, orow, "device_qubits", pd.NA, [OCEL_MISSING, DEVICE]),
        ("OCEL mem_traced True (a memory repetition)", ocel, orow, "mem_traced", True, [MEM]),
        ("OCEL mem_traced missing", ocel, orow, "mem_traced", pd.NA, [OCEL_MISSING, MEM]),
        ("OCEL object for another case_id", ocel, orow, "case_id", "x/y__z__r0", [ONE_OBJECT]),
    ]
    baseline = failed(log, ocel)
    ok_all = not baseline
    print(f"| Fault | Expected to fail | Caught |\n|---|---|---|\n"
          f"| none (unchanged data) | – | {'✓ all pass' if not baseline else '✗ ' + str(baseline)} |")
    for t in tests:
        desc, expect = t[0], t[-1]
        steps = t[1] if len(t) == 3 else [t[1:5]]
        restores = [mutate(*step) for step in steps]
        try:
            got = failed(log, ocel)
        finally:
            for restore in reversed(restores):
                restore()
        hit = all(any(g.startswith(e) for g in got) for e in expect)
        ok_all &= hit
        print(f"| {desc} | {'; '.join(e.rstrip(' (') for e in expect)} | "
              f"{'✓' if hit else '✗ got ' + str(got)} |")
    assert not failed(log, ocel), "data not restored"
    sys.exit(0 if ok_all else 1)


if __name__ == "__main__":
    main()
