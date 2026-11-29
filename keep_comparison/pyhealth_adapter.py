"""Export raw OMOP and later boundaries through the pinned public APIs."""

import csv
from datetime import datetime
from pathlib import Path

from . import BOUNDARIES
from .bundle import TABLES, write_bundle
from .provenance import checkout_identity, digest, runtime_identity


def _pinned_source(config):
    """Confirm the imported PyHealth is the configured checkout."""
    import pyhealth

    library = config["pyhealth"]
    source = checkout_identity(library["checkout"], library["revision"], "pyhealth")
    origin = Path(pyhealth.__file__).resolve()
    if origin != Path(library["checkout"]).resolve() / "pyhealth" / "__init__.py":
        raise ValueError("Imported PyHealth does not match the declared checkout")
    source["imported_module"] = "pyhealth/__init__.py"
    source["runtime"] = runtime_identity()
    return source


def _validate_time_domain(path):
    """Reject source timestamps outside the pinned reader's supported domain."""
    # Validate before the reader parses and casts.
    with path.open() as stream:
        for row in csv.DictReader(stream):
            value = row.get("condition_start_datetime")
            if value:
                try:
                    stamp = datetime.fromisoformat(value)
                except ValueError:
                    raise ValueError("Invalid source timestamp") from None
                if stamp.tzinfo is not None or stamp.microsecond:
                    raise ValueError(
                        "The initial adapter supports naive whole-second input timestamps"
                    )


def _build_dataset(root, cache):
    """Read the extract through OMOPDataset's public preprocessing hook."""
    import narwhals as nw
    import yaml
    from pyhealth.datasets import OMOPDataset

    class ComparisonOMOPDataset(OMOPDataset):
        # Public reader hook: no source patching or raw-file rewriting.
        def preprocess_condition_occurrence(self, frame):
            stamp = nw.col("condition_start_datetime")
            date = nw.col("condition_start_date")
            return frame.with_columns(
                nw.when(stamp.is_null() | (stamp == ""))
                .then(
                    nw.when(date.is_null() | (date == ""))
                    .then(nw.lit(None))
                    .otherwise(date + nw.lit(" 00:00:00"))
                )
                .otherwise(stamp)
                .alias("comparison_event_time")
            )

    attributes = {
        "person": (None, ["year_of_birth", "month_of_birth", "day_of_birth"]),
        "visit_occurrence": (
            "visit_start_datetime",
            ["visit_occurrence_id", "visit_end_datetime"],
        ),
        "death": ("death_datetime", ["death_datetime"]),
        "condition_occurrence": (
            "comparison_event_time",
            [
                "condition_occurrence_id",
                "condition_concept_id",
                "condition_source_value",
                "visit_occurrence_id",
                "condition_start_date",
                "condition_start_datetime",
            ],
        ),
    }
    tables = {}
    for table, (timestamp, attrs) in attributes.items():
        tables[table] = {
            "file_path": table + ".csv",
            "patient_id": "person_id",
            "timestamp": timestamp,
            "timestamp_format": "%Y-%m-%d %H:%M:%S",
            "attributes": attrs,
        }
    reader_config = cache / "reader.yaml"
    reader_config.write_text(yaml.safe_dump({"version": "5.3", "tables": tables}))
    return ComparisonOMOPDataset(
        root=str(root),
        tables=["condition_occurrence"],
        config_path=str(reader_config),
        cache_dir=str(cache / "reader"),
    )


