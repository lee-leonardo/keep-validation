"""Run sibling implementations independently and report all boundaries."""

import json
import os
import subprocess
import tomllib
from pathlib import Path

from . import BOUNDARIES, SCHEMA
from .bundle import digest, read_bundle, write_json
from .compare import compare_bundles
from .fixture import INPUT_FILES, SETTINGS, VERSION
from .provenance import checkout_identity, harness_identity, runtime_identity


def load_config(path):
    path = Path(path).absolute()
    config = tomllib.loads(path.read_text())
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
                from .pyhealth_adapter import build

                build(config, output / side)
            else:
                library = config["keep"]
                identity = checkout_identity(
                    library["checkout"], library["revision"], "keep_reference"
                )
                summary["implementations"][side] = {"source": identity}
                if not (
                    library["checkout"] / "keep_reference" / "__main__.py"
                ).is_file():
                    summary["implementations"][side]["status"] = "missing_reference"
                    continue
                # JSON request follows the observed sibling API.
                # It contains local paths, so keep it separate from public bundles.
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
                env = {
                    k: v
                    for k, v in os.environ.items()
                    if k not in ("PYTHONPATH", "PYTHONHOME")
                }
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
                        str(output / side),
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
            bundles[side] = read_bundle(output / side)
            m = bundles[side]["manifest"]
            if m.get("side") != side or m.get("inputs") != config["input_digests"]:
                raise ValueError("Bundle side or consumed-input identity mismatch")
            if side == "keep":
                actual = m["implementation"]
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
                    checkout_identity(
                        library["checkout"], library["revision"], "keep_reference"
                    )
                    != identity
                ):
                    raise ValueError("Reference source changed during execution")
                m["source"] = {
                    **identity,
                    "executed_source_hashes": actual["executed_source_files"],
                }
            summary["implementations"][side] = {
                "status": "produced",
                "source": m["source"],
            }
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
    if all(r["status"] == "equal" for r in summary["boundaries"].values()):
        summary["claim"] = (
            "Exact synthetic reconstruction agreement at all four boundaries under the declared profile; author-artifact parity and published-result replication remain unestablished."
        )
    write_json(output / "summary.json", summary)
    return summary
