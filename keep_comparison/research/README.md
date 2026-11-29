# KEEP research helpers

These maintained modules accompany the five KEEP ETL
[`research notebooks`](../../notebooks/research/) and Rishab Shah's
depth/mortality driver. See [`research/README.md`](../../research/README.md)
for the pinned environment, execution commands and verification results.

The sources come from PyHealth PR #1661 at revision
`263f709e9e0660ed6e5976ae8955c667fbc3e929`. The frozen
[`source manifest`](../../notebooks/pyhealth-pr1661/source-manifest.json)
retains original paths, hashes and commit-author history. Original author
headers remain in these ports, including Rishab's depth and mortality work.
The upstream [MIT license and SunLab copyright notice](LICENSE) apply.

Port changes are local import paths, project-root setup, library provenance
and formatting. The closure audit fingerprints the installed PyHealth source
separately from the KEEP ETL helper. The notebooks disable environment-based
Athena discovery and add canonical synthetic result digests. Original research
formulas, fixtures, count policies and correctness expectations are retained;
the existing KEEP ETL relationship comparator is not substituted for measures
whose conventions may differ. No upstream `examples` package is required.

The eight source modules and their seven ported test files are maintained
alongside the notebooks. `runtime.py` bootstraps and verifies the library;
`execute.py` runs fresh notebook kernels and records source identities.
