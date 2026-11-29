"""Consumer contracts for the small generated baseline, without training."""

import math
from collections import Counter
from itertools import combinations_with_replacement

import networkx as nx

from .fixture import ROOT, VERSION

REL_TOL = ABS_TOL = 1e-12


def equivalent(left, right):
    """Exact identities/integers/coverage; tolerance only for derived floats."""
    if type(left) is not type(right):
        return False
    if isinstance(left, float):
        return math.isclose(left, right, rel_tol=REL_TOL, abs_tol=ABS_TOL)
    if isinstance(left, dict):
        return left.keys() == right.keys() and all(
            equivalent(left[k], right[k]) for k in left
        )
    if isinstance(left, (list, tuple)):
        return len(left) == len(right) and all(
            equivalent(a, b) for a, b in zip(left, right, strict=True)
        )
    return left == right


def graph_metrics(bundle, prefix="", pairs=None):
    """Direct-edge ancestors; depths remain the producer's closure declarations.

    Automatic pair enumeration is restricted to small, explicitly synthetic
    graphs. No all-pairs export for a real vocabulary is supported.
    """
    a = bundle["artifacts"]
    graph = nx.DiGraph()
    graph.add_nodes_from(r["concept_id"] for r in a[prefix + "concepts.tsv"])
    graph.add_edges_from(
        (r["parent_id"], r["child_id"]) for r in a[prefix + "edges.tsv"]
    )
    if not nx.is_directed_acyclic_graph(graph):
        raise ValueError("Consumer graph must be a DAG")
    ancestors = {c: nx.ancestors(graph, c) | {c} for c in graph}
    counts = Counter(c for values in ancestors.values() for c in values)
    ic = {c: -math.log(counts[c] / len(graph)) for c in graph}
    if pairs is None:
        synthetic = (
            bundle["manifest"].get("synthetic") is True
            or bundle["manifest"].get("fixture_version") == VERSION
        )
        if not synthetic or len(graph) > 100:
            raise ValueError("Similarity enumeration requires a small synthetic graph")
        pairs = combinations_with_replacement(sorted(graph, key=int), 2)
    similarities = {}
    for left, right in pairs:
        common = ancestors.get(left, set()) & ancestors.get(right, set())
        if not common:
            continue  # Missing is not a measured zero.
        resnik = max(ic[c] for c in common)
        denominator = ic[left] + ic[right]
        value = (resnik, 2 * resnik / denominator if denominator > 0 else 0.0)
        similarities[f"{left}:{right}"] = similarities[f"{right}:{left}"] = value
    return {
        "ancestors": {c: sorted(values, key=int) for c, values in ancestors.items()},
        "subsumer_counts": dict(counts),
        "ic": ic,
        "isolates": sorted(nx.isolates(graph), key=int),
        "similarities": similarities,
    }


def nonzero_tuples(entries):
    """Fixed analysis weights; released trainer uses an adaptive cutoff."""
    return [
        (r, c, n, math.log(n), min((n / 50) ** 0.75, 1.0))
        for r, c, n in sorted(entries)
    ]


def validate_matrix(patients, axes, entries, presence):
    values = {(r, c): n for r, c, n in entries}
    prevalence = Counter(c for row in presence for c in row["concept_ids"])
    expected = Counter(
        (r, c)
        for row in presence
        for r in row["concept_ids"]
        for c in row["concept_ids"]
    )
    if values != dict(expected):
        raise ValueError("Counts disagree with patient presence")
    for c in axes:
        if values.get((c, c), 0) != prevalence[c]:
            raise ValueError("Diagonal differs from prevalence")
    for (r, c), n in values.items():
        if values.get((c, r), 0) != n:
            raise ValueError("Matrix is asymmetric")
        if not 0 <= n <= min(prevalence[r], prevalence[c]) <= len(patients):
            raise ValueError("Count exceeds prevalence or patient bound")


