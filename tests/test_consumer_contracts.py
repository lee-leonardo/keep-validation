"""Graph/matrix consumer oracles and independent sentinel regression."""

import copy
import json
import math
import tempfile
import unittest
from pathlib import Path

from test_comparison import contract_fixture

from keep_comparison import BOUNDARIES
from keep_comparison.bundle import read_bundle
from keep_comparison.compare import assert_required, canonical, compare_bundles
from keep_comparison.consumer import (
    baseline_oracle,
    equivalent,
    graph_metrics,
    nonzero_tuples,
)
from keep_comparison.fixture import ROOT, add_vocabulary_sentinel, generate
from keep_comparison.notebook_workflow import write_local_config
from keep_comparison.runner import load_config, run

PROJECT = Path(__file__).resolve().parents[1]


class ConsumerContractTest(unittest.TestCase):
    def test_missing_similarity_and_zero_denominator(self):
        bundle = contract_fixture("keep")
        metrics = graph_metrics(bundle)
        self.assertNotIn("20:100", metrics["similarities"])
        self.assertEqual(metrics["subsumer_counts"]["100"], 2)
        self.assertAlmostEqual(metrics["ic"]["100"], math.log(2))
        self.assertEqual(metrics["ancestors"]["300"], ["100", "300"])
        a = bundle["artifacts"]
        a["concepts.tsv"] = [{"concept_id": ROOT}]
        a["edges.tsv"] = []
        metrics = graph_metrics(bundle)
        self.assertEqual(metrics["similarities"][f"{ROOT}:{ROOT}"], (0.0, 0.0))

    def test_float_tolerance_keeps_exact_integer_identity_and_missing_coverage(self):
        self.assertTrue(equivalent({"ic": 1.0}, {"ic": 1.0 + 5e-13}))
        self.assertFalse(equivalent({"ic": 1.0}, {"ic": 1.0 + 5e-10}))
        self.assertFalse(equivalent([1], [1.0]))
        self.assertFalse(equivalent({}, {"missing": 0.0}))
        self.assertEqual(nonzero_tuples([("1", "2", 1)])[0][3], 0.0)
        self.assertEqual(nonzero_tuples([("1", "2", 50)])[0][4], 1.0)

    def test_root_axis_target_presence_and_corrupt_matrix_rejected(self):
        mutations = [
            ("counts", lambda b: b["manifest"]["row_concept_ids"].append(ROOT)),
            ("counts", lambda b: b["manifest"]["column_concept_ids"].pop()),
            (
                "counts",
                lambda b: b["artifacts"]["patient_presence.jsonl"][0][
                    "concept_ids"
                ].append(ROOT),
            ),
            (
                "rollup",
                lambda b: b["artifacts"]["rollup.tsv"][0].update(target_id=ROOT),
            ),
            ("counts", lambda b: b["artifacts"]["counts.tsv"][0].update(count="1")),
            ("counts", lambda b: b["artifacts"]["counts.tsv"].pop()),
            (
                "counts",
                lambda b: b["artifacts"]["patient_presence.jsonl"][0].update(
                    concept_ids=[]
                ),
            ),
        ]
        for boundary, mutate in mutations:
            with self.subTest(boundary=boundary):
                b = contract_fixture("keep")
                mutate(b)
                with self.assertRaises(ValueError):
                    canonical(b, boundary)

    def test_old_profile_not_silently_relabelled(self):
        left, right = contract_fixture("keep"), contract_fixture("pyhealth")
        for b in (left, right):
            del b["manifest"]["settings"]["graph_include_root"]
        self.assertTrue(
            all(
                r["status"] == "incomparable"
                for r in compare_bundles(left, right).values()
            )
        )

    def test_reversed_graph_edge_changes_consumers_and_diagnostics_serialize(self):
        left, right = contract_fixture("keep"), contract_fixture("pyhealth")
        right["artifacts"]["edges.tsv"][0].update(parent_id="300", child_id="100")
        result = compare_bundles(left, right)
        self.assertEqual(result["graphs"]["status"], "different")
        json.dumps(result)

    def test_consumer_failure_prevents_required_success(self):
        summary = {
            "boundaries": {b: {"status": "equal"} for b in BOUNDARIES},
            "consumers": {"keep": {"status": "error"}},
        }
        with self.assertRaises(AssertionError):
            assert_required(summary)


class IndependentBaselineTest(unittest.TestCase):
    def test_both_producers_match_oracle_and_sentinel_does_not_change_outputs(self):
        with tempfile.TemporaryDirectory(
            dir=PROJECT, prefix=".synthetic-consumers-"
        ) as temp:
            directory = Path(temp)
            base = load_config(PROJECT / "comparison.example.toml")
            bundles = {}
            for name in ("original", "sentinel"):
                inputs = generate(directory / name)
                if name == "sentinel":
                    add_vocabulary_sentinel(inputs)
                config = directory / f"{name}.local.toml"
                write_local_config(config, base, inputs)
                summary = run(config, directory / f"{name}-run")
                assert_required(summary)
                self.assertEqual(
                    {s["status"] for s in summary["consumers"].values()}, {"passed"}
                )
                bundles[name] = {
                    side: read_bundle(directory / f"{name}-run" / side)
                    for side in ("keep", "pyhealth")
                }
            for side in ("keep", "pyhealth"):
                original, sentinel = (
                    bundles["original"][side],
                    bundles["sentinel"][side],
                )
                for boundary in BOUNDARIES:
                    self.assertTrue(
                        equivalent(
                            canonical(original, boundary), canonical(sentinel, boundary)
                        )
                    )
                baseline_oracle(original)
                for prefix in ("", "uncut_"):
                    for mode in ("missing", "reversed"):
                        changed = copy.deepcopy(original)
                        edges = changed["artifacts"][prefix + "edges.tsv"]
                        if mode == "missing":
                            edges.pop()
                        else:
                            edge = edges[0]
                            edge["parent_id"], edge["child_id"] = (
                                edge["child_id"],
                                edge["parent_id"],
                            )
                        with self.assertRaises(ValueError):
                            baseline_oracle(changed)
