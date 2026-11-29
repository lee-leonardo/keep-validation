"""Tables and figures over audited bundles; no preprocessing computations."""

import html
import json
from pathlib import Path

import matplotlib.pyplot as plt
import networkx as nx
import numpy as np
import pandas as pd
from IPython.display import HTML, Markdown, display
from matplotlib.lines import Line2D

from . import BOUNDARIES
from .compare import aligned_dense, canonical
from .fixture import INPUT_FILES

NAMES = {"keep": "KEEP reconstruction", "pyhealth": "PyHealth"}
LABELS = {
    "histories": "Patient histories",
    "graphs": "Ontology graphs",
    "rollup": "Ancestor targets",
    "counts": "Raw patient counts",
}


def details(title, value):
    """Collapsible provenance works in both notebook and HTML export."""
    display(
        HTML(
            "<details><summary>"
            + html.escape(title)
            + '</summary><pre style="white-space:pre-wrap;overflow-wrap:anywhere;padding:14px">'
            + html.escape(json.dumps(value, indent=2, ensure_ascii=False))
            + "</pre></details>"
        )
    )


def style():
    display(
        HTML("""<style>
    .keep-cards {display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:12px;margin:20px 0}
    .keep-card {padding:16px;border:1px solid #cbd5e1;border-radius:8px;background:#f8fafc;color:#0f172a}
    .keep-card strong {display:block;margin-top:8px;font-size:22px}
    .keep-table {border-collapse:collapse;width:100%;font-size:13px;margin:12px 0 22px;color:#0f172a;background:white}
    .keep-table th {background:#e2e8f0;text-align:left;font-weight:600}
    .keep-table td,.keep-table th {padding:8px 10px;border-bottom:1px solid #e2e8f0;vertical-align:top}
    .keep-table td {white-space:normal;overflow-wrap:anywhere}
    .keep-scroll {overflow-x:auto}
    .keep-caption {font-size:13px;color:#475569;margin:8px 0 16px}
    </style>""")
    )


def frame(value, *, limit=24):
    data = value.copy() if isinstance(value, pd.DataFrame) else pd.DataFrame(value)
    if data.empty:
        display(Markdown("_No rows._"))
        return
    shown = data.head(limit).copy()
    for column in shown.columns:
        shown[column] = shown[column].map(
            lambda v: (
                json.dumps(v, ensure_ascii=False)
                if isinstance(v, (list, dict, tuple))
                else v
            )
        )
    display(
        HTML(
            '<div class="keep-scroll">'
            + shown.to_html(index=False, escape=True, classes="keep-table", border=0)
            + "</div>"
        )
    )
    if len(data) > limit:
        display(
            Markdown(
                f"Showing {limit} of {len(data)} rows. Set `MAX_ROWS` to see more; the saved bundles contain every row."
            )
        )


def overview(summary, bundles):
    cards = []
    for boundary in BOUNDARIES:
        status = summary["boundaries"][boundary]["status"]
        cards.append(
            f'<div class="keep-card">{html.escape(LABELS[boundary])}<strong>{html.escape(status.upper())}</strong></div>'
        )
    display(HTML('<div class="keep-cards">' + "".join(cards) + "</div>"))
    rows = []
    for side, bundle in bundles.items():
        if bundle is None:
            rows.append({"Implementation": NAMES[side], "Status": "unavailable"})
            continue
        m, a = bundle["manifest"], bundle["artifacts"]
        rows.append(
            {
                "Implementation": NAMES[side],
                "Patients": len(m["patient_ids"]),
                "Diagnoses": len(a["histories.jsonl"]),
                "Filtered graph nodes": len(a["concepts.tsv"]),
                "Uncut nodes": len(a["uncut_concepts.tsv"]),
                "Matrix": f"{m['shape'][0]} × {m['shape'][1]}",
                "Nonzero counts": len(a["counts.tsv"]),
            }
        )
    frame(rows)


def provenance(summary, bundles):
    rows = []
    for side, info in summary["implementations"].items():
        source = info.get("source", {})
        rows.append(
            {
                "Implementation": NAMES[side],
                "Status": info["status"],
                "Base revision": source.get("revision", "unavailable"),
                "Fingerprinted source files": len(source.get("source_hashes", {})),
                "Untracked source files": len(
                    source.get("untracked_source_hashes", {})
                ),
            }
        )
    frame(rows)
    trace = []
    for side, bundle in bundles.items():
        if bundle:
            for b, info in bundle["manifest"]["boundaries"].items():
                trace.append(
                    {
                        "Implementation": NAMES[side],
                        "Boundary": LABELS[b],
                        "Producer": info["producer"],
                        "Provenance": info["kind"],
                        "Shared stage inputs": info["common_stage_inputs"],
                    }
                )
    frame(trace)
    keep = bundles.get("keep")
    if keep:
        details(
            "Mapping and timestamp contracts",
            {
                k: keep["native_manifest"].get(k, "undeclared")
                for k in ("mapping_contract", "timestamp_contract")
            },
        )


