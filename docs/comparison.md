# KEEP/PyHealth comparison: API and notebook

This repository hosts the KEEP ETL harness and four-boundary synthetic
comparison notebook. PyHealth is imported as a pinned library; the explicitly
selected sibling KEEP checkout supplies an independent reference process.

## Implementation decisions and API adjustments

- `keep_comparison.runner.run(config_path, output)` orchestrates independent
  producers and returns all four boundary statuses. The CLI and notebook call
  this same function. Existing output directories are refused.
- `keep_comparison.pyhealth_adapter.build(config, directory)` uses
  `OMOPDataset`, its documented preprocessing hook, `OMOPVocabulary`,
  `build_keep_omop_ancestor_rollup`, and OMOP `build_keep_cooccurrence`.
  A counter wrapper observes the public API's patient-presence stream and
  delegates integer counting to PyHealth's CPU sparse counter. No MIMIC task
  substitutes for the raw OMOP history boundary.
- The pinned library does not expose raw diagnosis resolution as a public
  function. The adapter currently imports its two private normalization/mapping
  helpers, `_canonical_concept_id` and `_resolve_canonical_ids`, and records
  their owning source in the full PyHealth fingerprint. This is an explicit
  pinned dependency. A future PyHealth public-history-export API would remove
  it; the harness makes no sibling library edits.
- `keep_comparison.bundle.read_bundle(directory)` preserves native order and
  `native_manifest`, validates payload checksums, and makes a documented
  representation bridge for the actual sibling API. KEEP's `ontology` boundary
  becomes `graphs`; `matrix_shape`, `source_concept_ids`, and
  `observed_source_concept_ids` map to the harness's corresponding logical
  keys. Producer metadata field names and table-name digest keys are mapped
  explicitly. Domain outputs, IDs and settings are never repaired to agree.
- `canonical(bundle, boundary)` verifies identities and full universes before
  normalization. `compare_bundles(keep, pyhealth)` returns `equal`, `different`,
  `missing_reference`, `incomparable`, or `error` for every boundary.
  `assert_required(summary)` fails unless all four equalities pass, including
  when Python runs with optimization enabled. `aligned_dense` is for the small
  fixture; sparse comparisons decode integer triples without densification.

The ETL adapter sends **`keep-reference-config-v1` JSON**, with explicit paths
for all eight input tables, the full matched settings, vocabulary/fixture
release and expected KEEP HEAD. It runs:

```sh
KEEP_PYTHON -B -m keep_reference build --config LOCAL_REQUEST --output FRESH_BUNDLE
```

The working directory is the explicitly configured KEEP checkout. The child
environment removes inherited `PYTHONPATH` and `PYTHONHOME`; stdout/stderr are
captured rather than copied into public reports. Its native v1 bundle also
contains `rolled_histories.jsonl`; the harness verifies that checksum and
keeps it available. A missing reference entry point remains a failing coverage
result. Unexpected process or schema errors remain errors.

## Source, inputs and settings

PyHealth is open source, and the pinned revision
`46261db82f68ecd5820c204f333f288a6720ce13` is a work-in-progress state rather
than a released version; it is being prepared for merge upstream.
<!-- TODO(pyhealth): link the public PyHealth fork or pull request once the
     integration is published. -->

