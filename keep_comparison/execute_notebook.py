"""Execute with an ephemeral local kernel spec, without changing global kernels."""

import argparse
import sys
import tempfile
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True)
    parser.add_argument("--run-output", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument(
        "--html", help="Also export a readable HTML snapshot to a fresh file"
    )
    args = parser.parse_args()
    import nbformat
    from jupyter_client import KernelManager
    from jupyter_client.kernelspec import KernelSpecManager
    from nbclient import NotebookClient

    from .bundle import digest, write_json
    from .provenance import runtime_identity

    root = Path(__file__).resolve().parents[1]
    output = Path(args.output).absolute()
    if (
        output.exists()
        or Path(args.run_output).exists()
        or (args.html and Path(args.html).exists())
    ):
        raise FileExistsError("Notebook and run output must both be fresh")
    notebook = nbformat.read(
        root / "notebooks" / "keep_pyhealth_equivalence.ipynb", as_version=4
    )
    runtime = root / ".notebook-runtime"
    with tempfile.TemporaryDirectory(dir=root, prefix=".synthetic-kernel-") as temp:
        spec = Path(temp) / "keep-comparison-local"
        spec.mkdir()
        write_json(
            spec / "kernel.json",
            {
                "argv": [
                    sys.executable,
                    "-m",
                    "ipykernel_launcher",
                    "-f",
                    "{connection_file}",
                ],
                "display_name": "KEEP comparison (pinned PyHealth)",
                "language": "python",
                "env": {
                    "PYTHONPATH": str(runtime),
                    "PYTHONHASHSEED": "0",
                    "KEEP_COMPARISON_CONFIG": str(Path(args.config).absolute()),
                    "KEEP_COMPARISON_OUTPUT": str(Path(args.run_output).absolute()),
                    "MPLCONFIGDIR": str(root / ".matplotlib-cache"),
                    "IPYTHONDIR": str(root / ".ipython-cache"),
                },
            },
        )
        manager = KernelManager(
            kernel_name="keep-comparison-local",
            kernel_spec_manager=KernelSpecManager(kernel_dirs=[temp]),
        )
        client = NotebookClient(
            notebook,
            km=manager,
            timeout=180,
            allow_errors=True,
            resources={"metadata": {"path": str(root)}},
        )
        try:
            client.execute()
        finally:
            if manager.has_kernel:
                manager.shutdown_kernel(now=True)
    # Preserve failed notebooks as diagnostic artifacts and return failure.
    errors = [
        out
        for cell in notebook.cells
        if cell.cell_type == "code"
        for out in cell.get("outputs", [])
        if out.output_type == "error"
    ]
    notebook.metadata["comparison_execution"] = {
        "status": "failed" if errors else "passed",
        "runtime": runtime_identity(),
        "kernel": "keep-comparison-local",
        "error_count": len(errors),
        "notebook_source_sha256": digest(
            root / "notebooks" / "keep_pyhealth_equivalence.ipynb"
        ),
    }
    nbformat.write(notebook, output)
    if args.html:
        from nbconvert import HTMLExporter

        exporter = HTMLExporter(template_name="lab", exclude_input=True)
        body, _ = exporter.from_notebook_node(notebook)
        Path(args.html).write_text(body)
    print("Notebook execution " + ("failed" if errors else "passed"))
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