def _collect_histories(patients, mapper):
    """Resolve every diagnosis with the pinned OMOP counter's mapping helpers."""
    # These pinned helpers preserve exactly the OMOP counter's mapping rules.
    # Their source dependency is recorded; they are not presented as a new API.
    from pyhealth.tasks.keep import _canonical_concept_id, _resolve_canonical_ids

    histories, duplicate_count, observed = [], 0, set()
    for patient in patients:
        seen, raw_seen = {}, {}
        for event in patient.get_events(event_type="condition_occurrence"):
            diagnosis_id = str(event.condition_occurrence_id or "").strip()
            if not diagnosis_id:
                raise ValueError("Missing diagnosis identity")
            raw_fields = tuple(
                getattr(event, key)
                for key in (
                    "condition_concept_id",
                    "condition_source_value",
                    "visit_occurrence_id",
                    "condition_start_date",
                    "condition_start_datetime",
                )
            )
            if raw_seen.setdefault(diagnosis_id, raw_fields) != raw_fields:
                raise ValueError("Conflicting original copies of diagnosis identity")
            canonical_id = _canonical_concept_id(event.condition_concept_id)
            mapped, reason = _resolve_canonical_ids(
                canonical_id,
                (event.condition_source_value or "").strip() or None,
                mapper,
            )
            stamp = event.timestamp
            row = {
                "patient_id": patient.patient_id,
                "diagnosis_id": diagnosis_id,
                "visit_id": event.visit_occurrence_id or None,
                "event_time": stamp.isoformat(timespec="microseconds")
                if stamp is not None
                else None,
                "source_value": event.condition_source_value or None,
                "source_concept_id": canonical_id,
                "mapped_concepts": sorted(set(mapped), key=int),
                "unmapped_reason": reason,
            }
            if diagnosis_id in seen:
                if seen[diagnosis_id] != row:
                    raise ValueError("Conflicting copies of diagnosis identity")
                duplicate_count += 1
                continue
            seen[diagnosis_id] = row
            histories.append(row)
            observed.update(mapped)
    histories = sorted(histories, key=lambda r: (r["patient_id"], r["diagnosis_id"]))
    return histories, duplicate_count, observed


def _vocabulary_artifacts(vocabulary, rollup, hierarchy, axes, observed, settings):
    """Tabulate both graphs and every source's ancestor targets and statuses."""
    import polars as pl

    graph = rollup.knowledge_graph
    artifacts = {}
    metadata = {str(r["concept_id"]): r for r in hierarchy.nodes.iter_rows(named=True)}
    filtered = list(axes)
    if settings["graph_include_root"]:
        filtered.append(settings["root"])
    for prefix, codes in (("", filtered), ("uncut_", list(graph.entity2id))):
        artifacts[prefix + "concepts.tsv"] = [
            {
                "row_id": i,
                "concept_id": c,
                "label": metadata[c]["concept_name"],
                "root_depth": metadata[c]["depth"],
            }
            for i, c in enumerate(codes)
        ]
        artifacts[prefix + "edges.tsv"] = [
            {
                "parent_id": str(r["parent_id"]),
                "child_id": str(r["child_id"]),
                "relation": "is_a",
            }
            for r in hierarchy.edges.iter_rows(named=True)
            if str(r["parent_id"]) in codes and str(r["child_id"]) in codes
        ]
    artifacts["closure_links.tsv"] = (
        [
            {
                "ancestor_id": str(r["ancestor_id"]),
                "descendant_id": str(r["concept_id"]),
                "distance": r["distance"],
            }
            for r in hierarchy.ancestors.iter_rows(named=True)
            if r["distance"] == 1
        ]
        if settings["path_source"] == "closure"
        else []
    )
    # Every vocabulary concept plus every observed mapped source, including
    # invalid/outside-domain/unknown diagnoses. The reference derives its own.
    declared = (
        vocabulary.scan("CONCEPT")
        .filter(
            (pl.col("vocabulary_id") == "SNOMED")
            & (pl.col("standard_concept") == "S")
            & (pl.col("invalid_reason").fill_null("").str.strip_chars() == "")
        )
        .select("concept_id")
        .collect()
        .get_column("concept_id")
    )
    sources = sorted(({str(c) for c in declared} - {"0"}) | observed, key=int)
    artifacts["rollup.tsv"] = []
    artifacts["rollup_status.tsv"] = []
    for result in rollup.rollup_codes(sources):
        artifacts["rollup.tsv"].extend(
            {"source_id": result.source, "target_id": t} for t in result.targets
        )
        artifacts["rollup_status.tsv"].append(
            {
                "source_id": result.source,
                "root_depth": result.source_depth,
                "reason": result.reason,
            }
        )
    return artifacts, sources


def _count_matrix(patients, rollup, mapper, axes):
    """Delegate counting to PyHealth while capturing patient presence."""
    from pyhealth.graph.cooccurrence import build_cooccurrence
    from pyhealth.tasks import build_keep_cooccurrence

    presence = []

    def counter(rows, *, concept_ids):
        def capture():
            for present in rows:
                presence.append(sorted(present, key=int))
                yield present

        return build_cooccurrence(capture(), concept_ids=concept_ids, device="cpu")

    matrix = build_keep_cooccurrence(
        patients,
        rollup=rollup,
        icd_mapper=mapper,
        concept_ids=axes,
        matrix_builder=counter,
    )
    sparse = matrix.matrix.coalesce()
    counts = [
        {"row": i, "column": j, "count": value}
        for (i, j), value in zip(
            sparse.indices().t().tolist(), sparse.values().tolist()
        )
    ]
    presence_rows = [
        {"patient_id": patient.patient_id, "concept_ids": present}
        for patient, present in zip(patients, presence, strict=True)
    ]
    return counts, presence_rows, list(sparse.shape)


