"""Hand-derived ontology witnesses and audit failure controls; no EHR inputs."""

import copy
import json
import tempfile
import unittest
from pathlib import Path

from pyhealth.medcode import OMOPVocabulary
from pyhealth.tasks import build_keep_omop_ancestor_rollup

from keep_comparison.fixture import generate
from keep_comparison.ontology_audit import (
    ARMS,
    contrast,
    evaluate,
    make_processor,
    prepare,
)
from pyhealth_comparison._audit import differences, snapshot, topology

PROJECT = Path(__file__).resolve().parents[1]


class OntologyAuditTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(
            dir=PROJECT, prefix=".synthetic-ontology-"
        )
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.inputs = generate(self.root / "athena")
        # A deep orphan through an excluded Drug parent. Two equally near
        # kept ancestors force the reader's numeric-ID tie break (300 < 700).
        with (self.inputs / "CONCEPT_RELATIONSHIP.csv").open("a") as stream:
            stream.write("900\t902\tIs a\t\n902\t300\tIs a\t\n")
        with (self.inputs / "CONCEPT_ANCESTOR.csv").open("a") as stream:
            for ancestor, distance in (
                ("100", 4),
                ("200", 3),
                ("300", 2),
                ("400", 4),
                ("500", 3),
                ("700", 2),
            ):
                stream.write(f"{ancestor}\t900\t{distance}\t{distance}\n")
        self.vocabulary = OMOPVocabulary(self.inputs)
        self.data = prepare(self.vocabulary)

    def processor(self, arm, policy="all_retained", max_depth=5, include_root=False):
        return make_processor(self.data, arm, policy, max_depth, include_root)

    def test_closure_and_rescue_have_distinct_witnesses(self):
        actual = {
            arm: {
                r.source: r
                for r in self.processor(arm).rollup_codes(["20", "600", "800", "900"])
            }
            for arm in ARMS
        }
        for arm in ARMS:
            self.assertEqual(actual[arm]["20"].targets, ("20",))
            self.assertEqual(
                set(actual[arm]["600"].targets),
                {"100", "200", "300", "400", "500", "700"},
            )
        self.assertEqual(actual["A_direct"]["800"].targets, ())
        self.assertEqual(set(actual["B_closure"]["800"].targets), {"100", "200", "300"})
        self.assertEqual(actual["B_closure"]["900"].reason, "no_target")
        self.assertEqual(set(actual["C_rescue"]["900"].targets), {"100", "200", "300"})
        self.assertIn(("300", "900"), self.data["rescue"])
        self.assertNotIn(("700", "900"), self.data["rescue"])
        first = self.processor("B_closure", "first_retained")
        self.assertEqual(set(first.rollup_codes(["600"])[0].targets), {"300", "700"})

    def test_unmodified_arms_match_actual_factory(self):
        for depth in (0, 5):
            for include_root in (False, True):
                for policy in ("all_retained", "first_retained"):
                    for arm, paths in (
                        ("A_direct", "direct"),
                        ("B_closure", "closure"),
                    ):
                        with self.subTest(
                            depth=depth, root=include_root, policy=policy, paths=paths
                        ):
                            actual = build_keep_omop_ancestor_rollup(
                                self.vocabulary,
                                max_depth=depth,
                                include_root=include_root,
                                target_policy=policy,
                                path_source=paths,
                                on_unmapped="empty",
                            )
                            self.assertEqual(
                                snapshot(actual),
                                snapshot(
                                    self.processor(arm, policy, depth, include_root)
                                ),
                            )

    def test_changes_do_not_hide_values_or_source_coverage(self):
        before = snapshot(self.processor("B_closure"))
        for field in ("root_depths", "direct_edges", "retained", "results"):
            with self.subTest(field=field):
                after = copy.deepcopy(before)
                if field == "root_depths":
                    after[field]["600"] += 1
                elif field == "direct_edges" or field == "retained":
                    after[field] = after[field][1:]
                else:
                    after[field]["600"]["targets"] = ["20"]
                summary, _ = differences(before, after)
                self.assertFalse(summary["equal"])
                self.assertIn(field, summary["changed_fields"])
        after = copy.deepcopy(before)
        del after["results"]["600"]
        summary, rows = differences(before, after)
        self.assertFalse(summary["equal"])
        self.assertIsNone(rows[0]["after"])

    def test_parentless_and_unreachable_are_not_conflated(self):
        result = topology({"R", "A", "B", "C"}, {("R", "A"), ("B", "C")}, "R")
        self.assertEqual(result["parentless_nonroot"], ["B"])
        self.assertEqual(result["unreachable_from_root"], ["B", "C"])

    def test_mismatched_policy_universe_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "source universes"):
            contrast({"1": {}}, {})

    def test_input_row_order_does_not_change_rescue_or_targets(self):
        expected = snapshot(self.processor("D_closure_rescue"))
        for name in ("CONCEPT.csv", "CONCEPT_RELATIONSHIP.csv", "CONCEPT_ANCESTOR.csv"):
            path = self.inputs / name
            header, *rows = path.read_text().splitlines()
            path.write_text("\n".join([header, *reversed(rows)]) + "\n")
        reordered = prepare(OMOPVocabulary(self.inputs))
        self.assertEqual(reordered["rescue"], self.data["rescue"])
        self.assertEqual(
            snapshot(
                make_processor(reordered, "D_closure_rescue", "all_retained", 5, False)
            ),
            expected,
        )

    def test_artifacts_explain_filtered_parents_and_closure_lookup(self):
        output = self.root / "result"
        output.mkdir()
        report = evaluate(self.vocabulary, output, examples=3)
        self.assertTrue(report["complete"])
        examples = json.loads((output / "examples.json").read_text())
        orphan = next(
            r
            for r in examples
            if r["source"] == "900" and r["contrast"] == "A_direct-to-C_rescue"
        )
        parent = orphan["evidence"]["raw_parents"][0]
        self.assertEqual(parent["parent_metadata"]["domain_id"], "Drug")
        self.assertFalse(parent["parent_in_traversal_universe"])
        self.assertIn(["300", "900"], orphan["after_successful_path_edges"])
        rows = [
            json.loads(line)
            for line in (output / "full-closure-lookup-differences.jsonl")
            .read_text()
            .splitlines()
        ]
        gap = next(r for r in rows if r["source"] == "900")
        self.assertEqual(gap["traversal_targets"], [])
        self.assertIn("700", gap["full_closure_targets"])


if __name__ == "__main__":
    unittest.main()
