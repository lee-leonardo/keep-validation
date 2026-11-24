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
  it; this session makes no sibling library edits.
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

The public example assumes `../keep`, like the existing sibling PyHealth
integration. Paths in `comparison.example.toml` resolve against that file.
There is no checkout search, automatic clone, runtime source patch or branch
operation. Both selected library directories must be their own Git roots,
at the configured SHA. Imported PyHealth must resolve to that exact checkout.
The harness records source-file hashes, relevant diff hashes, untracked source
hashes, dependency-file hashes, Python/package versions, and input checksums.
Both source identities are checked again after computation.

The initial input API requires generated `fixtures/comparison-v1` and its
fixture marker. It does not discover private configs, inputs, caches or runs.
The marker is a declaration for this synthetic workflow, not a security
authenticator for arbitrary input directories. Real-data use is not validated
or accepted by this checkpoint.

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

Use the existing Python environment with editable PyHealth installed from the
configured checkout; no additional `PYTHONPATH` for a library is needed. The
example configuration pins KEEP to `89cb4823212d1a89cd57bb717731b68e7f10c789`
and PyHealth to `46261db82f68ecd5820c204f333f288a6720ce13`.
If creating an ETL-owned environment instead, install the explicitly selected
local PyHealth checkout editable there, then point the kernel at that Python.
This session reused the existing environment and did not change its packages.

From the KEEP ETL root:

```sh
MPLCONFIGDIR=.matplotlib-cache \
../PyHealth-worktrees/keep-cooccurrence/.venv/bin/python -B -m keep_comparison \
  --config comparison.example.toml --output NEW_SYNTHETIC_RUN
```

To generate a separate fresh fixture, then select it in a local comparison
config:

```sh
../PyHealth-worktrees/keep-cooccurrence/.venv/bin/python -B -m keep_comparison \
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

Notebook-only dependencies were installed under this ETL root, leaving the
sibling environment unchanged:

```sh
uv --cache-dir .uv-cache pip install \
  --python ../PyHealth-worktrees/keep-cooccurrence/.venv/bin/python \
  --target .notebook-runtime ipykernel
```

The installed notebook-only versions are captured in
`requirements-notebook.lock`. For an equivalent fresh installation, replace
`ipykernel` in that command with `-r requirements-notebook.lock`.

That existing environment already supplies `nbclient`, `nbformat` and NumPy.
It also supplies pandas, Matplotlib, NetworkX and `nbconvert` for the current
presentation and HTML export. Their runtime versions are now recorded in the
comparison provenance. No additional packages were installed for this update.
`execute_notebook` creates a temporary workspace kernel specification with the
current Python executable, setting `PYTHONPATH` only for notebook dependencies
in `.notebook-runtime`. It runs from the ETL root, records the runtime, and
removes the temporary kernel spec. It does not register a global kernel.

```sh
../PyHealth-worktrees/keep-cooccurrence/.venv/bin/python -B \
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
PyHealth's Dask reader need local sockets; the managed sandbox may require the
specific execution permission granted for the synthetic validation here.

## Validation and remaining work

Run the existing and comparison synthetic suites with:

```sh
MPLCONFIGDIR=.matplotlib-cache \
../PyHealth-worktrees/keep-cooccurrence/.venv/bin/python -B \
  -m unittest discover -s tests -v
```

Contract unit fixtures are deliberately labeled test data and never supply a
real baseline bundle. Negative controls mutate history fields, an edge, a
target, an integer count and an ID/value association. Tests verify honest
independent row/column permutations, full coverage, duplicate axes/records,
checksum failure, unknown settings and missing/shared reference lineage.
The real adapter is checked against hand-derived graph/target/count examples.

Missing released raw-stage producers and matched author artifacts remain
separate coverage gaps even when reconstruction comparisons pass. The source
import excludes machine-local evidence reports and generated exports. Regenerate
fresh synthetic results with the commands above. Model training and published
result replication are outside this harness.