def inputs(config, summary, limit):
    rows = []
    for name in INPUT_FILES:
        separator = "\t" if name[0].isupper() else ","
        data = pd.read_csv(
            config["inputs"]["directory"] / name,
            sep=separator,
            dtype=str,
            keep_default_na=False,
        )
        rows.append(
            {
                "Table": name,
                "Rows": len(data),
                "Columns": ", ".join(data.columns),
                "SHA-256": summary["inputs"][name],
            }
        )
    frame(rows)
    display(Markdown("**Generated diagnosis sample**"))
    frame(
        pd.read_csv(
            config["inputs"]["directory"] / "condition_occurrence.csv",
            dtype=str,
            keep_default_na=False,
        ),
        limit=limit,
    )
    frame(
        [
            {"Setting": key, "Value": value}
            for key, value in summary["settings"].items()
        ],
        limit=40,
    )


def paired_histories(bundles, patient_id, limit):
    records = []
    patients = []
    for side, bundle in bundles.items():
        if bundle is None:
            continue
        patients.append(
            {
                "Implementation": NAMES[side],
                "Patient membership": bundle["manifest"]["patient_ids"],
            }
        )
        for row in bundle["artifacts"]["histories.jsonl"]:
            if not patient_id or row["patient_id"] == patient_id:
                records.append({"Implementation": NAMES[side], **row})
    frame(patients)
    frame(
        pd.DataFrame(records).sort_values(
            ["patient_id", "diagnosis_id", "Implementation"]
        )
        if records
        else [],
        limit=limit,
    )


def graph_view(bundles, directory, *, retained=False):
    prefix = "" if retained else "uncut_"
    fig, axes = plt.subplots(1, 2, figsize=(13, 5.8), constrained_layout=True)
    for ax, (side, bundle) in zip(axes, bundles.items(), strict=True):
        ax.set_title(NAMES[side], fontsize=13, fontweight="bold", pad=14)
        if bundle is None:
            ax.text(0.5, 0.5, "Bundle unavailable", transform=ax.transAxes, ha="center")
            ax.axis("off")
            continue
        nodes = bundle["artifacts"][prefix + "concepts.tsv"]
        graph = nx.DiGraph()
        for row in nodes:
            graph.add_node(row["concept_id"], depth=int(row["root_depth"]))
        direct = [
            (r["parent_id"], r["child_id"])
            for r in bundle["artifacts"][prefix + "edges.tsv"]
        ]
        graph.add_edges_from(direct)
        positions = (
            nx.multipartite_layout(graph, subset_key="depth", align="horizontal")
            if graph
            else {}
        )
        # Enforce y = closure depth; direct adjacency deliberately differs here.
        for code in positions:
            positions[code][1] = -graph.nodes[code]["depth"]
        eligible = set(bundle["manifest"]["row_concept_ids"])
        colors = ["#bfdbfe" if c in eligible else "#fed7aa" for c in graph]
        nx.draw_networkx_nodes(
            graph,
            positions,
            ax=ax,
            node_color=colors,
            node_size=1000,
            edgecolors="#334155",
            linewidths=0.8,
        )
        nx.draw_networkx_labels(graph, positions, ax=ax, font_size=9)
        nx.draw_networkx_edges(
            graph, positions, ax=ax, edge_color="#334155", arrowsize=16, node_size=1000
        )
        overlay = [
            (r["ancestor_id"], r["descendant_id"])
            for r in bundle["artifacts"]["closure_links.tsv"]
            if r["ancestor_id"] in graph
            and r["descendant_id"] in graph
            and (r["ancestor_id"], r["descendant_id"]) not in direct
        ]
        nx.draw_networkx_edges(
            graph,
            positions,
            ax=ax,
            edgelist=overlay,
            edge_color="#0d9488",
            style="dashed",
            arrowsize=16,
            node_size=1000,
            connectionstyle="arc3,rad=.12",
        )
        ax.margins(0.2, 0.13)
        ax.set_axis_off()
    fig.legend(
        handles=[
            Line2D([], [], color="#334155", label="Direct Is a"),
            Line2D(
                [], [], color="#0d9488", linestyle="--", label="Closure-only overlay"
            ),
            Line2D(
                [],
                [],
                marker="o",
                color="white",
                markerfacecolor="#bfdbfe",
                label="Retained target",
            ),
            Line2D(
                [],
                [],
                marker="o",
                color="white",
                markerfacecolor="#fed7aa",
                label="Traversal / root",
            ),
        ],
        loc="outside lower center",
        ncol=4,
        frameon=False,
    )
    directory = Path(directory)
    directory.mkdir(exist_ok=True)
    fig.savefig(directory / "ontology.png", dpi=160, bbox_inches="tight")
    plt.show()
    plt.close(fig)


def graph_tables(bundles, limit):
    for side, bundle in bundles.items():
        if bundle:
            display(
                Markdown(f"**{NAMES[side]} — filtered graph nodes (including root)**")
            )
            frame(bundle["artifacts"]["concepts.tsv"], limit=limit)
    if all(bundles.values()):
        display(
            Markdown(
                "Direct and closure links are compared separately; native row IDs remain in each bundle."
            )
        )


