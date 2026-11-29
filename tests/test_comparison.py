"""Comparator negative controls use contract fixtures, never claimed KEEP runs."""

import copy
import json
import tempfile
import unittest
from pathlib import Path

from keep_comparison import BOUNDARIES
from keep_comparison.bundle import TABLES, read_bundle, write_bundle
from keep_comparison.compare import (
    aligned_dense,
    assert_required,
    canonical,
    compare_bundles,
)
from keep_comparison.fixture import SETTINGS, generate

PROJECT = Path(__file__).resolve().parents[1]


def contract_fixture(side):
    """Small hand-derived B,Z,A counter fixture with explicit test lineage."""
    artifacts = {name: [] for name in TABLES}
    nodes = [
        {"row_id": str(i), "concept_id": c, "label": c, "root_depth": "5"}
        for i, c in enumerate(["100", "20", "300"])
    ]
    nodes.append(
        {"row_id": "3", "concept_id": "4274025", "label": "Root", "root_depth": "0"}
    )
    artifacts["concepts.tsv"] = nodes
    artifacts["uncut_concepts.tsv"] = copy.deepcopy(nodes)
    artifacts["edges.tsv"] = [
        {"parent_id": "100", "child_id": "300", "relation": "is_a"}
    ]
    artifacts["uncut_edges.tsv"] = copy.deepcopy(artifacts["edges.tsv"])
    artifacts["rollup.tsv"] = [
        {"source_id": c, "target_id": c} for c in ["100", "20", "300"]
    ]
    artifacts["rollup_status.tsv"] = [
        {"source_id": c, "root_depth": "5", "reason": "retained"}
        for c in ["100", "20", "300"]
    ]
    artifacts["histories.jsonl"] = [
        {
            "patient_id": "p1",
            "diagnosis_id": "d1",
            "visit_id": None,
            "event_time": None,
            "source_value": "ICD9CM:0012",
            "source_concept_id": None,
            "mapped_concepts": ["100", "300"],
            "unmapped_reason": None,
        }
    ]
    artifacts["patient_presence.jsonl"] = [
        {"patient_id": p, "concept_ids": ["100", "300"] if p in ("p1", "p2") else []}
        for p in ("p1", "p2", "p3", "empty")
    ]
    artifacts["counts.tsv"] = [
        {"row": str(i), "column": str(j), "count": "2"} for i in (0, 2) for j in (0, 2)
    ]
    return {
        "manifest": {
            "synthetic": True,
            "patient_ids": ["p1", "p2", "p3", "empty"],
            "duplicate_rows_collapsed": 1,
            "row_concept_ids": ["100", "20", "300"],
            "column_concept_ids": ["100", "20", "300"],
            "shape": [3, 3],
            "source_ids": ["100", "20", "300"],
            "observed_source_ids": ["100", "300"],
            "settings": dict(SETTINGS),
            "inputs": {"test_fixture": "synthetic-only"},
            "boundaries": {
                b: {
                    "execution_status": "produced",
                    "kind": "keep_reconstruction" if side == "keep" else "pyhealth",
                    "independent": True,
                    "common_stage_inputs": [],
                }
                for b in BOUNDARIES
            },
        },
        "artifacts": artifacts,
    }


