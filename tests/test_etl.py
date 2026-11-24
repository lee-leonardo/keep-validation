import csv
import json
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from pyhealth.graph import KnowledgeGraph
from pyhealth.processors import AncestorRollupProcessor, UnmappedCodeError

from keep_etl.events import load_patients
from keep_etl.pipeline import aggregate
from keep_etl.vocabulary import load_keep_rollup, load_pyhealth

ROOT = "4274025"
A, B, Z = "300", "100", "20"
PROJECT_ROOT = Path(__file__).resolve().parents[1]
EVENT_COLUMNS = (
    "person_id", "condition_occurrence_id", "condition_concept_id",
    "condition_source_value", "visit_occurrence_id", "condition_start_date",
)


class VocabularyFixture(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=PROJECT_ROOT, prefix=".synthetic-")
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        self.paths = {name: self.directory / f"{name.upper()}.csv" for name in (
            "concept", "concept_ancestor", "concept_relationship", "condition_occurrence",
        )}
        self.write("concept", (
            "concept_id", "domain_id", "vocabulary_id", "standard_concept",
            "invalid_reason", "concept_code", "concept_name", "concept_class_id",
        ), [
            (code, "Condition", "SNOMED", "S", "", code, f"Fixture {code}", "Clinical Finding")
            for code in (ROOT, A, B, Z, "600", "700", "800", "900", "901")
        ] + [
            ("902", "Drug", "SNOMED", "S", "", "902", "Outside domain", "Drug"),
            ("11", "Condition", "ICD9CM", "", "D", "001.2", "Deprecated ICD9", "Diagnosis"),
            ("12", "Condition", "ICD10CM", "", "", "B12.3", "Fixture ICD10", "Diagnosis"),
        ])
        self.write("concept_ancestor", (
            "ancestor_concept_id", "descendant_concept_id", "min_levels_of_separation",
            "max_levels_of_separation",
        ), [(*row, row[2] + int(row[1] == A and row[0] == ROOT)) for row in [
            (ROOT, ROOT, 0), (ROOT, A, 5), (ROOT, B, 5), (ROOT, Z, 4),
            (ROOT, "600", 6), (ROOT, "700", 7), (ROOT, "800", 6), (ROOT, "900", 6),
            (B, "600", 1), (A, "600", 1), ("600", "700", 1),
            (A, "700", 2), (B, "700", 2), (A, "800", 1), (A, "900", 3),
        ]])
        self.write("concept_relationship", (
            "concept_id_1", "concept_id_2", "relationship_id", "invalid_reason",
        ), [
            ("600", A, "Is a", ""), ("600", B, "Is a", ""),
            ("800", A, "Is a", "D"),
            ("11", "600", "Maps to", ""), ("11", "700", "Maps to", ""),
            ("12", "700", "Maps to", ""),
        ])

    def write(self, name, fields, rows, delimiter="\t"):
        with self.paths[name].open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream, delimiter=delimiter)
            writer.writerow(fields)
            writer.writerows(rows)

    def profile(self, *, mode="closure", policy="all_retained", unmapped="empty", root=False):
        return {"max_depth": 5, "include_root": root, "target_policy": policy,
                "path_source": mode, "on_unmapped": unmapped}


