# Corrected baseline consumer evidence — 2026-11-28

Implemented and verified the corrected baseline using KEEP OG correction
`4ca8d1f`, followed by the human-resolved merge HEAD
`810b620ac25441522270587903b7b356e75fe28e`. PyHealth remained at
`46261db82f68ecd5820c204f333f288a6720ce13`. All execution used generated inputs.
The earlier root-excluded results below are historical evidence, not validation
of this correction.

## Fresh results

| Check | Actual result |
| --- | --- |
| Histories / graphs / roll-up / counts | All four boundaries equal |
| Filtered direct graph | 9 nodes including Disease root at depth zero; 6 direct edges; isolates 20 and 1100 |
| Uncut direct graph | 12 nodes; 8 direct edges; four isolates; 7 separate closure links |
| Counting vocabulary | 8 unique concepts on each axis; root absent from targets, presence and axes |
| Raw counts | Original 8×8 matrix unchanged; 37 nonzeros; zero row 20 and count-one diagonal 1100 preserved |
| Graph consumers | Both producers pass hand-derived nodes/edges/depths, ancestor sets, subsumer counts, IC, Resnik/Lin and missing-result coverage |
| Matrix consumers | Both pass dense/sparse integer equality, symmetry, presence diagonal, population bounds and nonzero log-count/fixed-weight tuple parity |
| Vocabulary sentinel | Each producer's four canonical domain outputs unchanged with concept zero and zero-endpoint vocabulary rows |
| Mapping regressions | Retired ICD source and mixed-target cases each equal at all four boundaries |
| Timestamp probes | Four KEEP-only checks pass; common adapter domain remains naive whole seconds |
| Notebook | 11 code cells executed, zero errors; injected count corruption rejected |
| Tests | 48 tests pass in 44.120 seconds; no skips |
| Ruff / format / diff | All changed Python files pass lint and formatting; git diff --check passes |

Artifacts:

- [Fresh executed notebook](../notebooks/keep_pyhealth_equivalence.consumer-root-complete.ipynb)
- [Fresh readable HTML](../notebooks/keep_pyhealth_equivalence.consumer-root-complete.html)
- [Notebook source](../notebooks/keep_pyhealth_equivalence.ipynb)
- [Baseline summary](../.comparison-runs/baseline-consumer-root-complete/baseline/summary.json)
- [Four fresh regression summaries](../.comparison-runs/baseline-consumer-root-complete/review-cases/regressions.json)
- [Synthetic test log](../.synthetic-consumer-full-tests-verified.log)

Both figures were visually inspected. The executed notebook and HTML contain
no machine-specific paths. Baseline and review-case summaries record full
input/source fingerprints; the baseline harness fingerprints match current
source. Histories and counting code were preserved. A retained source with
retained ancestors (`300`) still maps only to itself. Unit tests retain
independent row/column permutation acceptance and cover missing/duplicate axes,
reversed/missing graph edges, root in axes/targets/presence, corrupted
counts/prevalence, old profiles, missing similarities and zero-denominator Lin.
Imported PyHealth identity and KEEP executed-source identity are enforced by
the runner; independent reference computation remains in its own process.

## Source fingerprints

Both source trees had empty relevant diffs and no untracked package sources
at execution (`diff_sha256` equals
`e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`).
Full per-file hashes are in the summary and native manifests. To make the
executed source set easy to identify, these aggregate digests use SHA-256 of
UTF-8 JSON with sorted keys and separators `(',', ':')`:

| Source set | Files | Aggregate SHA-256 |
| --- | --- | --- |
| KEEP keep_reference package | 11 | 77beef1bbdc91935485c72233b8da41ca32637839ab162109feaae0311d164ef |
| KEEP executed-source subset | 9 | 0d4cc0dca04ccbdc05dea28361dc168810908beed9b8272dfe510467579fe530 |
| PyHealth package | 407 | 221e53fa3fa34487697df69a2167abde5346670ae28eb829148ee5748a8cc132 |

