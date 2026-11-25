# Ontology policy audit

`ontology_audit.py` measures how closure traversal and orphan rescue change
ontology behavior. It reads only the three Athena ontology tables and optional
`VOCABULARY.csv`. It does not read diagnoses, patients, MIMIC or private ETL
caches. The existing four-boundary comparison remains documented in
[`../docs/comparison.md`](../docs/comparison.md).

## Questions this answers

- Which concepts gain or lose targets when traversal edges change?
- How many nodes are parentless, and how many cannot be reached from Disease?
- Which differences are explained by filtered parents, closure-only links,
  orphan rescue, or the target-selection policy?
- How does full ancestor-table lookup differ from traversal through the
  filtered graph?

Loader equivalence and performance belong to the separate
[`pyhealth_comparison` audit](../pyhealth_comparison/README.md).

## Keep the three meanings of closure separate

1. **Subtree and depth:** `CONCEPT_ANCESTOR` supplies membership and minimum
   root depths in every arm, including direct mode.
2. **Traversal overlay:** closure mode adds ancestor pairs whose minimum
   separation is exactly one, with both endpoints in the traversal universe.
3. **Full ancestor lookup:** the public hierarchy exposes ancestor pairs at
   all positive distances. This is a diagnostic comparator, not the oracle
   for every traversal policy.

Orphan rescue adds one shortcut to each parentless non-root node with an
available kept ancestor. The existing reader chooses the smallest distance,
then the smallest numeric ancestor ID. This is distinct from adding every
separation-one pair. The old KEEP factory already disabled rescue; the
optimized loader did not introduce that policy.

The reader's `max_depth=5` truncates its exported graph. The factory's same
number limits eligible targets while preserving deeper traversal nodes.
Comparing those two graphs directly would mix different contracts.

## Experiment

All arms share the uncut Condition subtree, root depths, classification
universe, cutoff, root eligibility and target policy. Rescue edges are
computed **once from the uncut direct graph**, using the reader's actual
`_rescue_orphans` helper, then held fixed across arms. They are not recomputed
after adding closure edges.

| Arm | Traversal edges |
|---|---|
| A | Direct `Is a` |
| B | Direct + separation-one closure |
| C | Direct + fixed rescue shortcuts |
| D | Direct + separation-one closure + fixed rescue shortcuts |

The audit runs both `all_retained` and `first_retained`. The default cutoff
is five, with root excluded and `on_unmapped="empty"`. Every traversal node
is evaluated, alongside deterministic unknown, outside-domain and
outside-subtree controls when those categories exist. It asserts identical
retained membership across arms. Added edges must not remove targets under
`all_retained`; this monotonicity assertion is not applied to `first_retained`.

Rescue arms are research constructions through `AncestorRollupProcessor`.
They do not add a production rescue option to PyHealth. `edges.jsonl` keeps
direct, closure and rescue membership separate, including overlaps.

The reader is also run at the chosen cutoff with rescue off/on. Those
truncated exports are reported separately from the four uncut traversal arms.

## Run

From the repository root, after `uv sync --locked`:

```sh
uv run --locked python -B -m keep_comparison.ontology_audit \
  --athena /path/to/athena \
  --checkout ../PyHealth \
  --output NEW_ONTOLOGY_POLICY_RUN
```

Options: `--max-depth 5`, `--include-root`, `--examples 3` (examples per
reason-transition category; zero disables example selection). The output
directory must be new. A child process imports only the explicitly selected
PyHealth source; the parent verifies that the inputs did not change. No
checkout, virtual environment or branch is modified. Hash seed and thread
counts are fixed by the subprocess launcher.

For a synthetic CLI check, use `--athena fixtures/comparison-v1`.
`tests/test_ontology_audits.py` extends that fixture with a blocked deep
source and tied rescue candidates. Its hand-derived assertions cover shallow
orphan identity, closure repair, rescue tie-breaking, multi-parent targets,
and agreement of arms A/B with the actual factory at cutoffs zero and five,
with both root settings and target policies.

