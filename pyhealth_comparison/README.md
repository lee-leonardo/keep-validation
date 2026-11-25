# OMOP loader equivalence and performance

`omop_loader_audit.py` checks whether two PyHealth KEEP ontology factories
produce the same results under matched settings, and measures their loading
costs. Closure/orphan policy experiments are separately documented in
[`keep_comparison`](../keep_comparison/README.md).

The intended comparison is the pre-optimization factory on
`task/llee_keep_cooccurrence` (`46261db`) against the optimized factory on
`codex/c0013-review-ablation` (`3c86e39`). These are the selected checkouts,
not moving remote references; the actual source revisions and working-source
hashes are recorded per worker. The comparison needs no MIMIC task API.

## What changed

The old factory requests the public uncut hierarchy with rescue disabled,
materializes its full ancestor table, then selects separation-one pairs for
closure traversal. The optimized factory shares the reader's node and direct
edge queries and materializes traversal pairs only when closure is selected.
Root-depth information still comes from `CONCEPT_ANCESTOR` in direct mode.

Rescue exclusion predates this optimization. This audit holds that policy
constant and tests whether the changed loading strategy preserves behavior.
Comparing only node/edge counts or processor fingerprints would not establish
that claim.

## Equality contract

Four profiles cross direct/closure traversal with
`all_retained`/`first_retained`. Default cutoff is five, root excluded,
`on_unmapped="empty"`. Each side independently opens the same Athena files.
Require exact agreement in:

- Traversal concept membership and the complete classification-domain map.
- Root depths, direct edges and closure-only overlay edges.
- Retained concept membership.
- Targets, source depth and reason for **every traversal concept**.
- Deterministic unknown-code, outside-domain and outside-subtree controls
  when those categories exist.

IDs and sets are serialized in a stable order. Graph row numbers, source
fingerprints, timing and loader-provenance wording are not equality criteria.
Membership differences are reported, never hidden by intersecting universes.
Later repetitions must also reproduce each side's first output digest.

This is differential regression evidence, not an independent ontology truth
oracle: both branches share processor logic. Hand-derived synthetic witnesses
and negative mutations in `tests/test_ontology_audits.py` complement it.

## Run

From the repository root, after `uv sync --locked`:

```sh
uv run --locked python -B -m pyhealth_comparison.omop_loader_audit \
  --athena /path/to/athena \
  --baseline-checkout ../PyHealth-worktrees/keep-cooccurrence \
  --candidate-checkout ../PyHealth \
  --repeats 3 \
  --output NEW_OMOP_LOADER_RUN
```

Optional `--max-depth` and `--include-root` apply identically to both sides.
For a quick synthetic integration run, use
`--athena fixtures/comparison-v1 --repeats 1` with a new output directory.
Each measurement uses a fresh subprocess with the explicitly selected source
on its import path, fixed `PYTHONHASHSEED=0`, and one Polars/OpenMP thread.
The imported source path is checked. Neither checkout is edited or switched,
and the project's installed PyHealth remains unchanged.

## Performance contract

For each profile and side, report median, minimum and maximum across the
requested repetitions. The first repetition is retained; this is not a
warm-up-discard benchmark. Side order alternates by repetition.

- `load_seconds`: factory construction only, excluding interpreter imports,
  vocabulary-header validation and output observation.
- `observe_seconds`: snapshot extraction plus evaluating all audit sources;
  serialization is excluded. This is separate from factory loading time.
- `process_peak_rss_after_load_bytes`: process high-water RSS immediately
  after loading, **including imports**, before snapshot observation. This is
  neither incremental loader allocation nor isolated table memory. macOS
  and Linux `ru_maxrss` units are normalized to bytes.
- `materialized_ancestor_pairs`: sum of rows in collected Polars batches
  containing `concept_id` and `ancestor_id`, observed during construction.
  This counts materialized pair rows, not bytes read or root-depth rows.
  The per-worker collection records identify batches with distance columns.

All measurements use the same lightweight collection instrumentation. Fresh
processes clear Python state, but **the OS filesystem cache is not flushed**.
These timings characterize this machine, bundle and thread setting; they do
not prove universal speedups. Evaluate performance only after equality passes.

## Read results and explain failures

`summary.json` reports each profile's equality, changed fields, changed-source
count, repeat stability and performance summaries. A successful run has
`complete: true`, `input_stability_verified: true` and `passed: true`.
Equality/repetition failures exit nonzero; setup or worker failures also
exit nonzero and leave the summary incomplete.

Each first-repetition directory contains `snapshot.json`: complete semantic
outputs from that side. Every repetition contains `measurement.json` and
`worker.log`. Per-profile `*-differences.jsonl` files list changed source
results. If only structure or classification changed, inspect the named fields
in the two full snapshots; an empty source-difference file is not a pass.

To explain a mismatch, start at the earliest differing layer: concept
membership, root depths, edge sets, retained membership, then source targets
and reasons. Preserve the source ID and its local ontology evidence as a
regression witness. Do not modify expectations to make the two sides agree.

Only the three Athena ontology tables and optional `VOCABULARY.csv` are
hashed/read; no EHR files or private ETL outputs are discovered. Inputs and
sources must stay stable during the experiment. Full snapshots, vocabulary
rows, local logs and paths remain ignored local artifacts.

## Observed Athena result, 2026-11-24

The authorized `v5.0 29-AUG-26` bundle passed all four profiles comparing
`46261db` (baseline) with `3c86e39` (optimized). All compared structural and
classification fields were exactly equal, with **zero changed source
results**. Each profile evaluated 92,676 traversal concepts plus three
classification controls. All three repetitions per side produced stable
semantic digests: 24 successful fresh-process measurements in total.

Median measurements, cutoff five and root excluded:

| Profile | Baseline load, s | Optimized load, s | Baseline process peak, MiB | Optimized process peak, MiB |
|---|---:|---:|---:|---:|
| direct-all_retained | 3.290 | 2.344 | 1265.7 | 1163.8 |
| direct-first_retained | 3.303 | 2.337 | 1274.0 | 1161.5 |
| closure-all_retained | 3.435 | 2.934 | 1341.8 | 1202.7 |
| closure-first_retained | 3.422 | 2.937 | 1335.7 | 1199.8 |

In direct mode, observed ancestor pair-row materializations fell from
4,061,722 to zero. In closure mode, they fell from 4,475,956 to 207,117.
These totals count **rows across collected batches**, including repeated
materializations; they are not distinct graph-edge counts. The optimized
closure loader still supplied the separation-one overlay and preserved its
334 closure-only edges.

On this bundle and machine, the optimization reduced loading time and
process peak RSS while preserving the selected semantics. It did not disable
closure or newly remove orphan rescue. This is not evidence that rescue
should remain disabled: its measurable policy effects are documented in the
separate ontology audit. Full timing ranges, input hashes, source identities,
measurements and exact snapshots remain in the local run artifacts.