## Commands and encountered failures

From KEEP ETL, final commands were:

```sh
MPLCONFIGDIR=.matplotlib-cache uv run --locked python -B -m unittest discover -s tests -v \
  > .synthetic-consumer-full-tests-verified.log 2>&1
MPLCONFIGDIR=.matplotlib-cache uv run --locked python -B -m keep_comparison.notebook
MPLCONFIGDIR=.matplotlib-cache uv run --locked python -B -m keep_comparison.execute_notebook \
  --config comparison.example.toml \
  --run-output .comparison-runs/baseline-consumer-root-complete \
  --output notebooks/keep_pyhealth_equivalence.consumer-root-complete.ipynb \
  --html notebooks/keep_pyhealth_equivalence.consumer-root-complete.html
uv run --locked ruff check keep_comparison/compare.py keep_comparison/consumer.py \
  keep_comparison/fixture.py keep_comparison/pyhealth_adapter.py keep_comparison/runner.py \
  keep_comparison/notebook.py keep_comparison/notebook_views.py \
  keep_comparison/notebook_workflow.py tests/test_comparison.py tests/test_consumer_contracts.py
uv run --locked ruff format --check keep_comparison/compare.py keep_comparison/consumer.py \
  keep_comparison/fixture.py keep_comparison/pyhealth_adapter.py keep_comparison/runner.py \
  keep_comparison/notebook.py keep_comparison/notebook_views.py \
  keep_comparison/notebook_workflow.py tests/test_comparison.py tests/test_consumer_contracts.py
git diff --check
```

The first sandbox-only focused run had two reader errors because Dask sockets
were denied; the authorized focused rerun passed nine tests. Initially the
read-only KEEP tree had unresolved merge markers; the human resolved them at
`810b620`, and the example pin was updated to that actual HEAD. The first full
48-test run had one failure, and the first notebook failed: ETL's new synthetic
similarity guard recognized `synthetic=True` but missed KEEP's existing
`fixture_version` declaration. The guard now accepts the declared generated
fixture version and still refuses automatic all-pairs enumeration above 100
nodes. Fresh final tests and notebook pass. A final presentation export clarifies
filtered-node membership and labels the injected rejection as an error type. Failed notebook/HTML diagnostics
were preserved under `.comparison-runs/baseline-consumer-root/`, separate from
the successful presentation exports. Dependency deprecation warnings and
Dask shutdown cancellation messages did not fail the final suite.

All writes stayed in KEEP ETL. Sibling KEEP/PyHealth sources, planner records,
ETL/MIMIC behavior and parallel ontology/relationship work were preserved.
No branch, commit, push or other Git setup operation was performed. This is
synthetic reconstruction agreement only; author-artifact, real-cohort,
MIMIC-route equivalence and embedding effects remain unestablished.

---

# Historical synthetic comparison evidence — 2026-11-21

## Notebook explorer update

The current [executed notebook](../notebooks/keep_pyhealth_explorer.ipynb) and
[readable HTML report](../notebooks/keep_pyhealth_comparison.html) replace raw
dictionary output with status cards, 21 tables, two embedded figures and
collapsible provenance. The parameter cell selects a patient, diagnosis, source,
matrix pair and retained/uncut graph view. A normal rerun creates a fresh folder.

The final explorer execution completed **11 code cells with zero errors**.
All four boundaries compare equal in the baseline and both freshly generated
mapping regressions. All four KEEP-only timestamp checks pass. The injected
count-error experiment reports the expected difference and error one.
The nine comparison unit/integration tests also pass. Ruff and formatting
verification cover the new workflow and view modules.

The graph and matrix figures were visually inspected. The HTML was checked
for its four status cards, tables, two embedded figures, collapsible provenance
and successful final assertion output. Notebook output contains no machine
paths. All three run summaries match the final harness fingerprints, and the
executed notebook records the exact source-notebook digest. The existing
whole-second PyHealth adapter restriction is explicit in both views; author
artifact coverage remains missing.

