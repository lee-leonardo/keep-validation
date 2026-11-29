"""Verify the isolated, explicitly pinned research library checkout."""

import argparse
import hashlib
import inspect
import subprocess
import sys
from pathlib import Path

REVISION = "263f709e9e0660ed6e5976ae8955c667fbc3e929"
ROOT = Path(__file__).resolve().parents[2]


def git(root, *args):
    return subprocess.check_output(
        ["git", "-C", str(root), *args], text=True, stderr=subprocess.DEVNULL
    ).strip()


def verify_runtime(root=ROOT):
    import pyhealth
    from pyhealth.tasks import KeepConditionHistoryTask, build_keep_cooccurrence

    checkout = root / ".research-runtime" / "PyHealth"
    if Path(pyhealth.__file__).resolve() != checkout / "pyhealth" / "__init__.py":
        raise RuntimeError(
            "Select the pinned research environment: uv run --project research --locked"
        )
    if git(checkout, "rev-parse", "HEAD") != REVISION:
        raise RuntimeError("Research PyHealth revision differs from the recorded pin")
    if git(
        checkout, "status", "--porcelain", "--untracked-files=normal", "--", "pyhealth"
    ):
        raise RuntimeError("Research PyHealth source has local changes")
    if any(name == "examples" or name.startswith("examples.") for name in sys.modules):
        raise RuntimeError("Research must use local helpers, not PyHealth examples")
    return {
        "python": sys.version.split()[0],
        "pyhealth_revision": REVISION,
        "counter_sha256": hashlib.sha256(
            Path(inspect.getfile(build_keep_cooccurrence)).read_bytes()
        ).hexdigest(),
        "history_task": KeepConditionHistoryTask.__name__,
        "helper_source": "keep_comparison.research",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source",
        type=Path,
        required=True,
        help="Existing public PyHealth Git checkout; read-only",
    )
    args = parser.parse_args()
    destination = ROOT / ".research-runtime" / "PyHealth"
    if destination.exists():
        raise FileExistsError("Research checkout already exists; leave it intact")
    git(args.source, "cat-file", "-e", f"{REVISION}^{{commit}}")
    destination.parent.mkdir(exist_ok=True)
    subprocess.run(
        [
            "git",
            "clone",
            "--no-hardlinks",
            "--no-checkout",
            str(args.source),
            str(destination),
        ],
        check=True,
    )
    subprocess.run(
        ["git", "-C", str(destination), "checkout", "--detach", REVISION], check=True
    )
    print("Created isolated PyHealth checkout at pinned research revision.")


if __name__ == "__main__":
    main()
