"""Paper 1 activity identities and event-level trace views (issue #4)."""

import argparse
from pathlib import Path

import pandas as pd


VIEWS = ("full", "leaf", "top")
TABLE = Path(__file__).resolve().parents[1] / "outputs/tables/activity_vocabulary.csv"
IDENTITY = ["toolchain", "activity_native", "activity_module"]


def _activity_labels(identities):
    """Resolve names before filtering by phase, view or analysis cohort."""
    labels = identities.drop_duplicates().copy()
    native = labels["activity_native"]
    kirin = labels["toolchain"].eq("kirin")
    ambiguous = labels.duplicated(["toolchain", "activity_native"], keep=False)
    # Keep both release-era Fold identities stable even in a single-case subset.
    qualify = ambiguous | (kirin & native.eq("Fold"))
    module = labels["activity_module"].astype("string")
    if (qualify & (module.isna() | module.eq(""))).any():
        raise ValueError("An ambiguous activity has no identifying activity_module")
    labels["activity"] = native.mask(qualify, module + "." + native)
    if labels.duplicated(["toolchain", "activity"]).any():
        raise ValueError("A qualified activity collides with another activity label")
    rules = native.where(kirin).astype("string").str.extract(
        r"^Fixpoint\[([^\[\]]+)\]$", expand=False
    )
    labels["fixpoint_rules"] = rules
    labels["activity_base"] = labels["activity"].mask(rules.notna(), "Fixpoint")
    return labels


def _ordered_events(df):
    events = df.copy(deep=False)
    if "activity_native" not in events:
        events = events.rename(columns={"activity": "activity_native"})
    else:
        events = events.drop(columns=["activity", "activity_base", "fixpoint_rules"],
                             errors="ignore")
    required = [*IDENTITY, "case_id", "event_index", "phase", "nesting_depth", "parent_activity"]
    missing = set(required).difference(events.columns)
    if missing:
        raise ValueError(f"Missing event columns: {', '.join(sorted(missing))}")
    for key in ("case_id", "toolchain", "activity_native"):
        if (events[key].isna() | events[key].eq("")).any():
            raise ValueError(f"Missing {key}")
    if not events["phase"].isin(["load", "compile", "outcome"]).all():
        raise ValueError("Expected phase to be load, compile or outcome")
    for key in ("event_index", "nesting_depth"):
        values = pd.to_numeric(events[key], errors="raise").astype("Int64")
        if values.isna().any() or values.lt(0).any():
            raise ValueError(f"Expected nonnegative integers for {key}")
        events[key] = values
    if events.duplicated(["case_id", "event_index"]).any():
        raise ValueError("Duplicate (case_id, event_index) makes trace order ambiguous")

    labels = _activity_labels(events[IDENTITY])
    events = events.merge(labels, on=IDENTITY, how="left", validate="many_to_one")
    return events.sort_values(["case_id", "event_index"], ignore_index=True)


def _view_masks(events):
    full = events["phase"].eq("compile")
    passes = events.loc[full, ["case_id", "toolchain", "nesting_depth",
                               "activity_native", "parent_activity"]]
    following = passes.shift(-1)
    same_case = passes["case_id"].eq(following["case_id"])
    deeper = following["nesting_depth"].gt(passes["nesting_depth"])

    # Kirin's tracer pushes Pass frames only. CFGCompactify can itself call
    # CompactifyRegion's fixpoint, so these rewrite rounds share a logged depth.
    # The pinned AggressiveUnroll calls the inner chain only through this path.
    cfg_child = (
        passes["toolchain"].eq("kirin")
        & passes["parent_activity"].eq("AggressiveUnroll")
        & following["parent_activity"].eq("AggressiveUnroll")
        & passes["nesting_depth"].eq(following["nesting_depth"])
        & passes["activity_native"].eq("Fixpoint[CFGCompactify]")
        & following["activity_native"].eq("Fixpoint[DeadBlock+DuplicatedBranch+SkipBlock+CFGEdge]")
    )
    has_child = (same_case & (deeper | cfg_child)).fillna(False)
    leaf = (~has_child).reindex(events.index, fill_value=False)
    return {"full": full, "leaf": leaf, "top": full & events["nesting_depth"].eq(0)}


def make_trace(df, view):
    """Return compile events in (case_id, event_index) order.

    Views are full (all), leaf (no observed children) and top (depth zero).
    Supply complete cases before filtering individual passes. All source attributes
    survive, with activity_native retaining the recorded name and activity holding
    the model label. A case with no selected events contributes zero rows.
    """
    if view not in VIEWS:
        raise ValueError(f"Unknown trace view {view!r}; choose from {VIEWS}")
    events = _ordered_events(df)
    return events.loc[_view_masks(events)[view]].reset_index(drop=True)


def activity_vocabulary(df):
    """Count every logged identity, including load events and case outcomes."""
    events = _ordered_events(df)
    counts = events.assign(n_load=events["phase"].eq("load"),
                           n_outcome=events["phase"].eq("outcome"),
                           **{f"n_{v}": mask for v, mask in _view_masks(events).items()})
    keys = ["toolchain", "activity", "activity_module", "activity_native"]
    groups = counts.groupby(keys, sort=True, observed=True, dropna=False)
    totals = groups[["n_load", "n_outcome", "n_full", "n_leaf", "n_top"]].sum()
    totals.insert(0, "n_events", groups.size())
    totals["views"] = [
        "|".join(view for view, n in zip(VIEWS, row) if n) or "none"
        for row in totals[["n_full", "n_leaf", "n_top"]].itertuples(index=False, name=None)
    ]
    return totals.reset_index()


def main():
    if __package__:
        from .load_log import load_log
    else:
        from load_log import load_log

    parser = argparse.ArgumentParser(description="Build the Paper 1 activity vocabulary")
    parser.add_argument("--log", type=Path, help="merged event_log.csv (default: Paper 1 loader)")
    parser.add_argument("--output", type=Path, default=TABLE, help="destination CSV")
    args = parser.parse_args()
    table = activity_vocabulary(load_log(csv_path=args.log, cache=False))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    table.to_csv(args.output, index=False, lineterminator="\n")
    print(f"{len(table):,} identities, {table['n_events'].sum():,} events -> {args.output}")


if __name__ == "__main__":
    main()