The KEEP reference is the fork-local `keep_reference` implementation on
`lee-leonardo/keep`, branch `codex/keep-preprocessing-reference`.
The GitHub branch is the source of truth when refreshing the checkout.
The example selects sibling `../keep` at resolved merge HEAD
`810b620ac25441522270587903b7b356e75fe28e`, which contains the requested
consumer-contract correction `4ca8d1f`.
See the [setup and refresh commands](../README.md#run-the-notebook-and-comparisons).

Paths in `comparison.example.toml` resolve against that file. KEEP defaults
to the running Python interpreter; an explicit `[keep].python` remains
supported. No checkout search, automatic clone, runtime patch or branch
operation happens during comparison. The selected checkouts must be their
own Git roots at the configured revisions, and imported PyHealth must resolve
to the selected checkout.

Source revisions and hashes are execution records, not evidence of output
parity. Modified sources are permitted and recorded, provided they stay
stable during execution. The actual evidence is the four exact output
comparisons, independent input consumption, hand-derived expectations and
negative controls. Input digests, fixed fixture seeds, hash seeds and matched
settings remain controlled. Author-artifact parity is a separate claim.

The comparison input API requires the generated `fixtures/comparison-v1` and
its fixture marker. It does not discover private configs, inputs, caches or
runs. The marker is a declaration for this synthetic workflow, not a security
authenticator for arbitrary input directories. Real-data use is not validated
or accepted by this harness.

`fixture.py` owns the shared input generator and separately hand-derived
expectations. It imports neither implementation. The fixture includes a
depth-six multi-parent source with six versus two targets, a closure-only
source, an isolated zero row, a count-one diagonal, canonical precedence,
ICD leading zeros, repeated diagnoses, missing times/visits, an empty patient,
and unmapped/invalid/outside-domain/unreachable concepts.

The settings use the sibling's actual explicit schema. The source universe is
all active standard SNOMED concepts plus observed mapped sources, so invalid
observed and unknown canonical sources still have explicit statuses. Each side
derives this universe independently. Both implementations validate patient-scoped
duplicate identity before collapsing copies. PyHealth also records its number
of collapsed copies; KEEP's current manifest does not expose that count, so the
cross-side assertion compares unique keyed records and membership, rather than
inventing a KEEP duplicate-count field. The shared input digests and fixtures
establish that both receive the duplicate rows.

Supported source timestamps are currently timezone-naive whole seconds or
dates, including missing times and datetime-over-date precedence. Both exports
serialize six fractional digits. The pinned PyHealth reader stores milliseconds;
the adapter rejects source fractional seconds instead of truncating them.
Extending the common time domain requires a separately tested reader/API change.

The raw count boundary retains both triangles, prevalence diagonals, zero rows
and count-one entries. It applies no weighting, PPMI, filtering or normalization.
Shared-stage experiments are valid but are rejected as independent full-pipeline
coverage by this required baseline comparator.

## Run the headless comparison

Run `uv sync --locked` once to create the project-owned Python 3.12
environment. PyHealth is installed editable from the explicitly selected
checkout in `pyproject.toml`. The harness, KEEP subprocess, ETL entry points
and notebook kernel use this environment. No sibling virtual environment or
library `PYTHONPATH` is needed.

From the KEEP ETL root:

```sh
MPLCONFIGDIR=.matplotlib-cache \
uv run --locked python -B -m keep_comparison \
  --config comparison.example.toml --output NEW_SYNTHETIC_RUN
```

To generate a separate fresh fixture, then select it in a local comparison
config:

```sh
uv run --locked python -B -m keep_comparison \
  --generate-fixture --output NEW_GENERATED_FIXTURE
```

The supplied `fixtures/comparison-v1` is already generated. The generator and
run command refuse existing output directories. Do not replace its expected
values with implementation-produced outputs.

The run writes separate `keep/` and `pyhealth/` bundles, `pyhealth-cache/`, a
mode-0600 `keep-request.local.json`, and path-free `summary.json`. The KEEP
reference is stateless and currently uses no cache. Local requests and reader
caches are execution material, not presentation artifacts. Both public bundles
retain native IDs and ordering. The summary is written before a required
equality failure; a nonzero CLI exit cannot be read as success.

## Execute the core notebook

The [notebook source](../notebooks/keep_pyhealth_equivalence.ipynb) provides
formatted tables, two graph views, aligned count heatmaps, a selectable
diagnosis-to-pair trace, fresh mapping regressions and timestamp checks.
`GRAPH_VIEW` chooses which graph to draw; exact assertions always compare
both retained and uncut graphs.

Edit the tagged parameter cell, then Run All. Selections include `PATIENT_ID`,
`DIAGNOSIS_ID`, `SOURCE_CONCEPT`, `MATRIX_PAIR`, `GRAPH_VIEW`, `MAX_ROWS` and
`RUN_REVIEW_CASES`. Automatic run folders under `.comparison-runs/` make repeat
execution convenient. An explicitly supplied existing output folder is still
refused. Skipped review cases are labeled as skipped, and optional review runs
must pass when enabled.

The notebook's run folder contains `baseline/`, `figures/ontology.png`,
`figures/counts.png`, and optional `review-cases/` plus `timestamp-probes.json`.
The review cases regenerate the retired-ICD and mixed-target fixtures and run
both implementations afresh. Timestamp checks invoke the verified KEEP sibling
with third-party site packages disabled; they are explicitly KEEP-only.
The figures, tables and HTML use saved structures from the shared harness;
no domain algorithm is implemented in notebook cells.

The notebook source is `notebooks/keep_pyhealth_equivalence.ipynb`. Its
locally executed copy records source pins, generated schemas/samples, matched
settings, producer/consumer coverage, four structures and differences, native
axes, a diagnosis-to-count trace, policy discriminators, a negative control,
literal assertions, and claim limits.

Notebook dependencies are included in `pyproject.toml` and `uv.lock`.
`execute_notebook` creates a temporary kernel specification using the current
Python executable, with `PYTHONHASHSEED=0` and no dependency overlay. It runs
from the project root, records the runtime and removes the temporary kernel
specification. It does not register a global kernel. For interactive work,
use `uv run --locked jupyter lab` and select its Python 3 kernel.

```sh
uv run --locked python -B \
  -m keep_comparison.execute_notebook --config comparison.example.toml \
  --run-output ANOTHER_NEW_SYNTHETIC_RUN \
  --output notebooks/ANOTHER_EXECUTED_NOTEBOOK.ipynb
```

Add `--html notebooks/ANOTHER_REPORT.html` for a readable snapshot with the
code inputs hidden. Tables, collapsible provenance and embedded plots remain
visible. The HTML destination must also be fresh. The notebook retains the
editable code cells; its execution metadata records the source-notebook hash.

Manual notebook execution uses environment parameters
`KEEP_COMPARISON_CONFIG` and `KEEP_COMPARISON_OUTPUT`. The executor saves failed
notebooks for diagnostics, marks their metadata `failed`, and exits nonzero.
It does not turn a failed assertion into presentation success. Jupyter and
PyHealth's Dask reader need local sockets; some managed sandboxes must be
configured to allow them.

## Validation and remaining work

Run the existing and comparison synthetic suites with:

```sh
MPLCONFIGDIR=.matplotlib-cache \
uv run --locked python -B \
  -m unittest discover -s tests -v
```

Contract unit fixtures are deliberately labeled test data and never supply a
real baseline bundle. Negative controls mutate history fields, an edge, a
target, an integer count and an ID/value association. Tests verify honest
independent row/column permutations, full coverage, duplicate axes/records,
checksum failure, unknown settings and missing/shared reference lineage.
The real adapter is checked against hand-derived graph/target/count examples.
CLI regressions verify worker-option validation, default and explicit worker
forwarding, exact one-versus-two-worker report equality, safe missing-API and
configuration errors, and report outcomes when temporary-file cleanup fails.
The reference interpreter defaults to the current uv environment; explicit
interpreter paths remain covered.

Missing released raw-stage producers and matched author artifacts remain
separate coverage gaps even when reconstruction comparisons pass. Machine-local
evidence reports and generated exports are deliberately not part of this
repository; regenerate fresh synthetic results with the commands above. Model
training and published result replication are outside this harness.

## Corrected baseline consumer contract (2026-11-28)

The baseline explicitly declares `graph_include_root=True` separately from
`include_root=False`. Disease root `4274025` is a depth-zero node in both
filtered and uncut direct graphs. Filtered graph nodes are the counting
vocabulary plus the root; direct parent-to-child edges are induced from the
independently loaded hierarchy. Matrix axes, targets and presence exclude root.
Neither traversal nor counting policy changes: closure, all_retained, depth
five, two distinct diagnoses per patient. Retained sources map to themselves.

Old bundles without the explicit graph-root marker are `incomparable`, even
if both sides omit it. Graph node row IDs and matrix coordinates remain
independent; complete row and column permutations are accepted by concept ID.
The schema stays `keep-comparison-v1`, with its existing table columns/files.

`keep_comparison.consumer` computes direct-graph ancestor-or-self sets,
descendant-or-self subsumer counts, IC, isolates and Resnik/Lin for each
small synthetic graph. Closure-declared depths are compared as metadata;
missing direct paths never create edges. Pairs without common ancestors
have no similarity result, and Lin with a zero denominator is zero, following
the read-only KEEP `utils.py` specification. Automatic pair enumeration is
limited to explicitly synthetic graphs of at most 100 nodes; no all-pairs
real-vocabulary export is provided.

Count canonicalization rejects malformed axes, coordinates, targets and
presence and verifies exact reconstruction of the sparse matrix from every
patient's presence set. Checks cover symmetry, prevalence diagonal, patient
bounds and aligned dense/sparse equality, preserving zero rows and count-one
entries. Canonical nonzero tuples include identities, integer counts,
`ln(count)` and `min((count/50)**0.75, 1)`. Integer/identity/coverage comparison
is exact; derived floats use relative and absolute tolerance `1e-12`.
Fixed GloVe settings are analysis conventions; the released trainer chooses
an adaptive cutoff, and no embeddings are trained here.

The runner records `consumers` beside the four boundaries. Its hand-derived
baseline oracle checks both producers separately, so matching errors cannot
establish success. Required assertions reject consumer errors or unavailable
producers. Fresh notebook review cases cover original vocabulary, vocabulary
sentinel rows, retired ICD sources and mixed mapping targets. The sentinel
variant adds concept zero and zero-endpoint ancestry/Is-a rows without the
deferred Maps-to-zero mapper probe. Each producer's four domain outputs must
match its own sentinel-free outputs. Input digests differ by design.

See [current execution evidence](comparison-validation.md) for revisions,
source fingerprints, commands and the fresh notebook/HTML exports.