class ComparisonTest(unittest.TestCase):
    def setUp(self):
        self.keep, self.pyhealth = (
            contract_fixture("keep"),
            contract_fixture("pyhealth"),
        )

    def compare(self):
        return compare_bundles(self.keep, self.pyhealth)

    def test_exact_full_axis_and_independent_row_column_permutations(self):
        self.assertTrue(all(r["status"] == "equal" for r in self.compare().values()))
        self.assertEqual(
            aligned_dense(self.keep, ["100", "20", "300"]),
            [[2, 0, 2], [0, 0, 0], [2, 0, 2]],
        )
        m = self.pyhealth["manifest"]
        m["row_concept_ids"] = ["20", "300", "100"]
        m["column_concept_ids"] = ["300", "100", "20"]
        self.pyhealth["artifacts"]["counts.tsv"] = [
            {"row": str(i), "column": str(j), "count": "2"}
            for i in (1, 2)
            for j in (0, 1)
        ]
        self.assertEqual(self.compare()["counts"]["status"], "equal")

    def test_changed_history_edge_target_count_and_incorrect_association(self):
        mutations = [
            ("histories", lambda a: a["histories.jsonl"][0].update(visit_id="changed")),
            ("graphs", lambda a: a["edges.tsv"].clear()),
            ("rollup", lambda a: a["rollup.tsv"][0].update(target_id="300")),
            ("counts", lambda a: a["counts.tsv"][0].update(count="1")),
            ("counts", lambda a: a["counts.tsv"][0].update(row="1")),
        ]
        for boundary, mutate in mutations:
            with self.subTest(boundary=boundary):
                self.pyhealth = contract_fixture("pyhealth")
                mutate(self.pyhealth["artifacts"])
                result = self.compare()
                self.assertIn(result[boundary]["status"], ("different", "error"))
                with self.assertRaises(AssertionError):
                    assert_required({"boundaries": result})

    def test_missing_concept_and_duplicate_axes_are_errors(self):
        self.pyhealth["manifest"]["row_concept_ids"] = ["100", "300"]
        self.assertEqual(self.compare()["counts"]["status"], "error")
        self.pyhealth["manifest"]["row_concept_ids"] = ["100", "100", "300"]
        self.assertEqual(self.compare()["counts"]["status"], "error")

    def test_missing_reference_unknown_settings_and_shared_lineage_fail(self):
        self.assertTrue(
            all(
                r["status"] == "missing_reference"
                for r in compare_bundles(None, self.pyhealth).values()
            )
        )
        self.keep["manifest"].pop("settings")
        self.assertTrue(
            all(r["status"] == "incomparable" for r in self.compare().values())
        )
        self.keep = contract_fixture("keep")
        self.keep["manifest"]["boundaries"]["counts"]["common_stage_inputs"] = [
            "pyhealth_histories"
        ]
        self.assertEqual(self.compare()["counts"]["status"], "incomparable")
        self.keep["manifest"]["boundaries"]["rollup"]["kind"] = "pyhealth"
        self.assertEqual(self.compare()["rollup"]["status"], "incomparable")

    def test_duplicate_histories_sparse_coordinates_and_noninteger_counts_rejected(
        self,
    ):
        for boundary, artifact in [
            ("histories", "histories.jsonl"),
            ("counts", "counts.tsv"),
        ]:
            candidate = copy.deepcopy(self.keep)
            candidate["artifacts"][artifact].append(candidate["artifacts"][artifact][0])
            with self.assertRaises(ValueError):
                canonical(candidate, boundary)
        self.keep["artifacts"]["counts.tsv"][0]["count"] = "2.5"
        with self.assertRaises(ValueError):
            canonical(self.keep, "counts")

    def test_bundle_checksum_and_no_overwrite(self):
        with tempfile.TemporaryDirectory(
            dir=PROJECT, prefix=".synthetic-contract-"
        ) as temp:
            directory = Path(temp) / "bundle"
            write_bundle(directory, self.keep["manifest"], self.keep["artifacts"])
            read_bundle(directory)
            with self.assertRaises(FileExistsError):
                write_bundle(directory, {}, {})
            with (directory / "counts.tsv").open("a") as stream:
                stream.write("0\t0\t999\n")
            with self.assertRaisesRegex(ValueError, "checksum"):
                read_bundle(directory)

    def test_fixture_is_deterministic_and_does_not_call_either_runtime(self):
        with tempfile.TemporaryDirectory(
            dir=PROJECT, prefix=".synthetic-generation-"
        ) as temp:
            first, second = (
                generate(Path(temp) / "first"),
                generate(Path(temp) / "second"),
            )
            self.assertEqual(
                {p.name: p.read_bytes() for p in first.iterdir()},
                {p.name: p.read_bytes() for p in second.iterdir()},
            )


