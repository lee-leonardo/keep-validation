"""Author the parameterized comparison notebook from shared, tested APIs."""

import json
from pathlib import Path
from textwrap import dedent


def create(path):
    cells = []

    def cell(kind, source, *, parameters=False):
        value = {
            "cell_type": kind,
            "metadata": {},
            "source": dedent(source).strip() + "\n",
            "id": f"comparison-{len(cells):02d}",
        }
        if kind == "code":
            value.update(execution_count=None, outputs=[])
        if parameters:
            value["metadata"]["tags"] = ["parameters"]
        cells.append(value)

    cell(
        "markdown",
        """
    # KEEP × PyHealth
    ## Explore preprocessing, from diagnosis to patient counts

    Compare two implementations on the **same generated CSVs**. Inspect patient
    records, direct and closure graphs, ancestor targets, and exact raw counts.
    The notebook runs both sides independently and keeps native IDs visible.

    **Use it:** edit the selections below, then **Run All**. Each run creates a
    fresh result folder. The saved HTML is a readable snapshot; the notebook
    provides the editable code and selections.

    **What equality supports:** agreement between a labeled KEEP reconstruction
    and pinned PyHealth on these synthetic inputs. Matched author artifacts and
    published-result replication remain unestablished.
    """,
    )
    cell(
        "code",
        """
    # Parameters — edit these, then Run All.
    import os
    from pathlib import Path
    from uuid import uuid4

    PROJECT_ROOT = Path.cwd()
    if PROJECT_ROOT.name == 'notebooks':
        PROJECT_ROOT = PROJECT_ROOT.parent
    os.chdir(PROJECT_ROOT)
    CONFIG_PATH = Path(os.environ.get('KEEP_COMPARISON_CONFIG', 'comparison.example.toml'))
    RUN_DIR = Path(os.environ.get('KEEP_COMPARISON_OUTPUT',
                                str(PROJECT_ROOT / '.comparison-runs' / ('run-' + uuid4().hex[:10]))))
    PATIENT_ID = 'p1'       # p1, p2, p3, empty, p5, p6; '' shows every patient
    DIAGNOSIS_ID = 'd1'     # Diagnosis identity within PATIENT_ID
    SOURCE_CONCEPT = '600'  # Deep multi-parent source; '' shows every source
    MATRIX_PAIR = ('100', '700')
    GRAPH_VIEW = 'uncut'    # 'uncut' or 'retained'
    MAX_ROWS = 24
    RUN_REVIEW_CASES = True # Recompute mapping and vocabulary sentinel regressions and timestamp checks
    """,
        parameters=True,
    )
    cell(
        "markdown",
        """
    ### 1 · Run the comparison

    KEEP runs as a subprocess in the explicitly selected sibling checkout.
    PyHealth uses its own OMOP reader, mapper, hierarchy, ancestor processor and
    CPU sparse counter. Common raw files are the only shared domain inputs.
    Source fingerprints and input digests are recorded before comparison.
    """,
    )
    cell(
        "code",
        """
    import contextlib
    import copy
    import io
    import json
    from IPython.display import Markdown, display
    from numpy.testing import assert_array_equal
    from keep_comparison import BOUNDARIES
    from keep_comparison.compare import aligned_dense, assert_required, canonical, compare_bundles
    from keep_comparison.runner import load_config, run
    from keep_comparison import notebook_views as view
    from keep_comparison.notebook_workflow import load_results, regression_suite, timestamp_probes

    assert (PROJECT_ROOT / 'keep_comparison').is_dir(), 'Start the kernel from KEEP ETL.'
    assert GRAPH_VIEW in ('uncut', 'retained')
    RUN_DIR.parent.mkdir(parents=True, exist_ok=True)
    RUN_DIR.mkdir(mode=0o700)  # An explicit existing folder is refused.
    config = load_config(CONFIG_PATH)
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        summary = run(CONFIG_PATH, RUN_DIR / 'baseline')
    bundles = load_results(RUN_DIR / 'baseline', summary)
    view.style()
    view.overview(summary, bundles)
    view.diagnostics(summary)
    """,
    )
    cell(
        "markdown",
        """
    ### 2 · Inputs, matched settings, and source trace

    Both bundles must name the same input SHA-256 values. Patient and diagnosis
    IDs are opaque text; ICD leading zeros survive. Canonical concepts take
    precedence over ICD fallback. The person table preserves empty patients.

    Datetime precedes date, dates become midnight, and missing times stay null.
    The current PyHealth adapter accepts **whole-second, timezone-naive input**.
    It rejects fractional-second input. KEEP additionally supports microseconds;
    its precision guard is exercised separately below.
    """,
    )
    cell(
        "code",
        """
    view.provenance(summary, bundles)
    view.inputs(config, summary, min(MAX_ROWS, 8))
    view.details('Runtime and complete harness fingerprints', {'runtime': summary['runtime'], 'harness_fingerprints': summary['harness_source']})
    """,
    )
    cell(
        "markdown",
        """
    ### 3 · Patient histories

    Compare raw records before roll-up or prediction censoring. Each record is
    keyed by patient and original diagnosis ID. Identical copies collapse;
    conflicting copies fail. Use `PATIENT_ID` to inspect another patient, or an
    empty string for the full generated cohort. The `empty` patient has membership
    and no diagnosis rows.
    """,
    )
    cell("code", "view.paired_histories(bundles, PATIENT_ID, MAX_ROWS)")
    cell(
        "markdown",
        """
    ### 4 · Ontology graphs

    Solid arrows are direct parent-to-child `Is a` edges. Dashed arrows are
    closure-only links used for traversal, stored separately from direct edges.
    Vertical placement uses minimum root depth from closure; the direct graph
    can have a different path length. Blue nodes are retained targets; orange
    nodes remain available for traversal, including the graph-only root. The corrected profile declares
    `graph_include_root=True` while `include_root=False` still excludes root
    targets and matrix axes. Older root-excluded graph runs are historical.

    Change `GRAPH_VIEW` to inspect the retained graph. The exact comparison
    always checks **both retained and uncut graphs**, including isolated nodes.
    """,
    )
    cell(
        "code",
        """
    view.graph_view(bundles, RUN_DIR / 'figures', retained=GRAPH_VIEW == 'retained')
    view.graph_tables(bundles, MAX_ROWS)
    """,
    )
    cell(
        "markdown",
        """
    ### 5 · Ancestor targets and policy choices

    A retained source maps to itself. A deep source collects eligible ancestors
    under `all_retained`; root exclusion and cutoff five apply to targets.
    Empty results keep their source, depth and failure reason.

    The policy experiment is **PyHealth-only**, checked against hand-derived
    expectations. It explains the selected reconstruction policy without
    contributing additional KEEP-equivalence coverage.
    """,
    )
    cell(
        "code",
        """
    view.rollup_table(bundles, SOURCE_CONCEPT, MAX_ROWS)
    if bundles['pyhealth'] is not None:
        from keep_comparison.pyhealth_adapter import policy_experiment
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            policies = policy_experiment(config)
        view.frame([{'Experiment': name, 'Source': source, 'Targets': targets}
                    for name, sources in policies.items() for source, targets in sources.items()])
        expected = json.loads((config['inputs']['directory'] / 'expected.json').read_text())
        assert set(policies['baseline']['600']) == set(expected['x_all_retained'])
        assert set(policies['first_retained']['600']) == set(expected['x_first_retained'])
        assert policies['direct_only']['800'] == expected['direct_800']
    """,
    )
    cell(
        "markdown",
        """
    ### 6 · Raw co-occurrence counts

    A target is present after **two distinct diagnoses** reach it across a
    complete patient history. Each patient contributes once per present pair.
    Diagonals count patient prevalence; both triangles, count-one values and
    zero rows remain. Raw counts remain unchanged. Consumer checks additionally compare natural-log
    counts and fixed GloVe weights (`x_max=50`, `alpha=0.75`); these are analysis
    settings, not released adaptive trainer preparation parity.

    The table preserves each side's native axis order. The heatmaps use a common
    numeric concept order only after checking complete row and column coverage.
    For example, `20` is a zero row and `1100` has a prevalence count of one.
    """,
    )
    cell(
        "code",
        "view.matrix_view(bundles, RUN_DIR / 'figures')\nview.frame([{'Implementation': side, **result} for side, result in summary['consumers'].items()])",
    )
    cell(
        "markdown",
        """
    ### 7 · Follow one diagnosis into a matrix entry

    Read the target union for the selected diagnosis, then the patient's
    qualifying presence set. The final table lists every generated patient
    contributing to `MATRIX_PAIR`. A diagnosis with several convergent targets
    still contributes one occurrence to each target.
    """,
    )
    cell("code", "view.diagnosis_trace(bundles, PATIENT_ID, DIAGNOSIS_ID, MATRIX_PAIR)")
    cell(
        "markdown",
        """
    ### 8 · Recompute the reviewed regression cases

    Retired ICD sources retain valid mappings. Raw mapping targets remain
    visible even when roll-up later classifies them as outside-domain or
    unknown. Mapping and vocabulary sentinel cases run both implementations on fresh generated
    inputs using current source fingerprints.

    The precision checks run KEEP alone: seven fractional digits must be
    rejected, while six digits remain exact. This is separate from the current
    whole-second cross-implementation domain. Set `RUN_REVIEW_CASES=False` to
    skip these extra runs; the notebook will label that coverage as skipped.
    """,
    )
    cell(
        "code",
        """
    regressions = {}
    time_checks = None
    if RUN_REVIEW_CASES:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            regressions = regression_suite(CONFIG_PATH, RUN_DIR / 'review-cases')
            time_checks = timestamp_probes(config, RUN_DIR)
        view.frame([{'Case': result['description'], 'Boundary': view.LABELS[b], 'Result': r['status']}
                    for result in regressions.values() for b, r in result['summary']['boundaries'].items()])
        for result in regressions.values():
            display(Markdown('**' + result['description'] + ' — raw mapping example**'))
            view.frame(result['example'])
            view.diagnostics(result['summary'])
        view.frame(time_checks['checks'])
    else:
        display(Markdown('**Review cases skipped.** The results below cover the baseline only.'))
    """,
    )
    cell(
        "markdown",
        """
    ### 9 · Check that an incorrect result is caught

    This experiment adds one to a count in a copy of the actual KEEP bundle.
    The consumer contract must reject the corrupted count.
    The original baseline bundle remains the one used by every required assertion.
    """,
    )
    cell(
        "code",
        """
    if all(bundles.values()):
        changed = copy.deepcopy(bundles['keep'])
        changed['artifacts']['counts.tsv'][0]['count'] = str(int(changed['artifacts']['counts.tsv'][0]['count']) + 1)
        negative = compare_bundles(changed, bundles['pyhealth'])
        view.frame([{'Experiment': 'Injected count error', 'Expected': 'error',
                     'Actual': negative['counts']['status'],
                     'Error type': negative['counts'].get('error_type')}])
        assert negative['counts']['status'] == 'error'
    """,
    )
    cell(
        "markdown",
        """
    ### 10 · Exact assertions and claim coverage

    All boundary diagnostics have been displayed before this cell. Missing,
    incomparable, erroneous or different required results fail execution.
    These are literal structure and integer-array assertions, followed by the
    fresh regression assertions when enabled.
    """,
    )
    cell(
        "code",
        """
    assert_required(summary)
    keep_records = canonical(bundles['keep'], 'histories')
    pyhealth_records = canonical(bundles['pyhealth'], 'histories')
    assert keep_records == pyhealth_records
    assert canonical(bundles['keep'], 'graphs') == canonical(bundles['pyhealth'], 'graphs')
    assert canonical(bundles['keep'], 'rollup') == canonical(bundles['pyhealth'], 'rollup')
    common_axis = canonical(bundles['keep'], 'counts')['rows']
    assert_array_equal(aligned_dense(bundles['keep'], common_axis), aligned_dense(bundles['pyhealth'], common_axis))
    for result in regressions.values():
        assert_required(result['summary'])
    if RUN_REVIEW_CASES:
        assert all(regressions['vocabulary_sentinel']['unchanged'].values())
    if time_checks is not None:
        assert all(check['passed'] for check in time_checks['checks'])
    view.frame([{'Claim': 'Independent synthetic reconstruction', 'Coverage': 'All four boundaries equal'},
                {'Claim': 'Reviewed mapping regressions', 'Coverage': 'Four cases equal' if RUN_REVIEW_CASES else 'Skipped'},
                {'Claim': 'Matched author artifacts', 'Coverage': 'Missing reference'},
                {'Claim': 'Published model results', 'Coverage': 'Unestablished'}])
    display(Markdown(summary['claim']))
    print('Required equality assertions passed.')
    """,
    )
    cell(
        "markdown",
        """
    ### Keep using this notebook

    Change the parameter cell and Run All to explore another selection. An
    automatic run folder avoids overwriting earlier evidence. An explicit
    `KEEP_COMPARISON_OUTPUT` must name a new directory. For manual editing, launch `uv run --locked jupyter lab`
    from the project root and select its Python 3 kernel.

    Fresh results contain `baseline/summary.json`, independent bundles, two
    exportable figures in `figures/`, and optional `review-cases/` plus
    `timestamp-probes.json`. The local request files and reader caches stay
    separate from the presentation output. Full provenance is expandable above
    and available in every manifest.

    To execute and export a readable HTML snapshot from KEEP ETL:

    ```sh
    uv run --locked python -B -m keep_comparison.execute_notebook \\
      --config comparison.example.toml --run-output NEW_RUN_DIRECTORY \\
      --output notebooks/NEW_EXECUTED_NOTEBOOK.ipynb --html notebooks/NEW_REPORT.html
    ```

    Setup and the headless API are documented in `docs/comparison.md`. All
    examples here use generated data. The existing ETL private-data workflow
    remains a separate entry point.
    """,
    )
    notebook = {
        "cells": cells,
        "metadata": {
            "title": "KEEP and PyHealth preprocessing comparison",
            "kernelspec": {
                "display_name": "KEEP comparison (pinned PyHealth)",
                "language": "python",
                "name": "keep-comparison-local",
            },
            "language_info": {"name": "python", "version": "3.12"},
        },
        "nbformat": 4,
        "nbformat_minor": 5,
    }
    path = Path(path)
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(notebook, indent=1) + "\n")


if __name__ == "__main__":
    create(
        Path(__file__).resolve().parents[1]
        / "notebooks"
        / "keep_pyhealth_equivalence.ipynb"
    )
