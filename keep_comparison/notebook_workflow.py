"""Reusable generated regression runs for the notebook and headless inspection."""

import csv
import json
import os
import subprocess
from pathlib import Path

from . import BOUNDARIES
from .bundle import read_bundle, write_json
from .compare import canonical
from .consumer import equivalent
from .fixture import add_vocabulary_sentinel, generate, table
from .provenance import checkout_identity
from .runner import load_config, run


def load_results(directory, summary):
    return {
        side: read_bundle(Path(directory) / side)
        if summary.get("implementations", {}).get(side, {}).get("status") == "produced"
        else None
        for side in ("keep", "pyhealth")
    }


def write_local_config(path, base, inputs):
    """Only explicit generated inputs; no input discovery or private config copies."""
    lines = [
        'profile = "baseline"',
        "[inputs]",
        f"directory = {json.dumps(str(inputs.absolute()))}",
    ]
    for section in ("pyhealth", "keep"):
        lines.append(f"[{section}]")
        for key, value in base[section].items():
            lines.append(f"{key} = {json.dumps(str(value))}")
    path.write_text("\n".join(lines) + "\n")
    path.chmod(0o600)


def regression_suite(config_path, directory):
    """Recompute the two mapping regression cases with current sources."""
    base = load_config(config_path)
    directory = Path(directory)
    directory.mkdir(mode=0o700)
    results = {}
    descriptions = {
        "without_sentinel": "Original vocabulary without sentinel rows",
        "vocabulary_sentinel": "Vocabulary-only concept-zero sentinel regression",
        "retired_icd_source": "Retired ICD source, valid Maps to relationships",
        "mixed_mapping_targets": "Valid mappings to non-Condition and invalid targets",
    }
    for name, description in descriptions.items():
        work = directory / name
        work.mkdir(mode=0o700)
        inputs = generate(work / "inputs")
        if name == "retired_icd_source":
            path = inputs / "CONCEPT.csv"
            with path.open() as stream:
                reader = csv.DictReader(stream, delimiter="\t")
                fields, rows = reader.fieldnames, list(reader)
            for row in rows:
                if row["concept_id"] == "11":
                    row["invalid_reason"] = "D"
            table(
                path, fields, ([row[field] for field in fields] for row in rows), "\t"
            )
        elif name == "vocabulary_sentinel":
            add_vocabulary_sentinel(inputs)
        elif name == "mixed_mapping_targets":
            with (inputs / "CONCEPT_RELATIONSHIP.csv").open("a") as stream:
                stream.write("11\t902\tMaps to\t\n11\t903\tMaps to\t\n")
        local_config = work / "comparison.local.toml"
        write_local_config(local_config, base, inputs)
        summary = run(local_config, work / "run")
        bundles = load_results(work / "run", summary)
        examples = []
        for side, bundle in bundles.items():
            if bundle:
                record = next(
                    row
                    for row in bundle["artifacts"]["histories.jsonl"]
                    if (row["patient_id"], row["diagnosis_id"]) == ("p1", "d1")
                )
                examples.append(
                    {
                        "implementation": side,
                        "mapped_concepts": record["mapped_concepts"],
                        "unmapped_reason": record["unmapped_reason"],
                    }
                )
        results[name] = {
            "description": description,
            "summary": summary,
            "example": examples,
        }
    for side in ("keep", "pyhealth"):
        original = load_results(
            directory / "without_sentinel" / "run",
            results["without_sentinel"]["summary"],
        )[side]
        sentinel = load_results(
            directory / "vocabulary_sentinel" / "run",
            results["vocabulary_sentinel"]["summary"],
        )[side]
        unchanged = bool(original and sentinel) and all(
            equivalent(canonical(original, b), canonical(sentinel, b))
            for b in BOUNDARIES
        )
        results["vocabulary_sentinel"].setdefault("unchanged", {})[side] = unchanged
    write_json(directory / "regressions.json", results)
    return results


def timestamp_probes(config, directory):
    """Exercise the KEEP reader in its own verified, standard-library process."""
    library = config["keep"]
    before = checkout_identity(
        library["checkout"], library["revision"], "keep_reference"
    )
    code = """import json
from pathlib import Path
import keep_reference
from keep_reference.io import event_time
assert Path(keep_reference.__file__).resolve().parent == Path.cwd() / "keep_reference"
results = []
for suffix in (".1234561", ".1234569", ",1234561"):
    try:
        event_time("2020-01-01T00:00:00" + suffix)
    except ValueError:
        actual = "rejected"
    else:
        actual = "accepted"
    results.append({"input_fraction": suffix, "expected": "rejected", "actual": actual,
                    "passed": actual == "rejected"})
value = event_time("2020-01-01T00:00:00.123456")
results.append({"input_fraction": ".123456", "expected": "preserved", "actual": value,
                "passed": value == "2020-01-01T00:00:00.123456"})
print(json.dumps(results))
"""
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONHOME")}
    child = subprocess.run(
        [str(library["python"]), "-B", "-S", "-c", code],
        cwd=library["checkout"],
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    if child.returncode:
        raise RuntimeError("Reference timestamp probes failed")
    if (
        checkout_identity(library["checkout"], library["revision"], "keep_reference")
        != before
    ):
        raise ValueError("Reference source changed during timestamp probes")
    result = {
        "scope": "KEEP reference only; PyHealth currently accepts whole seconds",
        "source": before,
        "checks": json.loads(child.stdout),
    }
    write_json(Path(directory) / "timestamp-probes.json", result)
    return result
