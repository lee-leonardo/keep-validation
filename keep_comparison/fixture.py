"""Public generated inputs. Expected outputs are hand-derived, never imported."""

import csv
from pathlib import Path

from .bundle import write_json

VERSION = "comparison-synthetic-v1"
ROOT = "4274025"
INPUT_FILES = (
    "person.csv",
    "visit_occurrence.csv",
    "death.csv",
    "condition_occurrence.csv",
    "CONCEPT.csv",
    "CONCEPT_RELATIONSHIP.csv",
    "CONCEPT_ANCESTOR.csv",
    "VOCABULARY.csv",
)
SETTINGS = {
    "root": ROOT,
    "max_depth": 5,
    "depth_measure": "min",
    "target_policy": "all_retained",
    "path_source": "closure",
    "include_root": False,
    "graph_include_root": True,
    "orphan_rescue": False,
    "concept_filter": "active_standard_snomed_condition",
    "edge_direction": "parent_to_child",
    "relation": "is_a",
    "include_isolates": True,
    "source_precedence": "nonzero_canonical_then_icd",
    "icd_normalization": "strip_dots_uppercase",
    "duplicate_policy": "collapse_identical_reject_conflicting",
    "missing_time": "null",
    "event_time": "datetime_then_date",
    "timestamp_precision": "microseconds",
    "patient_universe": "person_table",
    "observation_window": "complete",
    "presence_threshold": 2,
    "threshold_stage": "post_rollup",
    "count_unit": "patient",
    "diagonal": "patient_prevalence",
    "count_one": "keep",
}


def table(path, fields, rows, delimiter=","):
    with Path(path).open("w", newline="") as stream:
        writer = csv.writer(stream, delimiter=delimiter)
        writer.writerow(fields)
        writer.writerows(rows)


