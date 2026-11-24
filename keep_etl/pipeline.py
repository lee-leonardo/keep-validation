from collections import Counter
from functools import partial
from itertools import combinations_with_replacement
from traceback import walk_tb

from .events import load_patients, resolve_event
from .vocabulary import load_keep_rollup, load_pyhealth

KEEP_PROFILE = {
    "max_depth": 5,
    "include_root": False,
    "target_policy": "all_retained",
    "path_source": "closure",
    "on_unmapped": "empty",
}
# Verbatim PyHealth error texts that carry no private values. The exact-match
# coupling is deliberate: unknown messages are sanitized if PyHealth changes.
# The ETL entry point itself does not enforce the comparison's source pins.
SAFE_MIMIC_TASK_ERRORS = {
    "MIMIC contains conflicting admission timestamps",
    "MIMIC diagnosis is missing its occurrence identity",
    "MIMIC contains conflicting copies of a diagnosis",
}


def aggregate(patients, rollup, icd_mapper, concept_ids):
    """Count patient pairs in the supplied retained-vocabulary order."""
    concept_ids = tuple(concept_ids)
    if len(concept_ids) != len(set(concept_ids)):
        raise ValueError("Matrix axes cannot contain duplicate concepts")
    indices = {code: index for index, code in enumerate(concept_ids)}
    pairs = Counter()
    unmapped = Counter()
    mapping_failures = Counter()
    counts = dict.fromkeys((
        "patients_processed", "patients_with_present_targets", "unique_diagnoses",
        "mapped_diagnoses", "diagnoses_with_identity", "diagnoses_with_ancestor_rollup",
    ), 0)

    for diagnoses in patients.values():
        counts["patients_processed"] += 1
        occurrences = Counter()
        for diagnosis in diagnoses.values():
            counts["unique_diagnoses"] += 1
            codes, failure = resolve_event(diagnosis, icd_mapper)
            if failure:
                unmapped[failure] += 1
                continue
            targets = set()
            had_identity = had_ancestor = False
            for mapping in rollup.rollup_codes(codes):
                if mapping.targets:
                    targets.update(mapping.targets)
                    had_identity |= mapping.reason == "retained"
                    had_ancestor |= mapping.reason == "rolled_up"
                else:
                    mapping_failures[mapping.reason] += 1
            if targets:
                if not targets.issubset(indices):
                    raise ValueError("A PyHealth roll-up target is missing from the matrix axes")
                occurrences.update(targets)
                counts["mapped_diagnoses"] += 1
                counts["diagnoses_with_identity"] += int(had_identity)
                counts["diagnoses_with_ancestor_rollup"] += int(had_ancestor)
            else:
                unmapped["empty_rollup"] += 1

        present = sorted(indices[code] for code, count in occurrences.items() if count >= 2)
        counts["patients_with_present_targets"] += bool(present)
        pairs.update(combinations_with_replacement(present, 2))

    entries = []
    for (row, column), count in pairs.items():
        entries.append((row, column, count))
        if row != column:
            entries.append((column, row, count))
    counts["unmapped_diagnoses_by_reason"] = dict(unmapped)
    counts["rollup_failures_by_source_reason"] = dict(mapping_failures)
    return {
        "concept_ids": concept_ids,
        "shape": [len(concept_ids), len(concept_ids)],
        "entries": sorted(entries),
        "counts": counts,
    }


def run(paths, vocabulary_release, event_delimiter, profile):
    """Run the diagnosis-only OMOP path and count patient pairs."""
    rollup, mapper, concept_ids, graph_ids = load_pyhealth(paths["athena_directory"], profile)
    try:
        # The vocabulary load proved PyHealth is present; this pin adds the
        # processor exception that reports aggregate unmapped-code failures.
        from pyhealth.processors import UnmappedCodeError
    except ImportError:
        raise ValueError(
            "The selected PyHealth checkout does not provide the KEEP roll-up API"
        ) from None

    patients = load_patients(paths["condition_occurrence"], event_delimiter)
    try:
        matrix = aggregate(patients, rollup, mapper, concept_ids)
    except UnmappedCodeError as error:
        raise ValueError(f"Roll-up failed ({error.reason})") from None
    return {
        "schema_version": 2,
        **_report_metadata(rollup, graph_ids, vocabulary_release, profile),
        **matrix,
    }


