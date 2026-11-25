"""Measure closure and orphan-rescue effects on ontology traversal, without EHRs."""

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

from pyhealth_comparison._audit import (
    finish_inputs,
    input_identity,
    json_lines,
    launch,
    result_rows,
    selected_source,
    source_codes,
    topology,
    write_json,
)

ARMS = {
    "A_direct": (False, False),
    "B_closure": (True, False),
    "C_rescue": (False, True),
    "D_closure_rescue": (True, True),
}
CONTRASTS = (
    ("A_direct", "B_closure"),
    ("A_direct", "C_rescue"),
    ("B_closure", "D_closure_rescue"),
    ("C_rescue", "D_closure_rescue"),
)


def edge_pairs(frame):
    return {
        (str(p), str(c)) for p, c in frame.select("parent_id", "child_id").iter_rows()
    }


def prepare(vocabulary):
    """Read full ancestry once; freeze rescue from the direct uncut graph."""
    import polars as pl
    from pyhealth.medcode.omop.condition_hierarchy import _rescue_orphans

    hierarchy = vocabulary.condition_hierarchy(
        max_depth=None,
        depth_measure="min",
        connect_orphans=False,
    )
    direct = edge_pairs(hierarchy.edges)
    rescued = _rescue_orphans(
        hierarchy.nodes, hierarchy.edges, hierarchy.ancestors, hierarchy.root_concept_id
    )
    rescue = edge_pairs(rescued.filter(pl.col("rescued")))
    closure = {
        (str(p), str(c))
        for c, p in hierarchy.ancestors.filter(pl.col("distance") == 1)
        .select("concept_id", "ancestor_id")
        .iter_rows()
    }
    domains = {
        str(c): d
        for c, d in vocabulary.scan("CONCEPT")
        .filter(
            (pl.col("vocabulary_id") == "SNOMED")
            & (pl.col("standard_concept") == "S")
            & (pl.col("invalid_reason").fill_null("").str.strip_chars() == "")
        )
        .select("concept_id", "domain_id")
        .collect(engine="streaming")
        .iter_rows()
    }
    return {
        "hierarchy": hierarchy,
        "direct": direct,
        "closure": closure,
        "rescue": rescue,
        "domains": domains,
        "depths": {
            str(c): int(d)
            for c, d in hierarchy.nodes.select("concept_id", "depth").iter_rows()
        },
        "root": str(hierarchy.root_concept_id),
    }


def make_processor(data, arm, policy, max_depth, include_root):
    from pyhealth.graph import KnowledgeGraph
    from pyhealth.processors import AncestorRollupProcessor

    closure, rescue = ARMS[arm]
    edges = data["direct"] | (data["rescue"] if rescue else set())
    graph = KnowledgeGraph(
        triples=[(p, "is_a", c) for p, c in sorted(edges)],
        entity2id={c: i for i, c in enumerate(sorted(data["depths"]))},
        relation2id={"is_a": 0},
    )
    return AncestorRollupProcessor(
        knowledge_graph=graph,
        domain_by_code=data["domains"],
        hierarchy_relation="is_a",
        root=data["root"],
        root_depths=data["depths"],
        target_policy=policy,
        max_depth=max_depth,
        include_root=include_root,
        on_unmapped="empty",
        path_source="closure" if closure else "direct",
        closure_pairs=sorted(data["closure"]) if closure else None,
        include_external_codes=True,
    )


def contrast(before, after):
    if set(before) != set(after):
        raise ValueError("Policy contrast source universes differ")
    rows = []
    for source in sorted(before):
        a, b = before[source], after[source]
        if a != b:
            rows.append(
                {
                    "source": source,
                    "before": a,
                    "after": b,
                    "gained_targets": sorted(set(b["targets"]) - set(a["targets"])),
                    "lost_targets": sorted(set(a["targets"]) - set(b["targets"])),
                }
            )
    return {
        "changed_sources": len(rows),
        "no_target_to_mapped": sum(
            r["before"]["reason"] == "no_target" and bool(r["after"]["targets"])
            for r in rows
        ),
        "sources_gaining_targets": sum(bool(r["gained_targets"]) for r in rows),
        "sources_losing_targets": sum(bool(r["lost_targets"]) for r in rows),
    }, rows


