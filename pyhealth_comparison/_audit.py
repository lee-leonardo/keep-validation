"""Shared audit I/O and observation helpers; no ontology or roll-up algorithm."""

import hashlib
import json
import os
import subprocess
import sys
from collections import defaultdict, deque
from pathlib import Path

from keep_comparison.bundle import digest, write_json
from keep_comparison.provenance import checkout_identity, git

ROOT = Path(__file__).resolve().parents[1]
TABLES = ("CONCEPT.csv", "CONCEPT_RELATIONSHIP.csv", "CONCEPT_ANCESTOR.csv")


def input_identity(athena):
    names = (
        (*TABLES, "VOCABULARY.csv")
        if (Path(athena) / "VOCABULARY.csv").is_file()
        else TABLES
    )
    return {name: digest(Path(athena) / name) for name in names}


def selected_source(checkout):
    import pyhealth

    checkout = Path(checkout).resolve()
    if Path(pyhealth.__file__).resolve().parent != checkout / "pyhealth":
        raise ValueError("Imported PyHealth differs from the selected checkout")
    return checkout_identity(checkout, git(checkout, "rev-parse", "HEAD"), "pyhealth")


def launch(module, checkout, arguments, log, timeout=900):
    """Isolate branch imports without modifying either checkout or environment."""
    env = dict(os.environ)
    env.pop("PYTHONHOME", None)
    env.update(
        PYTHONPATH=str(Path(checkout).resolve()),
        PYTHONHASHSEED="0",
        PYTHONDONTWRITEBYTECODE="1",
        OMP_NUM_THREADS="1",
        POLARS_MAX_THREADS="1",
    )
    with Path(log).open("x") as stream:
        Path(log).chmod(0o600)
        result = subprocess.run(
            [sys.executable, "-B", "-m", module, "--worker", *arguments],
            cwd=ROOT,
            env=env,
            stdout=stream,
            stderr=subprocess.STDOUT,
            timeout=timeout,
            check=False,
        )
    if result.returncode:
        raise RuntimeError(
            f"Audit worker failed (exit {result.returncode}); inspect its local log"
        )


def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def value_digest(value):
    return hashlib.sha256(encoded(value)).hexdigest()


def source_codes(processor):
    """Every traversal node plus deterministic classification controls."""
    nodes = set(processor.knowledge_graph.entity2id)
    domains = processor._domain_by_code
    controls = {}
    for label, candidates in (
        ("outside_domain", (c for c, d in domains.items() if d != "Condition")),
        (
            "unreachable",
            (c for c, d in domains.items() if d == "Condition" and c not in nodes),
        ),
    ):
        controls[label] = min(candidates, default=None)
    unknown = "__ontology_audit_unknown__"
    if unknown in domains:
        raise ValueError("Audit unknown-code sentinel collides with vocabulary")
    controls["unknown_code"] = unknown
    return sorted(nodes | {c for c in controls.values() if c is not None}), controls


def result_rows(processor, codes):
    return {
        r.source: {
            "targets": sorted(r.targets),
            "reason": r.reason,
            "source_depth": r.source_depth,
        }
        for r in processor.rollup_codes(codes)
    }


def snapshot(processor):
    """Observe pinned processor state; never rebuild its computed targets."""
    codes, controls = source_codes(processor)
    return {
        "nodes": sorted(processor.knowledge_graph.entity2id),
        "domains": dict(processor._domain_by_code),
        "root_depths": dict(processor._depths),
        "direct_edges": sorted(processor._edges - processor._closure_only),
        "closure_only_edges": sorted(processor._closure_only),
        "retained": sorted(processor.retained_codes),
        "controls": controls,
        "results": result_rows(processor, codes),
    }


def differences(left, right):
    """Exact decoded-output comparison; metadata and timing are excluded."""
    fields = sorted(set(left) | set(right))
    changed = [key for key in fields if left.get(key) != right.get(key)]
    a, b = left.get("results", {}), right.get("results", {})
    rows = [
        {"source": code, "before": a.get(code), "after": b.get(code)}
        for code in sorted(set(a) | set(b))
        if a.get(code) != b.get(code)
    ]
    return {
        "equal": not changed,
        "changed_fields": changed,
        "changed_sources": len(rows),
    }, rows


def topology(nodes, edges, root):
    children = defaultdict(set)
    has_parent = set()
    for parent, child in edges:
        children[parent].add(child)
        has_parent.add(child)
    visited, pending = set(), deque([root])
    while pending:
        node = pending.popleft()
        if node not in visited:
            visited.add(node)
            pending.extend(children[node] - visited)
    return {
        "nodes": len(nodes),
        "edges": len(edges),
        "parentless_nonroot": sorted(set(nodes) - has_parent - {root}),
        "unreachable_from_root": sorted(set(nodes) - visited),
    }


def json_lines(path, rows):
    with Path(path).open("x") as stream:
        stream.writelines(encoded(row).decode() + "\n" for row in rows)


def finish_inputs(athena, before):
    if input_identity(athena) != before:
        raise ValueError("Athena inputs changed during the audit")


__all__ = ["write_json"]
