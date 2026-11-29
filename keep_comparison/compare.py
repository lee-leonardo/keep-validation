"""Exact comparison by identity, preserving native bundle order."""

import json

from . import BOUNDARIES
from .consumer import equivalent, graph_metrics, nonzero_tuples


def unique(values):
    values = list(values)
    if len(values) != len(set(values)):
        raise ValueError("Duplicate identity in comparison bundle")
    return values


def concept(value):
    if not isinstance(value, str) or not value.isascii() or not value.isdecimal():
        raise ValueError("Concept IDs must be decimal strings")
    if str(int(value)) != value:
        raise ValueError("Concept IDs must be canonical decimal strings")
    return value


def keyed(rows, keys, fields):
    result = {}
    for row in rows:
        key = tuple(row[field] for field in keys)
        if key in result:
            raise ValueError("Duplicate record identity")
        result[key] = tuple(row[field] for field in fields)
    return sorted(result.items())


def counting_vocabulary(bundle):
    """Graph membership and counting eligibility are separate contracts."""
    m, a = bundle["manifest"], bundle["artifacts"]
    root = m["settings"]["root"]
    filtered = unique(concept(r["concept_id"]) for r in a["concepts.tsv"])
    uncut = unique(concept(r["concept_id"]) for r in a["uncut_concepts.tsv"])
    for name in ("concepts.tsv", "uncut_concepts.tsv"):
        roots = [r for r in a[name] if r["concept_id"] == root]
        if len(roots) != 1 or int(roots[0]["root_depth"]) != 0:
            raise ValueError("Graph must contain the root at declared depth zero")
    eligible = set(filtered) - {root}
    depths = {r["concept_id"]: int(r["root_depth"]) for r in a["uncut_concepts.tsv"]}
    expected = {
        c
        for c, d in depths.items()
        if c != root and 0 <= d <= m["settings"]["max_depth"]
    }
    if eligible != expected or not set(filtered) <= set(uncut):
        raise ValueError("Filtered graph does not cover the counting vocabulary")
    for key in ("row_concept_ids", "column_concept_ids"):
        if set(unique(concept(c) for c in m[key])) != eligible:
            raise ValueError("Matrix axes do not cover the counting vocabulary")
    return eligible


def canonical(bundle, boundary):
    """Normalize representation only; never intersect universes or fix values."""
    # TODO: split this dispatcher into one canonical_* function per boundary
    # if it ever grows beyond the current four flat, fully tested branches.
    m, a = bundle["manifest"], bundle["artifacts"]
    patients = unique(m["patient_ids"])
    if any(not isinstance(p, str) or not p for p in patients):
        raise ValueError("Patient IDs must be opaque nonempty strings")
    if boundary == "histories":
        records = []
        for row in a["histories.jsonl"]:
            row = dict(row)
            if row["patient_id"] not in patients or not row["diagnosis_id"]:
                raise ValueError("Invalid history membership or diagnosis identity")
            row["mapped_concepts"] = tuple(
                sorted(unique(concept(c) for c in row["mapped_concepts"]), key=int)
            )
            if row["source_concept_id"] is not None:
                concept(row["source_concept_id"])
            records.append(row)
        return {
            "patients": sorted(patients),
            "records": keyed(
                records,
                ("patient_id", "diagnosis_id"),
                (
                    "visit_id",
                    "event_time",
                    "source_value",
                    "source_concept_id",
                    "mapped_concepts",
                    "unmapped_reason",
                ),
            ),
        }
    if boundary == "graphs":
        counting_vocabulary(bundle)
        result = {}
        for prefix in ("", "uncut_"):
            nodes = a[prefix + "concepts.tsv"]
            ids = unique(concept(r["concept_id"]) for r in nodes)
            unique(r["row_id"] for r in nodes)
            edges = []
            for r in a[prefix + "edges.tsv"]:
                if (
                    r["parent_id"] not in ids
                    or r["child_id"] not in ids
                    or r["relation"] != "is_a"
                ):
                    raise ValueError("Invalid directed graph edge")
                edges.append((r["parent_id"], r["child_id"], r["relation"]))
            result[prefix + "nodes"] = sorted(
                (r["concept_id"], r["label"], int(r["root_depth"])) for r in nodes
            )
            result[prefix + "edges"] = sorted(unique(edges))
        result["closure_links"] = sorted(
            unique(
                (
                    concept(r["ancestor_id"]),
                    concept(r["descendant_id"]),
                    int(r["distance"]),
                )
                for r in a["closure_links.tsv"]
            )
        )
        for prefix in ("", "uncut_"):
            result[prefix + "consumer"] = graph_metrics(bundle, prefix)
        return result
    if boundary == "rollup":
        sources = unique(concept(c) for c in m["source_ids"])
        statuses = a["rollup_status.tsv"]
        if set(unique(r["source_id"] for r in statuses)) != set(sources):
            raise ValueError("Incomplete roll-up source coverage")
        targets = []
        retained = counting_vocabulary(bundle)
        for r in a["rollup.tsv"]:
            if r["source_id"] not in sources or r["target_id"] not in retained:
                raise ValueError("Invalid roll-up pair")
            targets.append((r["source_id"], r["target_id"]))
        return {
            "sources": sorted(sources, key=int),
            "observed_sources": sorted(
                unique(concept(c) for c in m["observed_source_ids"]), key=int
            ),
            "targets": sorted(unique(targets)),
            "statuses": sorted(
                (
                    r["source_id"],
                    int(r["root_depth"]) if r["root_depth"] != "" else None,
                    r["reason"],
                )
                for r in statuses
            ),
        }
    if boundary == "counts":
        rows = unique(concept(c) for c in m["row_concept_ids"])
        columns = unique(concept(c) for c in m["column_concept_ids"])
        retained = counting_vocabulary(bundle)
        if (
            set(rows) != retained
            or set(columns) != retained
            or m["shape"] != [len(rows), len(columns)]
        ):
            raise ValueError("Matrix axes do not cover the full retained universe")
        entries, seen = [], set()
        for r in a["counts.tsv"]:
            i, j, value = (int(r[k]) for k in ("row", "column", "count"))
            if (
                not 0 <= i < len(rows)
                or not 0 <= j < len(columns)
                or value <= 0
                or (i, j) in seen
            ):
                raise ValueError("Invalid sparse integer coordinate")
            if any(str(int(r[k])) != r[k] for k in ("row", "column", "count")):
                raise ValueError("Matrix entries must be canonical integers")
            seen.add((i, j))
            entries.append((rows[i], columns[j], value))
        presence = a["patient_presence.jsonl"]
        if set(unique(r["patient_id"] for r in presence)) != set(patients):
            raise ValueError("Incomplete patient-presence coverage")
        for r in presence:
            if not set(unique(r["concept_ids"])) <= retained:
                raise ValueError("Presence contains an unknown concept")
        from .consumer import validate_matrix

        validate_matrix(patients, rows, entries, presence)
        return {
            "rows": sorted(rows, key=int),
            "columns": sorted(columns, key=int),
            "shape": m["shape"],
            "entries": sorted(entries),
            "nonzero_tuples": nonzero_tuples(entries),
            "presence": sorted(
                (r["patient_id"], sorted(r["concept_ids"], key=int)) for r in presence
            ),
        }
    raise ValueError("Unknown comparison boundary")