def run_mimic(mimic_root, athena_directory, *, version, vocabulary_release, cache_dir, num_workers=1):
    """Run the PyHealth KEEP task and produce a sparse patient-count report."""
    vocabulary, rollup, concept_ids, graph_ids = load_keep_rollup(
        athena_directory, KEEP_PROFILE
    )
    try:
        # The vocabulary load proved PyHealth is present; these pins add the
        # MIMIC task itself and its CPU sparse counter.
        from pyhealth.graph.cooccurrence import build_cooccurrence
        from pyhealth.tasks import KeepConditionHistoryTask

        from .mimic import load_mimic_dataset
    except ImportError:
        raise ValueError(
            "The selected PyHealth checkout does not provide the KEEP task APIs"
        ) from None

    stage = "initializing the Athena ICD mapper"
    try:
        task = KeepConditionHistoryTask(
            mimic_version=version, vocabulary=vocabulary, vocabulary_release=vocabulary_release
        )
        stage = "opening the MIMIC reader"
        dataset = load_mimic_dataset(
            mimic_root, version=version, cache_dir=cache_dir, num_workers=num_workers
        )
        stage = "building MIMIC patient histories"
        histories = dataset.set_task(task)
        stage = "counting MIMIC co-occurrences"
        result = task.build_cooccurrence(
            histories,
            rollup=rollup,
            concept_ids=concept_ids,
            matrix_builder=partial(build_cooccurrence, device="cpu"),
        )
    except FileNotFoundError:
        raise ValueError(f"Missing file while {stage}. Check the input and cache directories.") from None
    except Exception as error:  # noqa: BLE001 - Unexpected errors can contain private values.
        detail = str(error)
        if not isinstance(error, ValueError) or detail not in SAFE_MIMIC_TASK_ERRORS:
            *_, (frame, line) = walk_tb(error.__traceback__)
            module = frame.f_globals.get("__name__", "unknown module")
            detail = f"{type(error).__name__} in {module}.{frame.f_code.co_name} (line {line})"
        raise ValueError(f"PyHealth failed while {stage}. {detail}") from None
    matrix = result.matrix.coalesce()
    rows, columns = matrix.indices().tolist()
    return {
        "schema_version": 3,
        "mimic_version": version,
        **_report_metadata(rollup, graph_ids, vocabulary_release, KEEP_PROFILE),
        "concept_ids": result.concept_ids,
        "shape": list(matrix.shape),
        "entries": list(zip(rows, columns, matrix.values().tolist(), strict=True)),
        "counts": {
            "patients_processed": result.patients_processed,
            "patients_with_present_targets": result.patients_with_present_targets,
            "unique_diagnoses": result.unique_diagnosis_events,
            "mapped_diagnoses": result.mapped_events,
            "unmapped_diagnoses_by_reason": dict(result.unmapped_events),
        },
    }


def _report_metadata(rollup, graph_ids, vocabulary_release, profile):
    provenance = rollup.provenance
    return {
        "vocabulary_release": vocabulary_release,
        "rollup": {"root": provenance["root"], **profile},
        "hierarchy": {
            "subtree_concepts": rollup.knowledge_graph.num_entities,
            "retained_concepts": len(graph_ids),
            "direct_edges": rollup.knowledge_graph.num_triples,
            "closure_only_edges_selected": int(provenance["closure_only_edge_count"]),
            "processor_fingerprint": rollup.fingerprint,
        },
        "graph_entity_ids": graph_ids,
    }