## Read the evidence

Start with `summary.json`; a completed run requires `complete: true` and
`input_stability_verified: true`.

- `topology.json`: complete parentless and root-unreachable node lists for
  each arm. The summary contains their counts, not a conflated "orphans" count.
- `edges.jsonl`: exact edge memberships and overlaps.
- `<policy>-<arm>.jsonl`: every evaluated source, targets, depth and reason.
- `*-differences.jsonl`: every changed source for the named contrast, with
  targets gained/lost and before/after reasons.
- `target-policy-differences.jsonl`: `all_retained` versus `first_retained`
  under closure traversal.
- `full-closure-lookup-differences.jsonl`: full ancestor lookup versus arm B
  under `all_retained`. Retained sources use identity on both sides.
- `reader-cutoff.json`: separate truncated reader exports, including rescue
  edges, parentless nodes and unreachable nodes.
- `examples.json`: deterministic witnesses grouped by reason transition,
  plus shallow-orphan identity, target-policy and full-lookup examples.
  Records include raw parent metadata and validity, ancestor distances,
  incoming added edges and successful path edges where applicable.
- `worker.log`: local process diagnostics.

Use an example to explain a difference: locate its source and depth, inspect
excluded parents, identify added edges, then follow its successful path to
the changed targets. Ancestor candidates expose rescue distance ties.
Examples are explanatory selections; the complete difference files establish
the extent of the effect. Selection is deterministic by source ID, not random.

The audit observes some pinned processor internals through the shared audit
helper. Those observations export computed state; they do not substitute a
second roll-up algorithm. Actual target results come from `rollup_codes`.
Synthetic tests detect changes to these observation contracts.

Policy differences are expected measurements. An invariant failure or worker
error exits nonzero. Neither fewer unmapped concepts nor more connected nodes
alone proves a preferable policy. This audit establishes ontology behavior;
it cannot quantify patient impact or establish KEEP author-artifact parity.
Athena-derived rows, examples, local paths and logs remain in ignored output
directories; do not add them to the source repository.

## Observed Athena result, 2026-11-24

On the authorized `v5.0 29-AUG-26` bundle, using the optimized factory's
checkout `3c86e39`, cutoff five and root excluded, the experiment contained
92,676 traversal concepts and 69,445 retained targets. All four arms kept
those universes unchanged.

| Arm | Edges | Parentless non-root nodes | Nodes unreachable from root |
|---|---:|---:|---:|
| Direct | 206,783 | 36 | 190 |
| Direct + closure | 207,117 | 11 | 133 |
| Direct + rescue | 206,819 | 0 | 0 |
| Direct + closure + rescue | 207,128 | 0 | 0 |

Closure supplied 334 additional edges. The fixed rescue set contained 36
shortcuts, 25 also supplied by separation-one closure.

| Contrast | Changed sources, all retained | Changed sources, first retained |
|---|---:|---:|
| Direct → closure | 65 | 52 |
| Direct → rescue | 120 | 37 |
| Closure → closure + rescue | 88 | 7 |
| Rescue → closure + rescue | 36 | 23 |

Closure changed 26 sources from `no_target` to mapped. Adding rescue after
closure mapped seven more. Full ancestor lookup differed from closure
traversal for 291 sources under `all_retained`, after applying the same
retained-source identity rule. Changing `all_retained` to `first_retained`
under closure changed 23,157 source target sets.

The separate cutoff-five reader export contained 69,446 nodes (including
the root). Its rescue option added 31 edges and reduced root-unreachable
nodes from 85 to zero. This is a different graph from the uncut traversal
universe above.

These measurements show that closure and rescue are distinct, consequential
policies on this bundle. They do not establish which policy should be chosen
or what patient-level effect it would have. Exact input hashes, source
fingerprints, all differences and examples are in the local run artifacts;
the figures above are aggregate observations, not redistributions of rows.
