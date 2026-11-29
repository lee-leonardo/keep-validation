# PyHealth PR #1661 notebook preservation

Copied 2026-11-28 from `rishabshah/PyHealth:keep`, commit
`263f709e9e0660ed6e5976ae8955c667fbc3e929`, matching the inspected
[PR #1661](https://github.com/sunlabuiuc/PyHealth/pull/1661) head.
The source checkout was clean. These are source-preserving notebook copies:
all cell sources and their order are unchanged; saved outputs, execution
counts and runtime metadata were cleared. Historical findings written in
Markdown remain historical claims, not results from this copy operation.
The original PyHealth files remain untouched.

These copies preserve the research work while smaller library contributions
are planned. They are **not yet ported for execution from KEEP ETL**. No fresh
kernel run or new experiment result is claimed. Their original setup cells
expect a PyHealth repository, `examples.*` helper imports, and in the variants
notebook an imported task file physically inside that checkout. Merely changing
the working directory or adding this folder to `sys.path` is insufficient.

The existing `../keep_ancestor_rollup_ablation_expanded.ipynb` is an independent
KEEP ETL prototype and was not replaced. Compare and consolidate it deliberately
with the expanded snapshot here, preserving its local helper integration.
`../keep_pyhealth_equivalence.ipynb` continues to own independent KEEP/PyHealth
comparison; these policy notebooks do not replace that evidence.

## Maintained runnable copies

This directory remains a frozen source snapshot. Runnable KEEP ETL ports now
live in [`../research/`](../research/), with local helpers and an isolated
PyHealth runtime. See the [run instructions and verification](../../research/README.md).
The porting requirements below describe the original snapshot's assumptions;
execution uses the maintained copies, not changes to these frozen files.

## Authorship and accompanying research code

This archive preserves the joint KEEP contribution of Leonardo Lee
([lee-leonardo](https://github.com/lee-leonardo)) and Rishab Shah
([rishabshah](https://github.com/rishabshah)). Rishab's depth-ablation,
co-occurrence comparison and mortality-evaluation work is preserved alongside
the notebook studies. Credit follows the original file history; inclusion
here does not reassign authorship of individual files. Preservation commits
carry `Co-authored-by: rishabshah <45719479+rishabshah@users.noreply.github.com>`.

The four notebook helpers listed below are now preserved byte-for-byte under
`examples/`. This archive also includes Rishab's `keep_depth_ablation_utils.py`,
`keep_depth_mortality_utils.py` and
`mimic4_keep_depth_ablation_logistic_regression.py`, plus their shared
`omop_keep_cooccurrence_matrix.py` dependency. Seven original regression test
files live under `tests/core/`, including the shared counter-test dependency.
The [source manifest](source-manifest.json) records every helper/test's original
path, SHA-256 and commit-author history at the same source revision as the
notebooks. The upstream [MIT license and SunLab copyright notice](LICENSE)
apply to these preserved PyHealth files; existing source notices are intact.

These directories retain original source layout for preservation. They are
not installed packages or a new KEEP ETL runtime. No imports, notebook cells,
helper logic or tests have been ported or executed here. In particular the
depth/mortality driver has real-input routes; preservation does not authorize
running those routes or establish new results. Future integration should port
these helpers with the studies they support and retain this frozen snapshot.

## Porting requirements

| Notebook | Purpose | Required PyHealth example helper(s) |
| --- | --- | --- |
| `keep_ancestor_rollup_ablation.ipynb` | Hierarchy, policy/root choice, scale, relationship section | `keep_ancestor_rollup_ablation_utils.py` |
| `keep_ancestor_rollup_ablation_expanded.ipynb` | Eight arms, correctness, contrasts and traces | `keep_ancestor_rollup_ablation_utils.py` |
| `keep_ancestor_rollup_variants.ipynb` | Selected baseline, single-parent and root interventions | `keep_ancestor_rollup_variants.py`, `keep_ancestor_rollup_ablation_utils.py` |
| `keep_closure_mode_audit.ipynb` | Connectivity, coverage and historical Athena narrative | `keep_closure_mode_audit.py` |
| `keep_occurrence_rule_ablation.ipynb` | Diagnosis/admission occurrence interventions | `keep_occurrence_rule_ablation.py`, `keep_ancestor_rollup_variants.py`, `keep_ancestor_rollup_ablation_utils.py` |

Port reusable research computations into KEEP ETL's own modules, preserve
upstream author headers and source identity, and update notebook imports and
setup checks. The helper sources are now captured in this archive; the KEEP ETL runtime port
remains pending. Do not rely on research helpers remaining in an upstream
`examples` package after the PR split. Keep PyHealth installed from an explicitly
selected revision with the needed public APIs. The existing ETL environment
points to an older checkout and has not been changed by this preservation.

Execute only synthetic default paths during the port. Real Athena/MIMIC
execution remains explicit human opt-in. Preserve raw prevalence matrices;
any trainer-specific diagonal exclusion must create a distinct training view.
Re-execute from a fresh kernel only after the port; keep generated notebooks,
HTML and run artifacts outside these maintained source snapshots.

## Copy verification

SHA-256 identifies source bytes before cleanup and copied bytes after cleanup.
This is copy provenance, not semantic or execution validation.

| Notebook | Original SHA-256 | Copied SHA-256 |
| --- | --- | --- |
| `keep_ancestor_rollup_ablation.ipynb` | `e827a143f47fd2e1df6847f8c719fe42b8559ebcd1f046d446a0409ec576d949` | `ee69096e2a8e8a88f0326ef8787ab8c55710400aef07ad7154cee9e9135f10f1` |
| `keep_ancestor_rollup_ablation_expanded.ipynb` | `90d60e52b1baf2c1d5d5f4111d9b1b1ce09d19e0605707c5460c45b2ee35ecff` | `a09ef0fab5bf3bdefec393e317fa782437bd64783d10de975147b20352832ac8` |
| `keep_ancestor_rollup_variants.ipynb` | `f05dd4d9e6b1fa699e8d6d13388a3f7c0ed2bb5496d05108e01ef539d3b78d2d` | `dbb4cbbc5818d822a50c5a616f806882931f988f58c1a5311e102afb840d675c` |
| `keep_closure_mode_audit.ipynb` | `92e904f0a23ad11c31b90562ab622288d7be577442344d2449890fc4e356e359` | `92e904f0a23ad11c31b90562ab622288d7be577442344d2449890fc4e356e359` |
| `keep_occurrence_rule_ablation.ipynb` | `04e68b57d977d56397e973947bff4c755a1fd13ecf3bdeea572402a92bcd0ea4` | `7a273e48c68b6302a577f20692a67d4cabb4cb38056f1b3a3bae18dc7b94a75a` |