def build(config, directory):
    """Export raw OMOP and later boundaries through the pinned public APIs."""
    from pyhealth.medcode import OMOPVocabulary
    from pyhealth.tasks import build_keep_omop_ancestor_rollup

    library = config["pyhealth"]
    source = _pinned_source(config)
    root = Path(config["inputs"]["directory"])
    output = Path(directory)
    cache = output.parent / "pyhealth-cache"
    cache.mkdir(mode=0o700)
    _validate_time_domain(root / "condition_occurrence.csv")
    dataset = _build_dataset(root, cache)
    patients = list(dataset.iter_patients())
    vocabulary = OMOPVocabulary(root)
    mapper = vocabulary.icd_mapper()
    settings = config["settings"]
    profile = {
        k: settings[k]
        for k in ("max_depth", "include_root", "target_policy", "path_source")
    }
    profile["on_unmapped"] = "empty"
    rollup = build_keep_omop_ancestor_rollup(vocabulary, **profile)
    hierarchy = vocabulary.condition_hierarchy(
        max_depth=None, depth_measure="min", connect_orphans=False
    )
    graph = rollup.knowledge_graph
    axes = sorted(rollup.retained_codes, key=graph.entity2id.__getitem__)
    histories, duplicate_count, observed = _collect_histories(patients, mapper)
    vocabulary_tables, sources = _vocabulary_artifacts(
        vocabulary, rollup, hierarchy, axes, observed, settings
    )
    counts, presence, shape = _count_matrix(patients, rollup, mapper, axes)
    artifacts = {name: [] for name in TABLES}
    artifacts["histories.jsonl"] = histories
    artifacts.update(vocabulary_tables)
    artifacts["counts.tsv"] = counts
    artifacts["patient_presence.jsonl"] = presence
    producer = {
        "histories": "pyhealth.datasets.OMOPDataset + keep_comparison.pyhealth_adapter",
        "graphs": "pyhealth.medcode.OMOPVocabulary.condition_hierarchy",
        "rollup": "pyhealth.tasks.build_keep_omop_ancestor_rollup",
        "counts": "pyhealth.tasks.build_keep_cooccurrence",
    }
    manifest = {
        "side": "pyhealth",
        "synthetic": True,
        "source": source,
        "inputs": config["input_digests"],
        "settings": settings,
        "patient_ids": sorted(p.patient_id for p in patients),
        "duplicate_rows_collapsed": duplicate_count,
        "row_concept_ids": axes,
        "column_concept_ids": axes,
        "shape": shape,
        "source_ids": sources,
        "observed_source_ids": sorted(observed, key=int),
        "native_relation_mapping": {"Is a": "is_a; concept_id_2 -> concept_id_1"},
        "boundaries": {
            b: {
                "execution_status": "produced",
                "kind": "pyhealth",
                "independent": True,
                "common_stage_inputs": [],
                "producer": producer[b],
                "source_sha256": digest(Path(__file__)),
            }
            for b in BOUNDARIES
        },
    }
    if checkout_identity(library["checkout"], library["revision"], "pyhealth") != {
        k: v for k, v in source.items() if k not in ("imported_module", "runtime")
    }:
        raise ValueError("PyHealth source changed during execution")
    return write_bundle(output, manifest, artifacts)


def policy_experiment(config):
    """Named PyHealth-only discriminator; never counted as KEEP parity."""
    from pyhealth.medcode import OMOPVocabulary
    from pyhealth.tasks import build_keep_omop_ancestor_rollup

    vocabulary = OMOPVocabulary(config["inputs"]["directory"])
    results = {}
    for name, policy, paths in (
        ("baseline", "all_retained", "closure"),
        ("first_retained", "first_retained", "closure"),
        ("direct_only", "all_retained", "direct"),
    ):
        processor = build_keep_omop_ancestor_rollup(
            vocabulary,
            max_depth=5,
            include_root=False,
            target_policy=policy,
            path_source=paths,
            on_unmapped="empty",
        )
        results[name] = {
            r.source: list(r.targets) for r in processor.rollup_codes(["600", "800"])
        }
    return results