Actual explorer command from KEEP ETL:

```sh
../PyHealth-worktrees/keep-cooccurrence/.venv/bin/python -B \
  -m keep_comparison.execute_notebook --config comparison.example.toml \
  --run-output .comparison-runs/explorer-2026-11-21 \
  --output notebooks/keep_pyhealth_explorer.ipynb \
  --html notebooks/keep_pyhealth_comparison.html
```

This run uses only generated inputs and writes its evidence under
`.comparison-runs/explorer-2026-11-21/`. The earlier checkpoint below remains
historical evidence tied to its own source fingerprints.

The ETL-side API and core notebook are implemented and executed. KEEP is invoked
as the read-only sibling `../keep`; PyHealth is imported from the configured
editable checkout. All work and generated data in this session stayed in KEEP
ETL. No sibling source, Kaizen contribution record, branch, commit or PR was
changed by this implementation.

## Results

| Boundary | Result | Scope |
| --- | --- | --- |
| Raw OMOP patient histories | equal | Six patients including an empty patient; 17 distinct diagnoses, with identity, source, mapping, visit and time preserved |
| Ontology graphs | equal | Eight retained nodes/four direct edges; 12 uncut nodes/eight direct edges; seven separately exported closure links |
| Ancestor roll-up | equal | Complete independently derived 16-source universe, 17 target pairs, explicit empty/status rows and observed-source coverage |
| Raw frequency matrix | equal | Complete 8×8 axes; 37 nonzero integer coordinates; native axis order differs honestly; zero row and count-one diagonal preserved |

The actual KEEP producer is `keep_reconstruction`. PyHealth produces every
stage through its own library path. Neither implementation receives the
other's graph, targets, presence or counts. Released-code producers for these
raw stages and matched author artifacts remain `missing_reference` in the
notebook's coverage table. These results establish exact synthetic
reconstruction agreement under the selected settings. They do not establish
author-artifact equivalence or published-result replication.

## Inspectable artifacts

- [Executed notebook](../notebooks/keep_pyhealth_equivalence.final.ipynb): six
  code cells executed, zero error outputs, final literal assertions passed.
- [Notebook source](../notebooks/keep_pyhealth_equivalence.ipynb): same shared
  orchestration/comparison API as the headless run.
- [Final headless summary](../.synthetic-headless-verified/summary.json): all
  four statuses, input checksums, runtime, full executed-source fingerprints,
  explicit coverage gaps and claim limits.
- [Notebook run summary](../.synthetic-notebook-verified/summary.json): fresh,
  independently executed bundles and source fingerprints.
- [Permutation evidence](../.synthetic-permutation-verification/verification.json):
  all four canonical structures unchanged on both sides after shuffling source
  rows and changing the process hash seed; input byte digests changed.
- [Generated input/hand-derived expectations](../fixtures/comparison-v1/expected.json).
- [Final synthetic test log](../.synthetic-tests-final.log).

The summary and executed notebook outputs were checked for machine-specific
paths and contain none. Local requests/configs and caches are separate from
the public presentation artifacts. The artifact bundles contain only generated
patients and diagnoses. Their manifests retain native IDs/order and input,
source, output and dependency fingerprints. Final harness fingerprints were
checked against the current source after execution.

## Actual validation

The complete suite passed **23 tests in 29.091 seconds**, with no failures,
errors or skips. This includes the 14 existing ETL/MIMIC tests and nine new
comparison tests. New coverage includes independent row/column permutations,
incorrect ID/value associations, changed history fields/edges/targets/counts,
duplicate IDs and sparse coordinates, incomplete axes, corrupt payloads,
missing reference, unknown settings, shared PyHealth lineage, deterministic
fixture generation, hand-derived adapter expectations, fractional-time
rejection and conflicting original diagnosis copies.

Actual final commands, from KEEP ETL:

