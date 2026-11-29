# Run the KEEP research studies

The five maintained notebooks live in [`notebooks/research`](../notebooks/research/).
Their helpers live in [`keep_comparison/research`](../keep_comparison/research/README.md).
The original notebooks, helpers, tests, license and author history remain frozen
in [`notebooks/pyhealth-pr1661`](../notebooks/pyhealth-pr1661/README.md).

## Environment

Run these commands from the KEEP ETL project root. Supply an existing public
PyHealth checkout containing commit `263f709e9e0660ed6e5976ae8955c667fbc3e929`:

```sh
python3 -m keep_comparison.research.runtime --source ../PyHealth
uv sync --project research --locked
```

The bootstrap reads that checkout and creates a detached local copy under
`.research-runtime/PyHealth`. It refuses to overwrite an existing copy.
An older sibling may not contain the pinned commit; in that case supply the
public checkout used for the preservation snapshot instead. No sibling branch
or source is changed. The local copy and virtual environment are ignored.

The separate `research/pyproject.toml` and lock install this library into
`research/.venv`; the original KEEP ETL environment and dependency pin remain
intact. Do not change PyHealth imports with `PYTHONPATH`. Every maintained
notebook verifies the installed package location, pinned revision, clean
library source and absence of upstream `examples` imports. Source fingerprints
and environment versions accompany each execution.

## Execute

```sh
uv run --project research --locked python -m keep_comparison.research.execute \
  --output-dir .synthetic-research-new
```

The output directory must be fresh and inside KEEP ETL. Each notebook gets a
fresh kernel using the research environment; execution stops on its first
cell error and the command returns nonzero if any notebook fails. Executed
notebooks and `execution-manifest.json` are written to the output directory,
including failures for diagnosis. Select one study with, for example,
`--notebook keep_occurrence_rule_ablation`.

For interactive use, run `uv run --project research --locked jupyter lab`
from the project root, open a notebook in `notebooks/research/` and select
the environment's Python kernel. The first cell checks the selected runtime.
The command-line executor does not install or modify global kernel specs.

All notebook defaults use invented inputs. Environment-provided Athena paths
are not consumed. Real-input cells remain explicit human opt-ins; agent
verification does not use them. Historical Athena results in Markdown are
retained as historical narrative, separate from the fresh synthetic output.

## Tests and depth/mortality smoke

```sh
MPLCONFIGDIR="$PWD/.matplotlib-cache" uv run --project research --locked \
  python -m unittest discover -s tests/research -v

MPLCONFIGDIR="$PWD/.matplotlib-cache" uv run --project research --locked \
  python -m keep_comparison.research.mimic4_keep_depth_ablation_logistic_regression \
  --depths 2 5 --reference 5 --seeds 1 --epochs 1 --workers 1 \
  --out .synthetic-research-depth-smoke.json
```

The smoke runs both matrix comparisons and next-admission mortality training
on generated MIMIC-shaped inputs. It uses one seed and one epoch to verify
integration; it does not establish clinical or model-quality findings.
The original driver's broader defaults remain available. Kernel execution
and the driver's Dask scheduler require local sockets; a restricted sandbox
may require permission for those processes.

## Recorded verification

Verified 2026-11-29 on Python 3.12.12, with the pinned PyHealth revision above.
All 81 original ported regression tests pass. All five notebooks run in fresh
kernels, including their hand-derived correctness assertions and negative
controls. The exact source identities and repeat-run result digests are in
[`validation.json`](validation.json). Canonical comparisons exclude timing
and environment metadata; raw counts, traces and association measures remain
in the comparison. Source notebooks stay output-free.

The depth/mortality smoke passes for depths 2 and 5, with matrix alignment and
four model arms (ICD, depth 2, depth 5 and uncut), one seed and one epoch.
No private inputs were read. The existing expanded ETL prototype and the
independent KEEP/PyHealth equivalence notebook were not replaced. The runnable
copies use a nested `notebooks/research/` directory rather than the planner's
suggested top-level paths, preserving both expanded studies without collision.
