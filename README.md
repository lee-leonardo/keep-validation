# keep-validation

Validation harness and presentation notebook for KEEP preprocessing with
PyHealth. The source modules retain the `keep_etl` and `keep_comparison` names.
This repository is private while the initial implementation is reviewed.

`main` contains an empty bootstrap commit. The initial source import lives on
`codex/initial-import` so components and history can be cleaned before merging.
The enclosing workspace's Git history is not imported.

## What is included

- `keep_comparison/`: independent sibling orchestration, exact comparisons,
  source/input fingerprints, generated regression cases, and notebook views.
- `notebooks/keep_pyhealth_equivalence.ipynb`: parameterized notebook source.
- `fixtures/comparison-v1/`: generated OMOP/Athena inputs and hand-derived
  expectations, with no real patient data.
- `keep_etl/`: the existing OMOP and MIMIC sanity-check workflows.
- `tests/`: synthetic comparison and ETL regression tests.

The import deliberately excludes local configuration, caches, run directories,
reports, HTML exports, executed notebook copies, and superseded notebooks.
These files stay local. The ignore policy allows only the maintained source
and explicit generated fixture files.

## Run the notebook and comparisons

Use Python 3.12 with PyHealth installed from the checkout selected in
[`comparison.example.toml`](comparison.example.toml). The example pins PyHealth
to `46261db82f68ecd5820c204f333f288a6720ce13` and KEEP to
`2f1ab017035171b6bab4cdd4c9001fc6770ef337`, the head of
[lee-leonardo/keep#1](https://github.com/lee-leonardo/keep/pull/1). That pull
request adds the fork-local `keep_reference` implementation on top of the
released KEEP base `89cb4823212d1a89cd57bb717731b68e7f10c789`; the released
base alone does not provide it. The pinned KEEP revision must equal the
checkout's `HEAD`, and the harness records source-file, working-tree diff and
untracked-file hashes in every run, so a divergent copy is rejected.

PyHealth is open source, and its pinned revision is a work-in-progress state
rather than a released version; it is being prepared for merge upstream.
<!-- TODO(pyhealth): link the public PyHealth fork or pull request once the
     integration is published. -->

The current example uses `../PyHealth-worktrees/keep-cooccurrence` and `../keep`.
Edit an explicitly selected local config when your checkouts are elsewhere.
No sibling source, dependencies or dataset is vendored into this repository.

From this repository root, using the configured PyHealth environment:

```sh
../PyHealth-worktrees/keep-cooccurrence/.venv/bin/python -B -m keep_comparison \
  --config comparison.example.toml --output NEW_SYNTHETIC_RUN

uv --cache-dir .uv-cache pip install \
  --python ../PyHealth-worktrees/keep-cooccurrence/.venv/bin/python \
  --target .notebook-runtime -r requirements-notebook.lock

../PyHealth-worktrees/keep-cooccurrence/.venv/bin/python -B \
  -m keep_comparison.execute_notebook --config comparison.example.toml \
  --run-output ANOTHER_NEW_SYNTHETIC_RUN \
  --output notebooks/executed.ipynb --html notebooks/report.html
```

The environment also needs `nbclient`, `nbformat`, `nbconvert`, NumPy, pandas,
Matplotlib and NetworkX. The separate notebook lock captures the kernel-only
packages; it is not a complete standalone environment lock. Capture the
complete environment locally with `uv pip freeze --python <the configured
Python> > requirements-environment.lock`; that record is intentionally not
published yet. The harness also records the runtime package versions in every
comparison run.

The notebook includes side-by-side tables and graphs, count heatmaps, editable
patient/diagnosis/concept selections, a diagnosis-to-count trace, current
mapping and timestamp regressions, and literal equality assertions. All run
and export destinations must be fresh. Generated outputs remain ignored.

See [the API and rerun guide](docs/comparison.md) for the bundle contract,
source identity checks and notebook parameters. Passing synthetic comparisons
establish reconstruction agreement. Matched author-artifact parity and
published-result replication remain unestablished. The current PyHealth
adapter accepts timezone-naive whole-second inputs; fractional-second support
remains a separate API extension.

## Existing ETL commands

The MIMIC route uses the public `keep_condition_history_v2` task and sparse
counter. The diagnosis-only OMOP route retains its local CSV aggregation.
Keep real input locations in explicitly selected private configuration and
place cohort-derived outputs in approved storage.

## Run MIMIC and Athena privately

From the KEEP ETL root, substitute your authorized input, cache, and report
paths. The report's parent directory must already exist, and the report
filename must be new. Use a report filesystem that supports hard links.

```sh
pyhealth_checkout="../PyHealth-worktrees/keep-cooccurrence"
PYTHONPATH="$pyhealth_checkout" "$pyhealth_checkout/.venv/bin/python" -B \
  -m keep_etl \
  --mimic-root "/path/to/mimic" \
  --athena-directory "/path/to/athena" \
  --vocabulary-release "YOUR_ATHENA_RELEASE" \
  --cache-dir "/path/to/private/cache" \
  --report "/path/to/private/keep-mimic-report.json"
```

- For MIMIC-IV (the default), pass the directory containing `hosp/` and
  `icu/`. PyHealth reads `hosp/patients.csv.gz`,
  `hosp/admissions.csv.gz`, `hosp/diagnoses_icd.csv.gz`, and
  `icu/icustays.csv.gz`.
  PyHealth's KEEP task uses admission, sequence number, ICD code, and ICD
  version to distinguish diagnoses within a patient. The first run with
  the public v2 task builds a fresh history cache and can reuse the
  normalized event cache.
- For MIMIC-III, add `--mimic-version 3` and pass the directory containing
  `PATIENTS.csv.gz`, `ADMISSIONS.csv.gz`, `DIAGNOSES_ICD.csv.gz`, and
  `ICUSTAYS.csv.gz`. Both readers also accept the corresponding uncompressed
  CSVs.
- `--num-workers N` (default: 1) sets the Dask worker count for MIMIC table
  loading. Raise it for a large cohort on a private machine; the count does
  not affect the produced report.
- The Athena directory contains the tab-separated `CONCEPT.csv`,
  `CONCEPT_RELATIONSHIP.csv`, and `CONCEPT_ANCESTOR.csv`. Use the actual
  vocabulary release as the label. It contributes to the task cache key
  alongside a digest of the effective mapping.
- Use approved private storage for the cache and report. PyHealth's event
  and task caches contain patient IDs and diagnosis histories. The report
  contains vocabulary IDs and cohort aggregates and is written with mode
  `0600`.

The MIMIC run uses the supplied cohort and complete diagnosis histories.
For a small sanity check, supply a bounded cohort with internally consistent
tables and complete histories for its patients.

## Read the report

The MIMIC report (schema 3) identifies the MIMIC version, vocabulary
release, and KEEP profile. It uses the SNOMED Disease root `4274025`,
minimum closure depth at most five, root exclusion, `all_retained`, and
closure overlays. Each axis lists `rollup.retained_codes` in PyHealth graph
entity ID order. `graph_entity_ids[i]` identifies the corresponding node in
the uncut graph.

`shape` and zero-based `entries` triples `[row, column, count]` represent
the sparse matrix. Missing coordinates are zero. The diagonal is patient
prevalence, and both directions of an off-diagonal pair hold the same
patient count. A condition is present after two distinct diagnoses roll up
to it, including across visits. Check `counts` for patient totals, patients
with present targets, unique diagnoses, and mapped and unmapped diagnoses.
Patients with empty histories count toward the cohort total. A diagnosis
with several targets still counts once in the mapping totals.

## Run the diagnosis-only OMOP path

The existing TOML entry point remains available and uses the same PyHealth
roll-up factory and ordered retained axes. It keeps the local CSV aggregation
and its schema 2 diagnostics. Copy [`config.example.toml`](config.example.toml)
to a private location and fill in the placeholders. Relative paths resolve
against the config's directory. Set `event_delimiter = "\t"` for TSV.
Set `path_source = "direct"` to compare roll-up using the exported `Is a`
edges alone.

```sh
pyhealth_checkout="../PyHealth-worktrees/keep-cooccurrence"
PYTHONPATH="$pyhealth_checkout" "$pyhealth_checkout/.venv/bin/python" -B \
  -m keep_etl --config "/path/to/private/config.toml"
```

The UTF-8 diagnosis extract requires `person_id`, `condition_occurrence_id`,
`condition_concept_id`, `condition_source_value`, `visit_occurrence_id`, and
at least one of `condition_start_date` or `condition_start_datetime`. Blank
visit IDs are allowed. A nonzero canonical concept ID takes precedence.
Zero or blank uses an `ICD9CM:code` or `ICD10CM:code` source value as a
fallback. The local harness holds the diagnosis rows in memory to accept
arbitrary row order. Patient totals cover individuals with at least one
diagnosis row.

## Run the synthetic tests

```sh
pyhealth_checkout="../PyHealth-worktrees/keep-cooccurrence"
PYTHONPATH="$pyhealth_checkout" "$pyhealth_checkout/.venv/bin/python" -B \
  -m unittest discover -s tests -v
```

The tests exercise the OMOP CLI, both MIMIC readers and their task caches,
MIMIC/OMOP matrix parity, and the folder-based MIMIC-IV CLI on generated
compressed tables. PyHealth starts a local Dask scheduler. The exact count assertions use generated synthetic fixtures.
