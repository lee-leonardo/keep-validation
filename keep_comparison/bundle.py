"""Versioned interchange; no domain computation is shared with KEEP."""

import csv
import hashlib
import json
from pathlib import Path

from . import SCHEMA

TABLES = {
    "concepts.tsv": ("row_id", "concept_id", "label", "root_depth"),
    "uncut_concepts.tsv": ("row_id", "concept_id", "label", "root_depth"),
    "edges.tsv": ("parent_id", "child_id", "relation"),
    "uncut_edges.tsv": ("parent_id", "child_id", "relation"),
    "closure_links.tsv": ("ancestor_id", "descendant_id", "distance"),
    "rollup.tsv": ("source_id", "target_id"),
    "rollup_status.tsv": ("source_id", "root_depth", "reason"),
    "counts.tsv": ("row", "column", "count"),
}
JSONL = ("histories.jsonl", "patient_presence.jsonl")
BOUNDARY_PAYLOADS = {
    "histories": ("histories.jsonl",),
    "graphs": (
        "concepts.tsv",
        "edges.tsv",
        "uncut_concepts.tsv",
        "uncut_edges.tsv",
        "closure_links.tsv",
    ),
    "rollup": ("rollup.tsv", "rollup_status.tsv"),
    "counts": ("counts.tsv", "patient_presence.jsonl"),
}


def digest(path):
    hasher = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            hasher.update(block)
    return hasher.hexdigest()


def write_json(path, value):
    Path(path).write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")


def write_bundle(directory, manifest, artifacts):
    directory = Path(directory)
    directory.mkdir(mode=0o700)  # A fresh directory is mandatory.
    for name, fields in TABLES.items():
        with (directory / name).open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields, delimiter="\t")
            writer.writeheader()
            writer.writerows(artifacts[name])
    for name in JSONL:
        with (directory / name).open("w") as stream:
            for row in artifacts[name]:
                stream.write(json.dumps(row, sort_keys=True) + "\n")
    manifest = {**manifest, "schema_version": SCHEMA}
    manifest["artifacts"] = {
        name: digest(directory / name) for name in (*TABLES, *JSONL)
    }
    for boundary, info in manifest.get("boundaries", {}).items():
        info["input_sha256"] = manifest.get("inputs", {})
        info["output_sha256"] = {
            name: manifest["artifacts"][name] for name in BOUNDARY_PAYLOADS[boundary]
        }
    write_json(directory / "manifest.json", manifest)
    return manifest


def read_bundle(directory):
    directory = Path(directory)
    manifest = json.loads((directory / "manifest.json").read_text())
    if manifest.get("schema_version") != SCHEMA:
        raise ValueError("Unsupported comparison bundle schema")
    artifacts = {}
    for name in (*TABLES, *JSONL):
        # Filenames are fixed by the schema; never follow manifest-supplied paths.
        if (directory / name).is_symlink():
            raise ValueError("Bundle artifacts cannot be symlinks")
        if manifest.get("artifacts", {}).get(name) != digest(directory / name):
            raise ValueError("Bundle checksum mismatch")
        with (directory / name).open() as stream:
            if name in TABLES:
                reader = csv.DictReader(stream, delimiter="\t")
                if tuple(reader.fieldnames or ()) != TABLES[name]:
                    raise ValueError("Bundle table header mismatch")
                artifacts[name] = list(reader)
                if any(None in row or None in row.values() for row in artifacts[name]):
                    raise ValueError("Malformed bundle table row")
            else:
                artifacts[name] = [json.loads(line) for line in stream]
    if "rolled_histories.jsonl" in manifest.get("artifacts", {}):
        name = "rolled_histories.jsonl"
        if (directory / name).is_symlink() or digest(directory / name) != manifest[
            "artifacts"
        ][name]:
            raise ValueError("Rolled-history checksum mismatch")
        artifacts[name] = [
            json.loads(line) for line in (directory / name).read_text().splitlines()
        ]
    native_manifest = manifest
    if manifest.get("side") == "keep" and "matrix_shape" in manifest:
        # Explicit representation bridge to the sibling's actual v1 API.
        # All IDs, settings, stage outputs and native ordering remain intact.
        manifest = {
            **manifest,
            "shape": manifest["matrix_shape"],
            "source_ids": manifest["source_concept_ids"],
            "observed_source_ids": manifest["observed_source_concept_ids"],
        }
        manifest["inputs"] = {
            name + ".csv": value for name, value in manifest["inputs"].items()
        }
        manifest["boundaries"] = {
            ("graphs" if name == "ontology" else name): {
                **info,
                "kind": info["provenance_kind"],
                "producer": info["producer_entry_point"],
                "source_sha256": info["executed_source_sha256"],
                "common_stage_inputs": info["supplied_common_inputs"],
                "independent": info["provenance_kind"]
                in ("keep_reconstruction", "released_keep_code", "author_artifact"),
            }
            for name, info in manifest["boundaries"].items()
        }
    return {
        "manifest": manifest,
        "native_manifest": native_manifest,
        "artifacts": artifacts,
    }