def raw_parent_evidence(vocabulary, codes, nodes):
    """Local row evidence for witnesses, including parents excluded by filtering."""
    import polars as pl

    if not codes:
        return {}
    links = (
        vocabulary.scan("CONCEPT_RELATIONSHIP")
        .filter(
            (pl.col("relationship_id") == "Is a")
            & pl.col("concept_id_1").is_in([int(c) for c in codes])
        )
        .select("concept_id_1", "concept_id_2", "invalid_reason")
        .collect(engine="streaming")
    )
    ids = set(links["concept_id_2"].to_list()) | {int(c) for c in codes}
    metadata = {
        str(r["concept_id"]): r
        for r in vocabulary.scan("CONCEPT")
        .filter(pl.col("concept_id").is_in(sorted(ids)))
        .select(
            "concept_id",
            "concept_name",
            "domain_id",
            "vocabulary_id",
            "standard_concept",
            "invalid_reason",
        )
        .collect(engine="streaming")
        .to_dicts()
    }
    result = {c: {"concept": metadata.get(c), "raw_parents": []} for c in codes}
    for child, parent, invalid in links.iter_rows():
        result[str(child)]["raw_parents"].append(
            {
                "parent": str(parent),
                "relationship_invalid_reason": invalid,
                "parent_in_traversal_universe": str(parent) in nodes,
                "parent_metadata": metadata.get(str(parent)),
            }
        )
    for value in result.values():
        value["raw_parents"].sort(key=lambda row: row["parent"])
    return result