def rollup_table(bundles, source_id, limit):
    rows = []
    for side, bundle in bundles.items():
        if bundle:
            targets = {}
            for pair in bundle["artifacts"]["rollup.tsv"]:
                targets.setdefault(pair["source_id"], []).append(pair["target_id"])
            for row in bundle["artifacts"]["rollup_status.tsv"]:
                if not source_id or row["source_id"] == source_id:
                    rows.append(
                        {
                            "Implementation": NAMES[side],
                            **row,
                            "targets": sorted(
                                targets.get(row["source_id"], []), key=int
                            ),
                        }
                    )
    frame(rows, limit=limit)


def matrix_view(bundles, directory):
    axis_rows = []
    for side, bundle in bundles.items():
        if bundle:
            for i, (row, col) in enumerate(
                zip(
                    bundle["manifest"]["row_concept_ids"],
                    bundle["manifest"]["column_concept_ids"],
                    strict=True,
                )
            ):
                axis_rows.append(
                    {
                        "Implementation": NAMES[side],
                        "Native index": i,
                        "Row concept": row,
                        "Column concept": col,
                    }
                )
    frame(axis_rows)
    if not all(bundles.values()):
        display(Markdown("Matrix alignment awaits both bundles."))
        return
    left, right = (canonical(b, "counts") for b in bundles.values())
    if left["rows"] != right["rows"] or left["columns"] != right["columns"]:
        display(Markdown("**Full concept coverage differs. Alignment was refused.**"))
        return
    axis = left["rows"]
    arrays = [
        np.array(aligned_dense(b, axis), dtype=np.int64) for b in bundles.values()
    ]
    vmax = max(1, *(int(a.max()) for a in arrays if a.size))
    fig, axes = plt.subplots(1, 2, figsize=(12.5, 5.2), constrained_layout=True)
    for ax, values, title in zip(axes, arrays, NAMES.values(), strict=True):
        image = ax.imshow(values, vmin=0, vmax=vmax, cmap="Blues")
        ax.set_xticks(range(len(axis)), axis, rotation=45, ha="right")
        ax.set_yticks(range(len(axis)), axis)
        ax.set_xlabel("Column OMOP concept ID")
        ax.set_ylabel("Row OMOP concept ID")
        ax.set_title(title, fontweight="bold")
        for (i, j), value in np.ndenumerate(values):
            ax.text(
                j,
                i,
                str(value),
                ha="center",
                va="center",
                fontsize=10,
                color="white" if value > vmax * 0.55 else "#0f172a",
            )
    fig.colorbar(image, ax=axes, label="Patients", shrink=0.8, ticks=range(vmax + 1))
    directory = Path(directory)
    directory.mkdir(exist_ok=True)
    fig.savefig(directory / "counts.png", dpi=160, bbox_inches="tight")
    plt.show()
    plt.close(fig)


def diagnosis_trace(bundles, patient_id, diagnosis_id, pair):
    rows = []
    contributors = []
    for side, bundle in bundles.items():
        if bundle is None:
            continue
        a = bundle["artifacts"]
        diagnosis = next(
            (
                r
                for r in a["histories.jsonl"]
                if (r["patient_id"], r["diagnosis_id"]) == (patient_id, diagnosis_id)
            ),
            None,
        )
        if diagnosis is None:
            rows.append(
                {
                    "Implementation": NAMES[side],
                    "Stage": "Source diagnosis",
                    "Value": "Selection not found",
                }
            )
            continue
        targets = sorted(
            {
                r["target_id"]
                for r in a["rollup.tsv"]
                if r["source_id"] in diagnosis["mapped_concepts"]
            },
            key=int,
        )
        presence = next(
            r["concept_ids"]
            for r in a["patient_presence.jsonl"]
            if r["patient_id"] == patient_id
        )
        decoded = canonical(bundle, "counts")
        value = next((v for r, c, v in decoded["entries"] if (r, c) == pair), 0)
        for stage, detail in [
            ("Original source", diagnosis["source_value"]),
            ("Mapped concepts", diagnosis["mapped_concepts"]),
            ("This diagnosis's target union", targets),
            ("Patient presence after ≥2 diagnoses", presence),
            (f"Matrix {pair[0]} × {pair[1]}", value),
        ]:
            rows.append(
                {"Implementation": NAMES[side], "Stage": stage, "Value": detail}
            )
        for p in a["patient_presence.jsonl"]:
            contributors.append(
                {
                    "Implementation": NAMES[side],
                    "Patient": p["patient_id"],
                    f"Has {pair[0]}": pair[0] in p["concept_ids"],
                    f"Has {pair[1]}": pair[1] in p["concept_ids"],
                    "Contributes to selected pair": set(pair) <= set(p["concept_ids"]),
                }
            )
    frame(rows)
    frame(contributors)


def diagnostics(summary):
    differences = {
        b: r for b, r in summary["boundaries"].items() if r["status"] != "equal"
    }
    if differences:
        details("Boundary differences and missing coverage", differences)
    else:
        display(Markdown("No boundary differences."))
