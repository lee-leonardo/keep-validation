"""Path-free source identities for explicitly selected public source trees."""

import hashlib
import importlib.metadata
import subprocess
import sys
from pathlib import Path

from .bundle import digest


def git(root, *args):
    return (
        subprocess.check_output(
            ["git", "-C", str(root), *args], stderr=subprocess.DEVNULL
        )
        .decode()
        .strip()
    )


def checkout_identity(root, revision, package):
    root = Path(root).resolve()
    if Path(git(root, "rev-parse", "--show-toplevel")).resolve() != root:
        raise ValueError("Selected library must be its own Git checkout")
    if git(root, "rev-parse", "HEAD") != revision:
        raise ValueError("Selected library revision differs from configured pin")
    source = root / package
    files = sorted(
        p
        for p in source.rglob("*")
        if p.is_file() and p.suffix in (".py", ".yaml", ".yml")
    )
    hashes = {str(p.relative_to(root)): digest(p) for p in files}
    diff = subprocess.check_output(
        ["git", "-C", str(root), "diff", "HEAD", "--", package],
        stderr=subprocess.DEVNULL,
    )
    tracked = set(git(root, "ls-files", "--", package).splitlines())
    return {
        "revision": revision,
        "source_hashes": hashes,
        "diff_sha256": hashlib.sha256(diff).hexdigest(),
        "untracked_source_hashes": {
            k: v for k, v in hashes.items() if k not in tracked
        },
        "dependency_files": {
            name: digest(root / name)
            for name in ("pyproject.toml", "uv.lock", "requirements.txt")
            if (root / name).is_file()
        },
    }


def runtime_identity():
    packages = {}
    for name in (
        "pyhealth",
        "torch",
        "polars",
        "dask",
        "narwhals",
        "numpy",
        "nbclient",
        "ipykernel",
        "nbformat",
        "nbconvert",
        "matplotlib",
        "networkx",
        "pandas",
    ):
        try:
            packages[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            pass
    return {"python": sys.version.split()[0], "packages": packages}


def harness_identity():
    root = Path(__file__).parent
    result = {p.name: digest(p) for p in sorted(root.glob("*.py"))}
    for name in ("pyproject.toml", "uv.lock"):
        path = root.parent / name
        if path.is_file():
            result[name] = digest(path)
    return result