class PyHealthComparisonTest(unittest.TestCase):
    def test_fractional_time_and_conflicting_original_copies_fail(self):
        import csv

        from keep_comparison.bundle import digest
        from keep_comparison.fixture import INPUT_FILES
        from keep_comparison.pyhealth_adapter import build
        from keep_comparison.runner import load_config

        for mode in ("fractional", "conflicting_original"):
            with (
                self.subTest(mode=mode),
                tempfile.TemporaryDirectory(
                    dir=PROJECT, prefix=".synthetic-invalid-"
                ) as temp,
            ):
                config = load_config(PROJECT / "comparison.example.toml")
                fixture = generate(Path(temp) / "input")
                path = fixture / "condition_occurrence.csv"
                with path.open() as stream:
                    reader = csv.DictReader(stream)
                    fields, rows = reader.fieldnames, list(reader)
                if mode == "fractional":
                    rows[0]["condition_start_datetime"] = "2020-01-01 13:14:15.123456"
                    message = "whole-second"
                else:
                    changed = dict(rows[0], condition_start_date="2019-12-31")
                    rows.append(changed)
                    message = "Conflicting original"
                with path.open("w", newline="") as stream:
                    writer = csv.DictWriter(stream, fieldnames=fields)
                    writer.writeheader()
                    writer.writerows(rows)
                config["inputs"]["directory"] = fixture
                config["input_digests"] = {
                    name: digest(fixture / name) for name in INPUT_FILES
                }
                with self.assertRaisesRegex(ValueError, message):
                    build(config, Path(temp) / "bundle")

    def test_real_adapter_matches_hand_derived_oracle_and_policy_discriminators(self):
        from keep_comparison.bundle import digest
        from keep_comparison.fixture import INPUT_FILES
        from keep_comparison.pyhealth_adapter import build, policy_experiment
        from keep_comparison.runner import load_config

        with tempfile.TemporaryDirectory(
            dir=PROJECT, prefix=".synthetic-pyhealth-"
        ) as temp:
            config = load_config(PROJECT / "comparison.example.toml")
            fixture = generate(Path(temp) / "input")
            config["inputs"]["directory"] = fixture
            config["input_digests"] = {
                name: digest(fixture / name) for name in INPUT_FILES
            }
            build(config, Path(temp) / "bundle")
            bundle = read_bundle(Path(temp) / "bundle")
            expected = json.loads((fixture / "expected.json").read_text())
            self.assertEqual(
                set(bundle["manifest"]["row_concept_ids"]),
                set(expected["retained_ids"]),
            )
            self.assertEqual(bundle["manifest"]["duplicate_rows_collapsed"], 1)
            counts = canonical(bundle, "counts")
            self.assertEqual(
                counts["entries"], sorted(tuple(r) for r in expected["counts"])
            )
            self.assertEqual(dict(counts["presence"]), expected["patient_presence"])
            policies = policy_experiment(config)
            for key, oracle in [
                ("baseline", "x_all_retained"),
                ("first_retained", "x_first_retained"),
            ]:
                self.assertEqual(set(policies[key]["600"]), set(expected[oracle]))
            self.assertEqual(policies["direct_only"]["800"], expected["direct_800"])
            self.assertEqual(
                set(policies["baseline"]["800"]), set(expected["closure_800"])
            )
            histories = bundle["artifacts"]["histories.jsonl"]
            lookup = {(r["patient_id"], r["diagnosis_id"]): r for r in histories}
            self.assertEqual(
                lookup["p1", "d1"]["event_time"], "2020-01-01T13:14:15.000000"
            )
            self.assertEqual(
                lookup["p1", "d2"]["event_time"], "2020-01-02T00:00:00.000000"
            )
            self.assertIsNone(lookup["p2", "d2"]["event_time"])
            self.assertEqual(lookup["p2", "d1"]["mapped_concepts"], ["600"])