```sh
MPLCONFIGDIR=.matplotlib-cache \
../PyHealth-worktrees/keep-cooccurrence/.venv/bin/python -B \
  -m unittest discover -s tests -v > .synthetic-tests-final.log 2>&1

PYTHONHASHSEED=17 MPLCONFIGDIR=.matplotlib-cache \
../PyHealth-worktrees/keep-cooccurrence/.venv/bin/python -B -m keep_comparison \
  --config comparison.example.toml --output .synthetic-headless-verified \
  > .synthetic-headless-verified.log 2>&1

../PyHealth-worktrees/keep-cooccurrence/.venv/bin/python -B \
  -m keep_comparison.execute_notebook --config comparison.example.toml \
  --run-output .synthetic-notebook-verified \
  --output notebooks/keep_pyhealth_equivalence.final.ipynb

../PyHealth-worktrees/keep-cooccurrence/.venv/bin/python -m ruff check \
  --no-respect-gitignore keep_comparison tests/test_comparison.py
../PyHealth-worktrees/keep-cooccurrence/.venv/bin/python -m ruff format \
  --no-respect-gitignore --check keep_comparison tests/test_comparison.py
```

Ruff and formatting verification passed. Local socket permission was required
for the Jupyter kernel and PyHealth Dask reader. Initial sandbox-only reader
execution failed for that reason; the successful executions above used the
specific permission. An added precision test first exposed the dependency's
raw parse error; the adapter now rejects unsupported timestamp precision before
reader parsing, and the final suite passes.

The notebook's named discriminator confirms six targets for X under
`all_retained`, two under `first_retained`, and no target for the closure-only
source under direct-only traversal. Its injected count change reports
`different` and maximum absolute error one. That altered copy is never used
as the baseline.

The reference also ran successfully in a separate system-Python process with
a `MetaPathFinder` explicitly blocking every `pyhealth` import. All four
canonical outputs matched the normal KEEP bundle. The output is retained in
`.synthetic-keep-no-pyhealth`; the system interpreter itself had no PyHealth
installation. This complements the source trace without claiming that import
blocking alone proves algorithmic independence.

The input-order check shuffled all eight generated tables with seed 31415,
then ran the normal CLI under process hash seed 271828 (baseline seed 17).
Both sides still compared equal, and each side's four canonical structures
matched its original outputs. The run uses the mode-0600 generated local config
in `.synthetic-permutation-verification/comparison.local.toml`:

```sh
PYTHONHASHSEED=271828 MPLCONFIGDIR=.matplotlib-cache \
../PyHealth-worktrees/keep-cooccurrence/.venv/bin/python -B -m keep_comparison \
  --config .synthetic-permutation-verification/comparison.local.toml \
  --output .synthetic-permutation-verification/run-verified \
  > .synthetic-permutation-verified.log 2>&1
```

An initial attempt to invoke this Dask diagnostic from stdin failed because
multiprocessing could not reload `<stdin>`; the actual module invocation above
passed. Repeating the final CLI against its existing result directory was
rejected with exit one, and the existing summary checksum was unchanged.

## Scope differences and next checkpoint

The observed sibling interface includes additional rolled histories and uses
`ontology`/`matrix_shape`/`source_concept_ids` field names. The explicit ETL
representation bridge is documented in [comparison.md](comparison.md). It
preserves the native manifest and values. No canonical plan was edited.

The initial adapter deliberately supports naive whole-second source times,
with date fallback and microsecond output serialization. Fractional source
times require a reader/API extension; they currently fail explicitly. It also
uses two pinned private PyHealth mapping helpers because no public raw-history
export API exists at that revision. These are the two focused API follow-ups.

Every harness run uses fresh output/cache directories. There is no new
cross-run warm-cache reuse API; this avoids stale comparison reuse by
construction. Existing ETL task-cache regressions passed. Warm-cache support
would need its own input/settings/source-key validation before adding it.

Next review: inspect the executed notebook and the declared sibling contract,
then decide whether broader timestamp support or a public PyHealth raw-history
export warrants a separate source contribution. Matched author artifacts,
private/full-data execution, performance claims, training and presentation
slides remain outside the verified result.