def baseline_oracle(bundle):
    """Hand-derived ETL fixture expectations, independent of either producer."""
    from .compare import aligned_dense, canonical

    a = bundle["artifacts"]
    direct = {
        (ROOT, "100"),
        (ROOT, "400"),
        ("100", "200"),
        ("200", "300"),
        ("400", "500"),
        ("500", "700"),
    }
    filtered = {ROOT, "100", "200", "300", "400", "500", "700", "20", "1100"}
    uncut = filtered | {"600", "800", "900"}
    depths = {
        ROOT: 0,
        "100": 3,
        "400": 3,
        "200": 4,
        "500": 4,
        "300": 5,
        "700": 5,
        "20": 4,
        "1100": 4,
        "600": 6,
        "800": 6,
        "900": 6,
    }
    for prefix, nodes, edges, root_count, branch_count in (
        ("", filtered, direct, 7, 3),
        ("uncut_", uncut, direct | {("300", "600"), ("700", "600")}, 8, 4),
    ):
        actual_nodes = {
            r["concept_id"]: int(r["root_depth"]) for r in a[prefix + "concepts.tsv"]
        }
        actual_edges = {
            (r["parent_id"], r["child_id"]) for r in a[prefix + "edges.tsv"]
        }
        if actual_nodes != {c: depths[c] for c in nodes} or actual_edges != edges:
            raise ValueError(
                "Baseline graph differs from hand-derived nodes/edges/depths"
            )
        metrics = graph_metrics(bundle, prefix)
        if metrics["ancestors"]["300"] != sorted([ROOT, "100", "200", "300"], key=int):
            raise ValueError("Incorrect ancestor-or-self set")
        expected_counts = {
            ROOT: root_count,
            "100": branch_count,
            "400": branch_count,
            "200": branch_count - 1,
            "500": branch_count - 1,
            "300": branch_count - 2,
            "700": branch_count - 2,
            "20": 1,
            "1100": 1,
        }
        if prefix:
            expected_counts.update({"600": 1, "800": 1, "900": 1})
        expected_ic = {c: math.log(len(nodes) / n) for c, n in expected_counts.items()}
        if metrics["subsumer_counts"] != expected_counts or not equivalent(
            metrics["ic"], expected_ic
        ):
            raise ValueError("Incorrect subsumer counts or information content")
        root_ic = math.log(len(nodes) / root_count)
        expected_sim = (root_ic, root_ic / expected_ic["300"])
        if not equivalent(metrics["similarities"]["300:700"], expected_sim):
            raise ValueError("Incorrect Resnik/Lin result")
        if "20:100" in metrics["similarities"]:
            raise ValueError("Missing similarity was filled")
        expected_isolates = (
            ["20", "1100"] if not prefix else ["20", "800", "900", "1100"]
        )
        if metrics["isolates"] != expected_isolates:
            raise ValueError("Incorrect isolate coverage")
    counts = canonical(bundle, "counts")
    six = {"100", "200", "300", "400", "500", "700"}
    left = {"100", "200", "300"}
    expected = {(r, c): 2 + int(r in left and c in left) for r in six for c in six}
    expected["1100", "1100"] = 1
    if {(r, c): n for r, c, n in counts["entries"]} != expected:
        raise ValueError("Original fixture counts changed")
    expected_presence = {
        "p1": six,
        "p2": six,
        "p3": set(),
        "empty": set(),
        "p5": left,
        "p6": {"1100"},
    }
    if {p: set(cs) for p, cs in counts["presence"]} != expected_presence:
        raise ValueError("Original fixture presence changed")
    targets = canonical(bundle, "rollup")["targets"]
    if [t for s, t in targets if s == "300"] != ["300"]:
        raise ValueError("Retained source must map only to itself")
    axis = counts["rows"]
    dense = aligned_dense(bundle, axis)
    if any(
        dense[i][j] != expected.get((r, c), 0)
        for i, r in enumerate(axis)
        for j, c in enumerate(axis)
    ):
        raise ValueError("Dense/sparse disagreement")
    return {
        "status": "passed",
        "filtered_nodes": 9,
        "uncut_nodes": 12,
        "matrix_axes": len(axis),
        "nonzero_tuples": len(expected),
        "zero_rows": ["20"],
        "count_one": [["1100", "1100", 1]],
        "checks": "graph alignment, ancestors, subsumers, IC, Resnik/Lin, missing coverage, dense/sparse, symmetry, prevalence, bounds, fixed GloVe tuples",
    }
