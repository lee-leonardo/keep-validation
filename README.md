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

Five research notebooks from PyHealth PR #1661 are preserved in
[`notebooks/pyhealth-pr1661/`](notebooks/pyhealth-pr1661/README.md), with saved
outputs cleared and original source hashes recorded. Accompanying helpers,
regression tests, Rishab Shah’s depth/mortality study and upstream authorship
and license notices are also preserved. The notebooks retain their
original helper imports and are not yet executable from KEEP ETL. The index
lists the required porting work. The existing expanded relationship notebook
remains intact; upstream library contributions can use focused synthetic
tests and minimal examples while the research notebooks live here.

Two ontology-only audits use Athena without patient data:

- [Closure and orphan-rescue experiments](keep_comparison/README.md):
  `keep_comparison.ontology_audit` measures policy effects and exports witnesses.
- [OMOP loader equivalence and performance](pyhealth_comparison/README.md):
  `pyhealth_comparison.omop_loader_audit` compares old/optimized factories
  under identical settings in fresh processes.

These audits use CLI reports and separate READMEs, rather than notebooks.

The import deliberately excludes local configuration, caches, run directories,
reports, HTML exports, executed notebook copies, and superseded notebooks.
These files stay local. The ignore policy allows only the maintained source
and explicit generated fixture files.

## Run the notebook and comparisons

The evidence is the exact comparison of independently produced histories,
graphs, roll-up targets and raw counts on identical inputs. Source revisions
and hashes identify what ran; they do not establish parity. Fixture seeds,
hash seeds, inputs and comparison settings remain controlled. Working-tree
changes are recorded and must stay stable during a run; a clean Git history
is not required.

Use the current `codex/keep-preprocessing-reference` branch of
[lee-leonardo/keep](https://github.com/lee-leonardo/keep) as the reference source.
The released KEEP base alone does not supply `keep_reference`. On 2026-11-24,
GitHub reported `2f1ab017035171b6bab4cdd4c9001fc6770ef337`; this is the
revision recorded in [`comparison.example.toml`](comparison.example.toml).
PyHealth is the selected local development checkout at
`46261db82f68ecd5820c204f333f288a6720ce13`.

From this repository root, set up once:

```sh
gh repo clone lee-leonardo/keep .references/keep -- --branch codex/keep-preprocessing-reference --single-branch
uv sync --locked
```

`uv` creates this project's `.venv` with Python 3.12, PyHealth, notebook and
test dependencies. `pyproject.toml` installs the selected PyHealth checkout
editable from `../PyHealth-worktrees/keep-cooccurrence`; its environment is
not modified. If your checkout lives elsewhere, update that source path and
`[pyhealth].checkout` in the comparison config, then run `uv lock` and
`uv sync --locked`. `uv.lock` replaces the old partial notebook lock and
`.notebook-runtime` overlay. KEEP uses the same Python in a separate process.

To refresh KEEP after parallel changes, resolve the branch on GitHub first:

```sh
gh api repos/lee-leonardo/keep/branches/codex/keep-preprocessing-reference --jq .commit.sha
git -C .references/keep fetch origin codex/keep-preprocessing-reference
git -C .references/keep merge --ff-only origin/codex/keep-preprocessing-reference
```

Record the resolved SHA in `[keep].revision` before the next run. The checkout
HEAD must match that selected revision. Refresh between runs; execution does
not fetch or change branches. Both reference code and generated outputs stay
ignored. The PyHealth path is explicitly selected, never discovered.

Run comparisons and export the notebook with the same environment:

```sh
uv run --locked python -B -m keep_comparison \
  --config comparison.example.toml --output NEW_SYNTHETIC_RUN

uv run --locked python -B -m keep_comparison.execute_notebook \
  --config comparison.example.toml --run-output ANOTHER_NEW_SYNTHETIC_RUN \
  --output notebooks/executed.ipynb --html notebooks/report.html
```

For interactive editing, run `uv run --locked jupyter lab` from this root,
open the source notebook and select the environment's **Python 3** kernel.
No global kernel installation or `PYTHONPATH` override is needed.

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
uv run --locked python -B \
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
uv run --locked python -B \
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
uv run --locked python -B \
  -m unittest discover -s tests -v
```

The tests exercise the OMOP CLI, both MIMIC readers and their task caches,
MIMIC/OMOP matrix parity, and the folder-based MIMIC-IV CLI on generated
compressed tables. They also check worker-option validation and forwarding,
exact report parity with one versus two workers, safe configuration errors,
missing task APIs and report cleanup failures. PyHealth starts a local Dask
scheduler. The exact count assertions use generated synthetic fixtures.
