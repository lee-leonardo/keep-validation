"""Execute maintained research notebooks with fresh, synthetic-only kernels."""

import argparse
import hashlib
import json
import sys
import tempfile
from pathlib import Path

import nbformat
from jupyter_client import KernelManager
from jupyter_client.kernelspec import KernelSpecManager
from nbclient import NotebookClient

from keep_comparison.provenance import runtime_identity
from keep_comparison.research.runtime import ROOT, verify_runtime

NOTEBOOKS = (
    "keep_ancestor_rollup_ablation",
    "keep_ancestor_rollup_ablation_expanded",
    "keep_ancestor_rollup_variants",
    "keep_closure_mode_audit",
    "keep_occurrence_rule_ablation",
)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir",
        type=Path,
        required=True,
        help="Fresh synthetic output directory inside KEEP ETL",
    )
    parser.add_argument("--notebook", choices=NOTEBOOKS, action="append")
    args = parser.parse_args()
    output = args.output_dir.absolute()
    if not output.is_relative_to(ROOT):
        raise ValueError("Keep agent-run synthetic output inside KEEP ETL")
    identity = verify_runtime()
    output.mkdir(parents=True, exist_ok=False)
    report = {
        "synthetic_only": True,
        "runtime": identity,
        "environment": runtime_identity(),
        "helper_sha256": {
            p.name: digest(p) for p in sorted(Path(__file__).parent.glob("*.py"))
        },
        "notebooks": {},
    }
    for name in args.notebook or NOTEBOOKS:
        source = ROOT / "notebooks" / "research" / f"{name}.ipynb"
        notebook = nbformat.read(source, as_version=4)
        failure = None
        with tempfile.TemporaryDirectory(dir=output, prefix="kernel-") as temporary:
            spec = Path(temporary) / "keep-research"
            spec.mkdir()
            (spec / "kernel.json").write_text(
                json.dumps(
                    {
                        "argv": [
                            sys.executable,
                            "-m",
                            "ipykernel_launcher",
                            "-f",
                            "{connection_file}",
                        ],
                        "display_name": "KEEP research (pinned PyHealth)",
                        "language": "python",
                        "env": {
                            "PYTHONPATH": "",
                            "PYTHONNOUSERSITE": "1",
                            "PYTHONHASHSEED": "0",
                            "PYHEALTH_ATHENA_ROOT": "",
                            "MPLCONFIGDIR": str(output / "matplotlib"),
                            "IPYTHONDIR": str(output / "ipython"),
                            "HF_HUB_OFFLINE": "1",
                        },
                    }
                )
            )
            manager = KernelManager(
                kernel_name="keep-research",
                kernel_spec_manager=KernelSpecManager(kernel_dirs=[temporary]),
            )
            client = NotebookClient(
                notebook,
                km=manager,
                timeout=600,
                allow_errors=False,
                resources={"metadata": {"path": str(ROOT)}},
            )
            try:
                client.execute()
            except Exception as exc:
                failure = type(exc).__name__
            finally:
                if manager.has_kernel:
                    manager.shutdown_kernel(now=True)
        errors = [
            out
            for c in notebook.cells
            if c.cell_type == "code"
            for out in c.get("outputs", [])
            if out.output_type == "error"
        ]
        cells = [c for c in notebook.cells if c.cell_type == "code"]
        canonical = next(
            (
                out.text.split("Canonical synthetic SHA256: ", 1)[1].strip()
                for cell in cells
                for out in cell.get("outputs", [])
                if out.output_type == "stream"
                and "Canonical synthetic SHA256: " in out.text
            ),
            None,
        )
        passed = (
            failure is None
            and not errors
            and all(c.execution_count is not None for c in cells)
            and canonical is not None
        )
        notebook.metadata["keep_research_execution"] = {
            "status": "passed" if passed else "failed",
            "runtime": identity,
        }
        nbformat.write(notebook, output / f"{name}.ipynb")
        report["notebooks"][name] = {
            "status": "passed" if passed else "failed",
            "source_sha256": digest(source),
            "code_cells": len(cells),
            "executed_cells": sum(c.execution_count is not None for c in cells),
            "errors": [out.ename for out in errors],
            "execution_exception": failure,
            "canonical_sha256": canonical,
        }
        print(name + ": " + report["notebooks"][name]["status"], flush=True)
        (output / "execution-manifest.json").write_text(
            json.dumps(report, indent=2) + "\n"
        )
    return int(any(n["status"] != "passed" for n in report["notebooks"].values()))


if __name__ == "__main__":
    raise SystemExit(main())