def differences(left, right):
    """Compact structural diagnostics; this API is restricted to generated data."""
    result = {}
    for field in left.keys() | right.keys():
        if not equivalent(left.get(field), right.get(field)):
            if isinstance(left.get(field), list) and isinstance(right.get(field), list):
                l = {json.dumps(x, sort_keys=True) for x in left[field]}
                r = {json.dumps(x, sort_keys=True) for x in right[field]}
                result[field] = {
                    "keep_only": sorted(l - r),
                    "pyhealth_only": sorted(r - l),
                }
            else:
                result[field] = {"keep": left.get(field), "pyhealth": right.get(field)}
    if "entries" in result:
        l = {(i, j): v for i, j, v in left["entries"]}
        r = {(i, j): v for i, j, v in right["entries"]}
        result["maximum_absolute_count_error"] = max(
            (abs(l.get(k, 0) - r.get(k, 0)) for k in l.keys() | r.keys()), default=0
        )
    return result


def compare_bundles(keep, pyhealth):
    results = {}
    for boundary in BOUNDARIES:
        if keep is None or pyhealth is None:
            results[boundary] = {
                "status": "missing_reference" if keep is None else "error"
            }
            continue
        lm, rm = keep["manifest"], pyhealth["manifest"]
        provenance = [m.get("boundaries", {}).get(boundary, {}) for m in (lm, rm)]
        if any(p.get("execution_status") != "produced" for p in provenance):
            results[boundary] = {"status": "missing_reference"}
            continue
        from .fixture import SETTINGS

        if (
            lm.get("settings") != SETTINGS
            or lm.get("settings") != rm.get("settings")
            or not lm.get("inputs")
            or lm.get("inputs") != rm.get("inputs")
            or any(
                p.get("common_stage_inputs") != [] or p.get("independent") is not True
                for p in provenance
            )
            or provenance[0].get("kind")
            not in ("keep_reconstruction", "released_keep_code", "author_artifact")
            or provenance[1].get("kind") != "pyhealth"
        ):
            results[boundary] = {
                "status": "incomparable",
                "reason": "inputs_settings_or_lineage",
            }
            continue
        try:
            left, right = canonical(keep, boundary), canonical(pyhealth, boundary)
            results[boundary] = {
                "status": "equal" if equivalent(left, right) else "different",
                "differences": differences(left, right),
                "keep_kind": provenance[0]["kind"],
                "pyhealth_kind": provenance[1]["kind"],
            }
        except (KeyError, TypeError, ValueError) as error:
            results[boundary] = {"status": "error", "error_type": type(error).__name__}
    return results


def assert_required(summary):
    failed = [
        name for name in BOUNDARIES if summary["boundaries"][name]["status"] != "equal"
    ]
    if any(r.get("status") != "passed" for r in summary.get("consumers", {}).values()):
        failed.append("consumer_contracts")
    if failed:
        raise AssertionError("Required comparison did not pass: " + ", ".join(failed))


def aligned_dense(bundle, axis):
    matrix = canonical(bundle, "counts")
    if set(axis) != set(matrix["rows"]) or len(axis) != len(set(axis)):
        raise ValueError("Alignment requires complete matching axes")
    values = {(r, c): n for r, c, n in matrix["entries"]}
    return [[values.get((r, c), 0) for c in axis] for r in axis]
