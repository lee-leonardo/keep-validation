"""Compare old and optimized loaders exactly, then summarize fresh-process costs."""

import argparse
import json
import resource
import statistics
import sys
import time
from pathlib import Path
from unittest.mock import patch

from ._audit import (
    differences,
    finish_inputs,
    input_identity,
    json_lines,
    launch,
    selected_source,
    snapshot,
    value_digest,
    write_json,
)


def worker(args):
    import polars as pl
    from pyhealth.medcode import OMOPVocabulary
    from pyhealth.tasks import build_keep_omop_ancestor_rollup

    source = selected_source(args.checkout)
    vocabulary = OMOPVocabulary(args.athena)
    collections = []
    original = pl.LazyFrame.collect

    def observe(frame, *a, **kw):
        result = original(frame, *a, **kw)
        if {"ancestor_id", "concept_id"} <= set(result.columns):
            collections.append(
                {"rows": result.height, "has_distance": "distance" in result.columns}
            )
        return result

    started = time.perf_counter()
    with patch.object(pl.LazyFrame, "collect", observe):
        processor = build_keep_omop_ancestor_rollup(
            vocabulary,
            max_depth=args.max_depth,
            include_root=args.include_root,
            target_policy=args.policy,
            path_source=args.path_source,
            on_unmapped="empty",
        )
    load_seconds = time.perf_counter() - started
    # ru_maxrss is a process high-water mark, not incremental loader allocation.
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    peak_bytes = peak if sys.platform == "darwin" else peak * 1024
    started = time.perf_counter()
    observed = snapshot(processor)
    observation_seconds = time.perf_counter() - started
    if selected_source(args.checkout) != source:
        raise ValueError("PyHealth source changed during audit")
    output = Path(args.output)
    if args.save_snapshot:
        write_json(output / "snapshot.json", observed)
    write_json(
        output / "measurement.json",
        {
            "source": source,
            "snapshot_sha256": value_digest(observed),
            "load_seconds": load_seconds,
            "observe_seconds": observation_seconds,
            "process_peak_rss_after_load_bytes": peak_bytes,
            "ancestor_collections": collections,
            "materialized_ancestor_pairs": sum(r["rows"] for r in collections),
            "sources_evaluated": len(observed["results"]),
        },
    )


def summarize(values):
    return {"median": statistics.median(values), "min": min(values), "max": max(values)}


def run(args):
    if args.repeats < 1 or args.max_depth < 0:
        raise ValueError("Repeats must be positive and max-depth nonnegative")
    output = Path(args.output).absolute()
    output.mkdir(mode=0o700)
    inputs = input_identity(args.athena)
    report = {
        "schema": "omop-loader-audit-v1",
        "inputs": inputs,
        "max_depth": args.max_depth,
        "include_root": args.include_root,
        "repeats": args.repeats,
        "profiles": {},
        "passed": False,
        "complete": False,
        "execution": "fresh processes; one Polars/OpenMP thread; PYTHONHASHSEED=0; OS filesystem cache not flushed",
        "memory_scope": "process peak RSS after factory, including imports; before output observation",
        "claim": "Matched loader behavior on the supplied ontology; no patient or author-artifact parity claim",
    }
    identities = {}
    all_equal = True
    write_json(output / "summary.json", report)
    for path_source in ("direct", "closure"):
        for policy in ("all_retained", "first_retained"):
            profile = f"{path_source}-{policy}"
            runs = {"baseline": [], "candidate": []}
            folders = {}
            for repeat in range(args.repeats):
                # Alternate order to reduce a consistent filesystem-cache advantage.
                sides = (
                    ("baseline", "candidate")
                    if repeat % 2 == 0
                    else ("candidate", "baseline")
                )
                for side in sides:
                    folder = output / f"{profile}-{side}-{repeat + 1}"
                    folder.mkdir(mode=0o700)
                    checkout = getattr(args, side + "_checkout")
                    argv = [
                        "--athena",
                        str(Path(args.athena).absolute()),
                        "--checkout",
                        str(Path(checkout).absolute()),
                        "--output",
                        str(folder),
                        "--max-depth",
                        str(args.max_depth),
                        "--policy",
                        policy,
                        "--path-source",
                        path_source,
                    ]
                    if args.include_root:
                        argv.append("--include-root")
                    if repeat == 0:
                        argv.append("--save-snapshot")
                        folders[side] = folder
                    print(
                        f"Running {profile}, {side}, repetition {repeat + 1}",
                        flush=True,
                    )
                    launch(
                        "pyhealth_comparison.omop_loader_audit",
                        checkout,
                        argv,
                        folder / "worker.log",
                    )
                    measurement = json.loads((folder / "measurement.json").read_text())
                    if side in identities and identities[side] != measurement["source"]:
                        raise ValueError("Selected source changed between measurements")
                    identities[side] = measurement["source"]
                    runs[side].append(measurement)
            before, after = [
                json.loads((folders[s] / "snapshot.json").read_text())
                for s in ("baseline", "candidate")
            ]
            comparison, rows = differences(before, after)
            comparison["repeat_stable"] = all(
                len({r["snapshot_sha256"] for r in values}) == 1
                for values in runs.values()
            )
            comparison["performance"] = {
                side: {
                    key: summarize([r[key] for r in values])
                    for key in (
                        "load_seconds",
                        "observe_seconds",
                        "process_peak_rss_after_load_bytes",
                        "materialized_ancestor_pairs",
                    )
                }
                for side, values in runs.items()
            }
            report["profiles"][profile] = comparison
            all_equal &= comparison["equal"] and comparison["repeat_stable"]
            json_lines(output / f"{profile}-differences.jsonl", rows)
            # Full snapshots preserve non-result differences, too.
            write_json(output / "summary.json", report)
    finish_inputs(args.athena, inputs)
    report.update(passed=all_equal, complete=True)
    report["input_stability_verified"] = True
    write_json(output / "summary.json", report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--athena", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--baseline-checkout", type=Path)
    parser.add_argument("--candidate-checkout", type=Path)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--max-depth", type=int, default=5)
    parser.add_argument("--include-root", action="store_true")
    parser.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--checkout", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--policy", help=argparse.SUPPRESS)
    parser.add_argument("--path-source", help=argparse.SUPPRESS)
    parser.add_argument("--save-snapshot", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.worker:
        worker(args)
        return 0
    if not args.baseline_checkout or not args.candidate_checkout:
        parser.error("Specify both checkout paths")
    report = run(args)
    print("Loader audit " + ("passed" if report["passed"] else "FAILED"))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