class ETLTest(VocabularyFixture):
    def write_events(self, rows):
        self.write("condition_occurrence", EVENT_COLUMNS, rows, ",")

    def aggregate_events(self, axes=(B, Z, A)):
        rollup, mapper, _, _ = load_pyhealth(self.directory, self.profile())
        patients = load_patients(self.paths["condition_occurrence"], ",")
        return aggregate(patients, rollup, mapper, axes)

    def cli(self, config):
        return subprocess.run(
            [sys.executable, "-B", "-m", "keep_etl", "--config", str(config)],
            cwd=PROJECT_ROOT, capture_output=True, text=True, check=False,
        )

    def test_exact_matrix_through_cli(self):
        event = ("p1", "1", 0, "ICD9CM:0012", "v1", "2020-01-01")
        self.write_events([
            event,
            ("p2", "1", 0, "ICD9CM:001.2", "", "2020-01-01"),
            ("p1", "2", 0, "ICD10CM:B123", "v2", "2020-01-02"),
            ("p3", "1", A, "ICD9CM:0012", "v1", "2020-01-01"),
            ("p3", "2", A, "", "v1", "2020-01-01"),
            ("p3", "3", A, "", "v1", "2020-01-01"),
            event,
        ])
        config = self.directory / "config.toml"
        template = (PROJECT_ROOT / "config.example.toml").read_text()
        template = template.replace("__SET_ATHENA_DIRECTORY__", ".")
        template = template.replace(
            "__SET_CONDITION_OCCURRENCE_FILE__", self.paths["condition_occurrence"].name
        )
        template = template.replace("__SET_VOCABULARY_RELEASE__", "synthetic")
        config.write_text(template.replace("__SET_NEW_REPORT_JSON_PATH__", "report.json"))
        result = self.cli(config)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn(str(self.directory), result.stdout + result.stderr)
        output = self.directory / "report.json"
        original = output.read_bytes()
        report = json.loads(original)
        self.assertEqual(report["concept_ids"], [B, Z, A])
        self.assertEqual(report["shape"], [3, 3])
        self.assertEqual(report["graph_entity_ids"], [0, 1, 2])
        self.assertEqual(report["entries"], [[0, 0, 1], [0, 2, 1], [2, 0, 1], [2, 2, 2]])
        self.assertEqual(report["counts"], {
            "patients_processed": 3,
            "patients_with_present_targets": 2,
            "unique_diagnoses": 6,
            "mapped_diagnoses": 6,
            "diagnoses_with_identity": 3,
            "diagnoses_with_ancestor_rollup": 3,
            "unmapped_diagnoses_by_reason": {},
            "rollup_failures_by_source_reason": {},
        })
        self.assertEqual(report["hierarchy"]["closure_only_edges_selected"], 2)
        self.assertEqual(stat.S_IMODE(output.stat().st_mode), 0o600)
        self.assertEqual(self.cli(config).returncode, 1)
        self.assertEqual(output.read_bytes(), original)

    def test_closure_overlay_and_no_orphan_rescue(self):
        closure, mapper, axes, graph_ids = load_pyhealth(self.directory, self.profile())
        direct, _, direct_axes, _ = load_pyhealth(self.directory, self.profile(mode="direct"))
        self.assertIsInstance(closure, AncestorRollupProcessor)
        self.assertIsInstance(closure.knowledge_graph, KnowledgeGraph)
        self.assertEqual(axes, direct_axes)
        self.assertEqual(axes, (B, Z, A))
        self.assertEqual(tuple(closure.id2entity[index] for index in graph_ids), axes)
        self.assertEqual(mapper.map("0012", version=9), [600, 700])
        self.assertEqual(closure.provenance["closure_only_edge_count"], "2")
        self.assertEqual(closure.rollup_codes(["800"])[0].targets, (A,))
        projection = closure.process(["800"])
        self.assertEqual(
            {
                closure.id2entity[node_id]
                for node_id in projection.node_ids[projection.target_mask].tolist()
            },
            {A},
        )
        self.assertEqual(direct.rollup_codes(["800"])[0].reason, "no_target")
        self.assertEqual(closure.rollup_codes(["900"])[0].reason, "no_target")
        self.assertEqual(closure.rollup_codes([Z])[0].targets, (Z,))

    def test_cutoff_and_root_inclusion(self):
        profile = self.profile(root=True)
        profile["max_depth"] = 4
        rollup, _, axes, graph_ids = load_pyhealth(self.directory, profile)
        self.assertEqual(axes, (Z, ROOT))
        self.assertEqual(graph_ids, [1, 3])
        self.assertIn(A, rollup.knowledge_graph.entity2id)

    def test_unmapped_diagnostics_and_strict_mode(self):
        self.write_events([
            ("p1", event, code, source, "", "2020-01-01")
            for event, (code, source) in enumerate([
                (0, ""), (0, "bad"), (0, "ICD10CM:BAD"),
                (900, ""), (901, ""), (902, ""), (999, "ICD9CM:0012"),
            ], 1)
        ])
        result = self.aggregate_events(axes=(Z, A, B))
        self.assertEqual(result["concept_ids"], (Z, A, B))
        self.assertEqual(result["entries"], [])
        self.assertEqual(result["counts"]["unmapped_diagnoses_by_reason"], {
            "missing_source": 1, "unsupported_source_format": 1,
            "empty_icd_mapping": 1, "empty_rollup": 4,
        })
        self.assertEqual(result["counts"]["rollup_failures_by_source_reason"], {
            "no_target": 1, "unreachable": 1, "outside_domain": 1, "unknown_code": 1,
        })
        with self.assertRaisesRegex(ValueError, "axes"):
            self.aggregate_events(axes=(Z, Z, B))
        strict, _, _, _ = load_pyhealth(self.directory, self.profile(unmapped="error"))
        with self.assertRaises(UnmappedCodeError):
            strict.rollup_codes(["999"])

    def test_diagnosis_identity_and_conflict(self):
        event = ("private-patient", "private-event", A, "", "", "2020-01-01")
        for index, alternate in [(2, B), (3, "ICD10CM:A1"), (4, "v2"), (5, "2020-01-02")]:
            with self.subTest(field=EVENT_COLUMNS[index]):
                conflicting = list(event)
                conflicting[index] = alternate
                self.write_events([event, conflicting])
                with self.assertRaisesRegex(ValueError, "^CONDITION_OCCURRENCE contains conflicting"):
                    load_patients(self.paths["condition_occurrence"], ",")
        self.write_events([("p1", "", A, "", "", "2020-01-01")])
        with self.assertRaisesRegex(ValueError, "missing patient or diagnosis ID"):
            load_patients(self.paths["condition_occurrence"], ",")

    def test_empty_events_and_empty_vocabulary(self):
        self.write_events([])
        result = self.aggregate_events()
        self.assertEqual(result["shape"], [3, 3])
        self.assertEqual(result["entries"], [])
        self.assertEqual(result["counts"]["patients_processed"], 0)
        profile = self.profile()
        profile["max_depth"] = 0
        rollup, mapper, axes, _ = load_pyhealth(self.directory, profile)
        self.assertEqual(aggregate({}, rollup, mapper, axes)["shape"], [0, 0])

    def test_placeholder_config_stops_before_input_reads(self):
        result = self.cli(PROJECT_ROOT / "config.example.toml")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stderr, "KEEP ETL: Set athena_directory in the local configuration\n")

    def test_athena_folder_and_header_diagnostics(self):
        with self.assertRaisesRegex(ValueError, "Athena directory not found") as error:
            load_keep_rollup(self.directory / "absent", self.profile())
        self.assertNotIn(str(self.directory), str(error.exception))

        ancestor = self.paths["concept_ancestor"]
        ancestor.unlink()
        with self.assertRaisesRegex(ValueError, r"Missing Athena table CONCEPT_ANCESTOR\.csv") as error:
            load_keep_rollup(self.directory, self.profile())
        self.assertNotIn(str(self.directory), str(error.exception))

        ancestor.write_text("ancestor_concept_id,descendant_concept_id\n")
        with self.assertRaisesRegex(ValueError, r"CONCEPT_ANCESTOR\.csv is missing columns"):
            load_keep_rollup(self.directory, self.profile())

    def test_athena_content_and_hierarchy_diagnostics(self):
        concept = self.paths["concept"]
        original = concept.read_text()
        concept.write_text(original.replace(f"\n{ROOT}\t", "\nprivate-value\t"))
        with self.assertRaisesRegex(ValueError, "Could not parse the Athena tables") as error:
            load_keep_rollup(self.directory, self.profile())
        self.assertNotIn("private-value", str(error.exception))
        self.assertNotIn(str(self.directory), str(error.exception))

        concept.write_text(original.replace(f"\n{ROOT}\tCondition", f"\n{ROOT}\tDrug"))
        with self.assertRaisesRegex(ValueError, r"CONCEPT\.csv must include Disease \(4274025\)"):
            load_keep_rollup(self.directory, self.profile())

        concept.write_text(original)
        with self.paths["concept_relationship"].open("a") as stream:
            stream.write(f"{A}\t600\tIs a\t\n")
        with self.assertRaisesRegex(ValueError, "directed cycle in the selected SNOMED hierarchy"):
            load_keep_rollup(self.directory, self.profile())