def evaluate(vocabulary, output, max_depth=5, include_root=False, examples=3):
    import polars as pl

    data = prepare(vocabulary)
    output = Path(output)
    report = {
        "schema": "ontology-policy-audit-v1",
        "max_depth": max_depth,
        "include_root": include_root,
        "root": data["root"],
        "arms": {},
        "policies": {},
        "complete": False,
        "rescue_rule": "Fixed from uncut direct graph: nearest kept ancestor; numeric ancestor-ID tie break",
        "claim": "Ontology-only policy effects; no cohort impact or author-behavior claim",
    }
    graphs = {}
    for arm, (closure, rescue) in ARMS.items():
        edges = (
            data["direct"]
            | (data["closure"] if closure else set())
            | (data["rescue"] if rescue else set())
        )
        graphs[arm] = topology(data["depths"], edges, data["root"])
        report["arms"][arm] = {
            k: len(v) if isinstance(v, list) else v for k, v in graphs[arm].items()
        }
    write_json(output / "topology.json", graphs)
    json_lines(
        output / "edges.jsonl",
        (
            {
                "parent": p,
                "child": c,
                "direct": (p, c) in data["direct"],
                "separation_one": (p, c) in data["closure"],
                "rescue": (p, c) in data["rescue"],
            }
            for p, c in sorted(data["direct"] | data["closure"] | data["rescue"])
        ),
    )
    report["edge_sources"] = {
        "direct": len(data["direct"]),
        "separation_one": len(data["closure"]),
        "closure_only": len(data["closure"] - data["direct"]),
        "rescue": len(data["rescue"]),
        "rescue_also_separation_one": len(data["rescue"] & data["closure"]),
    }
    # This is a separate, truncated public-reader export, not a roll-up arm.
    limited = {}
    for rescue in (False, True):
        h = vocabulary.condition_hierarchy(
            max_depth=max_depth, depth_measure="min", connect_orphans=rescue
        )
        stats = topology(
            {str(c) for c in h.nodes["concept_id"]}, edge_pairs(h.edges), data["root"]
        )
        limited[str(rescue).lower()] = stats
        limited[str(rescue).lower()]["rescued_edges"] = sorted(
            edge_pairs(h.edges.filter(pl.col("rescued")))
        )
    write_json(output / "reader-cutoff.json", limited)
    report["reader_cutoff"] = {
        side: {k: len(v) if isinstance(v, list) else v for k, v in stats.items()}
        for side, stats in limited.items()
    }
    witness_records = []
    all_retained_results = None
    for policy in ("all_retained", "first_retained"):
        results, processors = {}, {}
        retained = None
        for arm in ARMS:
            processor = make_processor(data, arm, policy, max_depth, include_root)
            codes, controls = source_codes(processor)
            current_retained = set(processor.retained_codes)
            if retained is not None and retained != current_retained:
                raise AssertionError("Policy experiment changed retained membership")
            retained = current_retained
            results[arm] = result_rows(processor, codes)
            processors[arm] = processor
            json_lines(
                output / f"{policy}-{arm}.jsonl",
                ({"source": c, **row} for c, row in results[arm].items()),
            )
        entry = {
            "sources_evaluated": len(codes),
            "controls": controls,
            "retained_count": len(retained),
            "contrasts": {},
            "reason_counts": {
                arm: dict(Counter(r["reason"] for r in rows.values()))
                for arm, rows in results.items()
            },
        }
        for before, after in CONTRASTS:
            name = f"{before}-to-{after}"
            stats, rows = contrast(results[before], results[after])
            if policy == "all_retained" and any(r["lost_targets"] for r in rows):
                raise AssertionError("Adding edges removed all_retained targets")
            entry["contrasts"][name] = stats
            json_lines(output / f"{policy}-{name}-differences.jsonl", rows)
            # Examples are deterministic and stratified by reason transition.
            groups = defaultdict(list)
            for row in rows:
                groups[(row["before"]["reason"], row["after"]["reason"])].append(row)
            for group in sorted(groups):
                for row in groups[group][:examples]:
                    code = row["source"]
                    record = {
                        "policy": policy,
                        "contrast": name,
                        **row,
                        "incoming_closure_edges": sorted(
                            e for e in data["closure"] if e[1] == code
                        ),
                        "incoming_rescue_edges": sorted(
                            e for e in data["rescue"] if e[1] == code
                        ),
                    }
                    for label, arm in (("before", before), ("after", after)):
                        projected = processors[arm].process([code])
                        ids = projected.node_ids.tolist()
                        graph = processors[arm].knowledge_graph
                        record[label + "_successful_path_edges"] = sorted(
                            (graph.id2entity[ids[p]], graph.id2entity[ids[c]])
                            for p, c in projected.edge_index.t().tolist()
                        )
                    witness_records.append(record)
        if policy == "all_retained":
            all_retained_results = results["B_closure"]
            shallow = sorted(set(graphs["A_direct"]["parentless_nonroot"]) & retained)
            witness_records.extend(
                {
                    "policy": policy,
                    "contrast": "shallow-orphan-identity",
                    "source": code,
                    "source_depth": data["depths"][code],
                    "arm_results": {arm: results[arm][code] for arm in ARMS},
                }
                for code in shallow[:examples]
            )
            # Full closure lookup is a diagnostic comparator, not a traversal oracle.
            full = defaultdict(set)
            for child, parent, _ in data["hierarchy"].ancestors.iter_rows():
                if str(parent) in retained:
                    full[str(child)].add(str(parent))
            rows = []
            for code in sorted(data["depths"]):
                expected = [code] if code in retained else sorted(full[code])
                actual = results["B_closure"][code]["targets"]
                if expected != actual:
                    rows.append(
                        {
                            "source": code,
                            "traversal_targets": actual,
                            "full_closure_targets": expected,
                            "source_depth": data["depths"][code],
                        }
                    )
            json_lines(output / "full-closure-lookup-differences.jsonl", rows)
            entry["full_closure_lookup_changed_sources"] = len(rows)
            # Include witnesses even when neither closure nor rescue fixes a source.
            witness_records.extend(
                {"policy": policy, "contrast": "closure-vs-full-lookup", **r}
                for r in rows[:examples]
            )
        else:
            stats, rows = contrast(all_retained_results, results["B_closure"])
            report["target_policy_contrast_under_closure"] = stats
            json_lines(output / "target-policy-differences.jsonl", rows)
            witness_records.extend(
                {"contrast": "all-retained-to-first-retained", **r}
                for r in rows[:examples]
            )
        report["policies"][policy] = entry
    selected = {r["source"] for r in witness_records}
    evidence = raw_parent_evidence(vocabulary, selected, data["depths"])
    candidates = defaultdict(list)
    for child, parent, distance in data["hierarchy"].ancestors.iter_rows():
        if str(child) in selected:
            candidates[str(child)].append(
                {"ancestor": str(parent), "distance": int(distance)}
            )
    for row in witness_records:
        row["evidence"] = evidence[row["source"]]
        row["uncut_ancestor_candidates"] = sorted(
            candidates[row["source"]], key=lambda r: (r["distance"], int(r["ancestor"]))
        )
    write_json(output / "examples.json", witness_records)
    report["complete"] = True
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--athena", type=Path, required=True)
    parser.add_argument("--checkout", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--max-depth", type=int, default=5)
    parser.add_argument("--include-root", action="store_true")
    parser.add_argument("--examples", type=int, default=3)
    parser.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.max_depth < 0 or args.examples < 0:
        parser.error("max-depth and examples must be nonnegative")
    output = args.output.absolute()
    if not args.worker:
        output.mkdir(mode=0o700)
        write_json(output / "summary.json", {"complete": False})
        inputs = input_identity(args.athena)
        argv = [
            "--athena",
            str(args.athena.absolute()),
            "--checkout",
            str(args.checkout.absolute()),
            "--output",
            str(output),
            "--max-depth",
            str(args.max_depth),
            "--examples",
            str(args.examples),
        ]
        if args.include_root:
            argv.append("--include-root")
        launch(
            "keep_comparison.ontology_audit", args.checkout, argv, output / "worker.log"
        )
        finish_inputs(args.athena, inputs)
        report = json.loads((output / "summary.json").read_text())
        report.update(inputs=inputs, input_stability_verified=True, complete=True)
        write_json(output / "summary.json", report)
        print("Ontology policy audit complete; inspect summary.json and examples.json")
        return
    from pyhealth.medcode import OMOPVocabulary

    source = selected_source(args.checkout)
    report = evaluate(
        OMOPVocabulary(args.athena),
        output,
        args.max_depth,
        args.include_root,
        args.examples,
    )
    if selected_source(args.checkout) != source:
        raise ValueError("PyHealth source changed during audit")
    report["source"] = source
    report["complete"] = False  # Parent verifies input stability before completion.
    write_json(output / "summary.json", report)


if __name__ == "__main__":
    main()
