"""Run sibling implementations independently and report all boundaries."""

import json
import os
import subprocess
import sys
import tomllib
from pathlib import Path

from . import BOUNDARIES, SCHEMA
from .bundle import digest, read_bundle, write_json
from .compare import compare_bundles
from .consumer import baseline_oracle
from .fixture import INPUT_FILES, SETTINGS, VERSION
from .provenance import checkout_identity, harness_identity, runtime_identity


def load_config(path):
    path = Path(path).absolute()
    config = tomllib.loads(path.read_text())
    config["keep"].setdefault("python", sys.executable)
    for section, key in (
        ("inputs", "directory"),
        ("keep", "checkout"),
        ("keep", "python"),
        ("pyhealth", "checkout"),
    ):
        value = Path(config[section][key])
        config[section][key] = value if value.is_absolute() else path.parent / value
    config["settings"] = dict(SETTINGS)
    if config.get("profile", "baseline") != "baseline":
        raise ValueError(
            "Only the documented synthetic baseline profile is implemented"
        )
    return config


def _read_side_bundle(side, directory, config):
    """Read a produced bundle and enforce its side and input identity."""
    bundle = read_bundle(directory)
    manifest = bundle["manifest"]
    if (
        manifest.get("side") != side
        or manifest.get("inputs") != config["input_digests"]
    ):
        raise ValueError("Bundle side or consumed-input identity mismatch")
    return bundle


def _run_pyhealth(config, output):
    """Export the PyHealth bundle with the pinned adapter."""
    from .pyhealth_adapter import build

    build(config, output / "pyhealth")
    return _read_side_bundle("pyhealth", output / "pyhealth", config)


def _run_keep(config, output):
    """Run the sibling KEEP process and return (implementation, bundle).

    A missing reference entry point is a coverage outcome, not an error;
    execution failures raise and are reported by the caller.
    """
    library = config["keep"]
    identity = checkout_identity(
        library["checkout"], library["revision"], "keep_reference"
    )
    if not (library["checkout"] / "keep_reference" / "__main__.py").is_file():
        return {"status": "missing_reference", "source": identity}, None
    inputs = Path(config["inputs"]["directory"])
    # JSON request follows the observed sibling API. It contains local paths,
    # so it stays separate from the public bundles.
    request = output / "keep-request.local.json"
    write_json(
        request,
        {
            "schema_version": "keep-reference-config-v1",
            "inputs": {
                name.removesuffix(".csv"): str((inputs / name).absolute())
                for name in INPUT_FILES
            },
            "settings": config["settings"],
            "expected_keep_head": library["revision"],
            "vocabulary_release": VERSION,
            "fixture_version": VERSION,
        },
    )
    request.chmod(0o600)
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONHOME")}
    env["PYTHONHASHSEED"] = "0"
    result = subprocess.run(
        [
            str(library["python"]),
            "-B",
            "-m",
            "keep_reference",
            "build",
            "--config",
            str(request),
            "--output",
            str(output / "keep"),
        ],
        cwd=library["checkout"],
        env=env,
        capture_output=True,
        timeout=180,
        check=False,
    )
    # Never echo sibling stdout/stderr; it may contain paths/records.
    if result.returncode:
        raise RuntimeError("Sibling reference process failed")
    bundle = _read_side_bundle("keep", output / "keep", config)
    manifest = bundle["manifest"]
    actual = manifest["implementation"]
    if (
        actual["checkout_head"] != identity["revision"]
        or actual["source_files"] != identity["source_hashes"]
        or actual["relevant_diff_sha256"] != identity["diff_sha256"]
        or any(
            identity["source_hashes"].get(k) != v
            for k, v in actual["executed_source_files"].items()
        )
    ):
        raise ValueError("Reference executed-source identity mismatch")
    if (
        checkout_identity(library["checkout"], library["revision"], "keep_reference")
        != identity
    ):
        raise ValueError("Reference source changed during execution")
    manifest["source"] = {
        **identity,
        "executed_source_hashes": actual["executed_source_files"],
    }
    return {"status": "produced", "source": manifest["source"]}, bundle


def run(config_path, output):
    config = load_config(config_path)
    output = Path(output).absolute()
    output.mkdir(mode=0o700)  # Never overwrite or reuse an old result/cache.
    summary = {
        "schema_version": SCHEMA,
        "synthetic": True,
        "profile": "baseline",
        "runtime": runtime_identity(),
        "harness_source": harness_identity(),
        "boundaries": {},
        "implementations": {},
        "author_reference_coverage": {b: "missing_reference" for b in BOUNDARIES},
        "claim": "No equivalence claim until all required independent comparisons are equal. Author parity and published-result replication remain unestablished.",
    }
    bundles = {"keep": None, "pyhealth": None}
    try:
        inputs = Path(config["inputs"]["directory"])
        marker = json.loads((inputs / "fixture.json").read_text())
        if marker != {"fixture_version": VERSION, "synthetic": True}:
            raise ValueError(
                "This comparison entry point requires the generated synthetic fixture"
            )
        config["input_digests"] = {name: digest(inputs / name) for name in INPUT_FILES}
        summary["inputs"] = config["input_digests"]
        summary["settings"] = config["settings"]
    except (OSError, ValueError, KeyError, TypeError) as error:
        summary["setup_error"] = type(error).__name__
        summary["boundaries"] = {
            b: {"status": "error", "reason": "synthetic_input_validation"}
            for b in BOUNDARIES
        }
        write_json(output / "summary.json", summary)
        return summary

    for side in ("pyhealth", "keep"):
        try:
            if side == "pyhealth":
                bundles[side] = _run_pyhealth(config, output)
                summary["implementations"][side] = {
                    "status": "produced",
                    "source": bundles[side]["manifest"]["source"],
                }
            else:
                (
                    summary["implementations"][side],
                    bundles[side],
                ) = _run_keep(config, output)
        except Exception as error:  # noqa: BLE001 -- Preserve other-stage diagnostics after dependency errors.
            bundles[side] = None
            summary["implementations"][side] = {
                "status": "error",
                "error_type": type(error).__name__,
            }
    summary["boundaries"] = compare_bundles(bundles["keep"], bundles["pyhealth"])
    if any(s.get("status") == "error" for s in summary["implementations"].values()):
        for b in BOUNDARIES:
            if summary["boundaries"][b]["status"] == "missing_reference":
                summary["boundaries"][b] = {
                    "status": "error",
                    "reason": "implementation_failed",
                }
    summary["consumers"] = {}
    for side, bundle in bundles.items():
        try:
            summary["consumers"][side] = (
                baseline_oracle(bundle) if bundle else {"status": "unavailable"}
            )
        except (KeyError, TypeError, ValueError) as error:
            summary["consumers"][side] = {
                "status": "error",
                "error_type": type(error).__name__,
            }
    if all(r["status"] == "equal" for r in summary["boundaries"].values()) and all(
        r["status"] == "passed" for r in summary["consumers"].values()
    ):
        summary["claim"] = (
            "Exact synthetic reconstruction agreement at all four boundaries under the declared profile; author-artifact parity and published-result replication remain unestablished."
        )
    write_json(output / "summary.json", summary)
    return summary