def generate(directory):
    directory = Path(directory)
    directory.mkdir(parents=True, mode=0o700)
    nodes = [
        ROOT,
        "100",
        "200",
        "300",
        "400",
        "500",
        "700",
        "600",
        "20",
        "1100",
        "800",
        "900",
        "901",
    ]
    concept_rows = [
        (c, f"Synthetic {c}", "Condition", "SNOMED", "Clinical Finding", "S", c, "")
        for c in nodes
    ]
    concept_rows += [
        ("902", "Outside domain", "Drug", "SNOMED", "Drug", "S", "902", ""),
        ("903", "Invalid", "Condition", "SNOMED", "Clinical Finding", "S", "903", "D"),
        (
            "11",
            "ICD9 leading zeros",
            "Condition",
            "ICD9CM",
            "Diagnosis",
            "",
            "001.2",
            "",
        ),
        ("12", "ICD10", "Condition", "ICD10CM", "Diagnosis", "", "B12.3", ""),
    ]
    table(
        directory / "CONCEPT.csv",
        (
            "concept_id",
            "concept_name",
            "domain_id",
            "vocabulary_id",
            "concept_class_id",
            "standard_concept",
            "concept_code",
            "invalid_reason",
        ),
        concept_rows,
        "\t",
    )
    # Two three-target branches meet at depth-six X=600. Closure depths
    # deliberately differ from distances in the filtered direct graph.
    direct = [
        (ROOT, "100"),
        ("100", "200"),
        ("200", "300"),
        ("300", "600"),
        (ROOT, "400"),
        ("400", "500"),
        ("500", "700"),
        ("700", "600"),
    ]
    relationships = [(child, parent, "Is a", "") for parent, child in direct]
    relationships += [
        ("800", "300", "Is a", "D"),
        ("11", "600", "Maps to", ""),
        ("11", "800", "Maps to", ""),
        ("12", "600", "Maps to", ""),
    ]
    table(
        directory / "CONCEPT_RELATIONSHIP.csv",
        (
            "concept_id_1",
            "concept_id_2",
            "relationship_id",
            "invalid_reason",
        ),
        relationships,
        "\t",
    )
    depth = {
        ROOT: 0,
        "100": 3,
        "200": 4,
        "300": 5,
        "400": 3,
        "500": 4,
        "700": 5,
        "600": 6,
        "20": 4,
        "1100": 4,
        "800": 6,
        "900": 6,
    }
    closure = [(ROOT, c, d, d) for c, d in depth.items()]
    closure += [(c, c, 0, 0) for c in nodes if c != ROOT]
    closure += [(p, c, 1, 1) for p, c in direct if p != ROOT]
    closure += [("300", "800", 1, 1)]
    table(
        directory / "CONCEPT_ANCESTOR.csv",
        (
            "ancestor_concept_id",
            "descendant_concept_id",
            "min_levels_of_separation",
            "max_levels_of_separation",
        ),
        closure,
        "\t",
    )
    table(
        directory / "VOCABULARY.csv",
        (
            "vocabulary_id",
            "vocabulary_name",
            "vocabulary_reference",
            "vocabulary_version",
            "vocabulary_concept_id",
        ),
        [
            ("SNOMED", "Generated synthetic vocabulary", "generated", VERSION, 0),
        ],
        "\t",
    )
    table(
        directory / "person.csv",
        ("person_id", "year_of_birth", "month_of_birth", "day_of_birth"),
        [(p, 1980, 1, 1) for p in ("p1", "p2", "p3", "empty", "p5", "p6")],
    )
    table(
        directory / "visit_occurrence.csv",
        (
            "visit_occurrence_id",
            "person_id",
            "visit_start_datetime",
            "visit_end_datetime",
        ),
        [
            ("v1", "p1", "2020-01-01 00:00:00", "2020-01-04 00:00:00"),
        ],
    )
    table(directory / "death.csv", ("person_id", "death_datetime"), [])
    first = ("p1", "d1", 0, "ICD9CM:0012", "v1", "2020-01-01", "2020-01-01 13:14:15")
    duplicate = ("p3", "d1", 0, "ICD9CM:001.2", "", "2020-01-01", "")
    events = [
        first,
        ("p1", "d2", 0, "ICD10CM:B123", "v1", "2020-01-02", ""),
        ("p2", "d1", 600, "ICD10CM:BAD", "", "2020-01-01", ""),
        ("p2", "d2", 600, "", "", "", ""),
        duplicate,
        duplicate,
        ("p5", "d1", 800, "", "", "2020-01-01", ""),
        ("p5", "d2", 800, "", "", "2020-01-01", ""),
        ("p6", "d1", 1100, "", "", "2020-01-01", ""),
        ("p6", "d2", 1100, "", "", "2020-01-01", ""),
    ]
    events += [
        ("p5", f"u{i}", code, source, "", "2020-01-01", "")
        for i, (code, source) in enumerate(
            [
                (0, ""),
                (0, "unsupported"),
                (0, "ICD10CM:BAD"),
                (900, ""),
                (901, ""),
                (902, ""),
                (903, ""),
                (999, "ICD9CM:0012"),
            ]
        )
    ]
    table(
        directory / "condition_occurrence.csv",
        (
            "person_id",
            "condition_occurrence_id",
            "condition_concept_id",
            "condition_source_value",
            "visit_occurrence_id",
            "condition_start_date",
            "condition_start_datetime",
        ),
        events,
    )
    write_json(
        directory / "fixture.json", {"fixture_version": VERSION, "synthetic": True}
    )
    six = ["100", "200", "300", "400", "500", "700"]
    write_json(
        directory / "expected.json",
        {
            "description": "Hand-derived oracle, independent of either runtime",
            "retained_ids": ["20", *six, "1100"],
            "empty_patient": "empty",
            "duplicate_rows_collapsed": 1,
            "x_all_retained": six,
            "x_first_retained": ["300", "700"],
            "closure_800": ["100", "200", "300"],
            "direct_800": [],
            "patient_presence": {
                "p1": six,
                "p2": six,
                "p3": [],
                "empty": [],
                "p5": ["100", "200", "300"],
                "p6": ["1100"],
            },
            "counts": [
                [
                    r,
                    c,
                    2 + int(r in {"100", "200", "300"} and c in {"100", "200", "300"}),
                ]
                for r in six
                for c in six
            ]
            + [["1100", "1100", 1]],
        },
    )
    return directory


def add_vocabulary_sentinel(directory):
    """Vocabulary-only zero endpoints; deliberately no Maps to →0 probe."""
    directory = Path(directory)
    with (directory / "CONCEPT.csv").open("a") as stream:
        stream.write("0\tNo matching concept\tMetadata\tNone\tUndefined\t\t0\t\n")
    with (directory / "CONCEPT_RELATIONSHIP.csv").open("a") as stream:
        stream.write(f"0\t{ROOT}\tIs a\t\n100\t0\tIs a\t\n")
    with (directory / "CONCEPT_ANCESTOR.csv").open("a") as stream:
        stream.write(f"0\t0\t0\t0\n{ROOT}\t0\t1\t1\n0\t100\t1\t1\n")
