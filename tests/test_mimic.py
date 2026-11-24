import csv
import gzip
import json
import stat
import subprocess
import sys
from collections import Counter
from datetime import datetime
from unittest.mock import patch

import test_etl
from pyhealth.datasets import OMOPDataset
from pyhealth.graph.cooccurrence import build_cooccurrence
from pyhealth.medcode import OMOPVocabulary
from pyhealth.tasks import (
    KeepConditionHistoryTask,
    build_keep_cooccurrence,
    build_keep_omop_ancestor_rollup,
)

from keep_etl.mimic import load_mimic_dataset
from keep_etl.pipeline import run_mimic

FIRST = "2020-01-01 09:00:00"
SECOND = "2020-01-02 09:00:00"
DISCHARGE = "2020-01-03 12:00:00"


def write_csv(path, fields, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(fields)
        writer.writerows(rows)


class MimicTaskTest(test_etl.VocabularyFixture):
    def setUp(self):
        super().setUp()
        # Make the upstream mapper see targets we must exclude locally.
        concept = self.paths["concept"]
        rows = concept.read_text().replace(
            "901\tCondition\tSNOMED\tS\t\t", "901\tCondition\tSNOMED\tS\tD\t"
        )
        concept.write_text(
            rows + "903\tCondition\tSNOMED\t\t\t903\tFixture 903\tClinical Finding\n"
        )
        with self.paths["concept_relationship"].open("a") as stream:
            stream.write("11\t902\tMaps to\t\n11\t901\tMaps to\t\n11\t903\tMaps to\t\n")
        self.vocabulary = OMOPVocabulary(self.directory)

    def write_mimic(self, version, *, conflict=False, shared_sequence=False):
        root = self.directory / f"mimic{version}"
        patients = ("1", "2", "3")
        admissions = [
            ("1", "11", FIRST, DISCHARGE),
            ("1", "12", SECOND, DISCHARGE),
            ("2", "21", FIRST, DISCHARGE),
        ]
        diag = [
            ("1", "11", "1", "0012", "9", "101"),
            (
                "1",
                "12",
                "1",
                "0012" if version == 3 else "b12.3",
                "9" if version == 3 else "10",
                "102",
            ),
            ("2", "21", "1", "001.2", "9", "201"),
            ("2", "99", "1", "999", "9", "202"),
            ("2", "21", "2", "", "9", "203"),
        ]
        diag.append(diag[0])
        if version == 4:
            diag.append(("2", "21", "3", "0012", "11", "204"))
            if shared_sequence:
                diag.append(("2", "21", "1", "b12.3", "10", "205"))
        if conflict:
            diag.append(("1", "11", "1", "999", "9", "101"))
        if version == 3:
            write_csv(root / "PATIENTS.csv", ["SUBJECT_ID"], [(p,) for p in patients])
            write_csv(
                root / "ADMISSIONS.csv",
                ["SUBJECT_ID", "HADM_ID", "ADMITTIME", "DISCHTIME"],
                admissions,
            )
            write_csv(root / "ICUSTAYS.csv", ["SUBJECT_ID", "INTIME"], [("1", FIRST)])
            write_csv(
                root / "DIAGNOSES_ICD.csv",
                ["SUBJECT_ID", "HADM_ID", "ROW_ID", "ICD9_CODE"],
                [(p, v, row, code) for p, v, _, code, _, row in diag],
            )
        else:
            write_csv(
                root / "hosp/patients.csv", ["subject_id"], [(p,) for p in patients]
            )
            write_csv(
                root / "hosp/admissions.csv",
                ["subject_id", "hadm_id", "admittime", "dischtime"],
                admissions,
            )
            write_csv(
                root / "icu/icustays.csv", ["subject_id", "intime"], [("1", FIRST)]
            )
            write_csv(
                root / "hosp/diagnoses_icd.csv",
                ["subject_id", "hadm_id", "seq_num", "icd_code", "icd_version"],
                [record[:-1] for record in diag],
            )
        return root

    def dataset(self, version, *, conflict=False):
        root = self.write_mimic(version, conflict=conflict)
        return load_mimic_dataset(root, version=version, cache_dir=self.directory / "cache")

    def task(self, version):
        return KeepConditionHistoryTask(
            mimic_version=version,
            vocabulary=self.vocabulary,
            vocabulary_release="synthetic",
        )

    def expected(self, version):
        def condition(ids, visit, timestamp, source, concept_ids, reason=None):
            return {
                "diagnosis_id": ids[version - 3],
                "visit_id": visit,
                "timestamp": datetime.fromisoformat(timestamp) if timestamp else None,
                "source_value": source,
                "concept_ids": concept_ids,
                "unmapped_reason": reason,
            }

        result = {
            "1": [
                condition(
                    ("101", '["11","1","0012","9"]'),
                    "11", FIRST, "ICD9CM:0012", ["600", "700"],
                ),
                condition(
                    ("102", '["12","1","b12.3","10"]'),
                    "12",
                    SECOND,
                    "ICD9CM:0012" if version == 3 else "ICD10CM:b12.3",
                    ["600", "700"] if version == 3 else ["700"],
                ),
            ],
            "2": [
                condition(
                    ("201", '["21","1","001.2","9"]'),
                    "21", FIRST, "ICD9CM:001.2", ["600", "700"],
                ),
                condition(
                    ("202", '["99","1","999","9"]'),
                    "99", None, "ICD9CM:999", [], "empty_icd_mapping",
                ),
                condition(
                    ("203", '["21","2",null,"9"]'),
                    "21", FIRST, None, [], "missing_source",
                ),
            ],
            "3": [],
        }
        if version == 4:
            result["2"].append(
                condition(
                    ("204", '["21","3","0012","11"]'),
                    "21",
                    FIRST,
                    "ICD:11:0012",
                    [],
                    "unsupported_source_format",
                )
            )
        return result

    def write_omop(self, version, *, canonical_precedence=False):
        root = self.directory / f"omop{version}"
        write_csv(
            root / "person.csv",
            ["person_id", "year_of_birth", "month_of_birth", "day_of_birth"],
            [(p, 1970, 1, 1) for p in ("1", "2", "3")],
        )
        write_csv(
            root / "visit_occurrence.csv",
            ["person_id", "visit_start_datetime"],
            [("1", FIRST), ("1", SECOND), ("2", FIRST)],
        )
        write_csv(root / "death.csv", ["person_id"], [])
        rows = [
            ("1", "1001", "11", FIRST, 0, "ICD9CM:0012"),
            (
                "1",
                "1002",
                "12",
                SECOND,
                0,
                "ICD9CM:0012" if version == 3 else "ICD10CM:b12.3",
            ),
            ("2", "2001", "21", FIRST, 0, "ICD9CM:001.2"),
            ("2", "2002", "99", None, 0, "ICD9CM:999"),
            ("2", "2003", "21", FIRST, None, None),
        ]
        if version == 4:
            rows.append(("2", "2004", "21", FIRST, 0, "ICD:11:0012"))
        if canonical_precedence:
            rows[0] = (*rows[0][:4], test_etl.A, rows[0][-1])
        write_csv(
            root / "condition_occurrence.csv",
            [
                "person_id",
                "condition_occurrence_id",
                "visit_occurrence_id",
                "condition_start_datetime",
                "condition_concept_id",
                "condition_source_value",
            ],
            rows,
        )
        tables = {
            "person": (
                "birth_datetime",
                ["year_of_birth", "month_of_birth", "day_of_birth"],
            ),
            "visit_occurrence": ("visit_start_datetime", []),
            "death": (None, []),
            "condition_occurrence": (
                "condition_start_datetime",
                [
                    "condition_occurrence_id",
                    "visit_occurrence_id",
                    "condition_concept_id",
                    "condition_source_value",
                ],
            ),
        }
        config = root / "omop.yaml"
        config.write_text(
            json.dumps(
                {
                    "version": "5.4",
                    "tables": {
                        table: {
                            "file_path": f"{table}.csv",
                            "patient_id": "person_id",
                            "timestamp": timestamp,
                            "attributes": attributes,
                            "timestamp_format": "%Y-%m-%d %H:%M:%S",
                        }
                        for table, (timestamp, attributes) in tables.items()
                    },
                }
            )
        )
        return OMOPDataset(
            root=str(root),
            tables=["condition_occurrence"],
            config_path=config,
            cache_dir=self.directory / "cache",
        )

    def histories(self, dataset, task):
        return {
            sample["patient_id"]: sample["conditions"]
            for sample in dataset.set_task(task)
        }

    def test_readers_cache_and_exact_omop_matrix_parity(self):
        rollup = build_keep_omop_ancestor_rollup(self.vocabulary, **self.profile())
        axes = tuple(
            sorted(
                rollup.retained_codes, key=rollup.knowledge_graph.entity2id.__getitem__
            )
        )
        self.assertEqual(axes, (test_etl.B, test_etl.Z, test_etl.A))
        for version in (3, 4):
            with self.subTest(version=version):
                dataset = self.dataset(version)
                task = self.task(version)
                expected = self.expected(version)
                self.assertEqual(self.histories(dataset, task), expected)
                samples = dataset.set_task(self.task(version))
                self.assertEqual(
                    {sample["patient_id"]: sample["conditions"] for sample in samples},
                    expected,
                )
                omop_patients = list(self.write_omop(version).iter_patients())
                observed = {}
                for patient in omop_patients:
                    events = patient.get_events(event_type="condition_occurrence")
                    observed[patient.patient_id] = Counter(
                        (
                            event.visit_occurrence_id,
                            event.timestamp,
                            event.condition_source_value or None,
                        )
                        for event in events
                    )
                    base = int(patient.patient_id) * 1000
                    self.assertEqual(
                        {event.condition_occurrence_id for event in events},
                        {str(base + i) for i in range(1, len(events) + 1)},
                    )
                self.assertEqual(
                    observed,
                    {
                        patient_id: Counter(
                            (rec["visit_id"], rec["timestamp"], rec["source_value"])
                            for rec in conditions
                        )
                        for patient_id, conditions in expected.items()
                    },
                )

                workflow = {
                    "matrix_builder": lambda rows, *, concept_ids: build_cooccurrence(
                        rows, concept_ids=concept_ids
                    )
                }
                with patch.object(
                    type(task._mapper),
                    "map",
                    side_effect=AssertionError("MIMIC histories were mapped again"),
                ) as mapper:
                    mimic = task.build_cooccurrence(
                        samples, rollup=rollup, concept_ids=axes, **workflow
                    )
                    mapper.assert_not_called()
                omop = build_keep_cooccurrence(
                    omop_patients,
                    rollup=rollup,
                    icd_mapper=task._mapper,
                    concept_ids=axes,
                    **workflow,
                )
                self.assertEqual(mimic.concept_ids, omop.concept_ids)
                self.assertEqual(mimic.concept_ids, axes)
                self.assertEqual(
                    mimic.matrix.to_dense().tolist(), omop.matrix.to_dense().tolist()
                )
                self.assertEqual(
                    mimic.matrix.to_dense().tolist(), [[1, 0, 1], [0, 0, 0], [1, 0, 1]]
                )
                self.assertEqual(mimic.patients_processed, 3)
                self.assertEqual(mimic.unique_diagnosis_events, 5 + (version == 4))
                self.assertEqual(mimic.unmapped_events, omop.unmapped_events)
                self.assertEqual(mimic.patients_processed, omop.patients_processed)
                self.assertEqual(
                    mimic.unique_diagnosis_events, omop.unique_diagnosis_events
                )
                self.assertEqual(mimic.mapped_events, omop.mapped_events)
                self.assertEqual(
                    mimic.patients_with_present_targets,
                    omop.patients_with_present_targets,
                )

        canonical = build_keep_cooccurrence(
            self.write_omop(4, canonical_precedence=True).iter_patients(),
            rollup=rollup,
            icd_mapper=self.task(4)._mapper,
            concept_ids=axes,
        )
        self.assertEqual(
            canonical.matrix.to_dense().tolist(), [[0, 0, 0], [0, 0, 0], [0, 0, 1]]
        )

    def test_conflicting_mimic3_row_ids_fail_after_source_change(self):
        dataset = self.dataset(3)
        self.histories(dataset, self.task(3))
        rewritten = self.dataset(3, conflict=True)
        with self.assertRaisesRegex(ValueError, "conflicting copies of a diagnosis"):
            self.histories(rewritten, self.task(3))

    def test_updated_targets_refresh_task_cache(self):
        for version in (3, 4):
            with self.subTest(version=version):
                dataset = self.dataset(version)
                path = self.paths["concept_relationship"]
                original = path.read_text()
                initial = self.task(version)
                self.assertEqual(
                    self.histories(dataset, initial)["1"][0]["concept_ids"],
                    ["600", "700"],
                )
                try:
                    path.write_text(
                        original.replace("11\t600\tMaps to", "11\t300\tMaps to")
                    )
                    updated = self.task(version)
                    self.assertNotEqual(
                        initial.mapping_fingerprint, updated.mapping_fingerprint
                    )
                    self.assertEqual(
                        self.histories(dataset, updated)["1"][0]["concept_ids"],
                        ["300", "700"],
                    )
                finally:
                    path.write_text(original)

    def test_mimic4_cli_from_compressed_tables(self):
        root = self.write_mimic(4, shared_sequence=True)
        for table in root.glob("*/*.csv"):
            table.with_suffix(".csv.gz").write_bytes(gzip.compress(table.read_bytes()))
            table.unlink()
        output = self.directory / "mimic-report.json"
        command = [
            sys.executable, "-B", "-m", "keep_etl",
            "--mimic-root", str(root),
            "--athena-directory", str(self.directory),
            "--vocabulary-release", "synthetic",
            "--cache-dir", str(self.directory / "private cache"),
            "--report", str(output),
        ]
        invalid_report = subprocess.run(
            [*command[:-1], str(self.directory / "absent" / output.name)],
            cwd=test_etl.PROJECT_ROOT, capture_output=True, text=True, check=False,
        )
        self.assertEqual(invalid_report.returncode, 1)
        self.assertIn("Report directory not found", invalid_report.stderr)
        self.assertFalse((self.directory / "private cache").exists())
        result = subprocess.run(
            command, cwd=test_etl.PROJECT_ROOT, capture_output=True, text=True, check=False
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn(str(self.directory), result.stdout + result.stderr)
        original = output.read_bytes()
        report = json.loads(original)
        self.assertEqual(report["schema_version"], 3)
        self.assertEqual(report["mimic_version"], 4)
        self.assertEqual(report["vocabulary_release"], "synthetic")
        self.assertEqual(report["rollup"], {"root": test_etl.ROOT, **self.profile()})
        self.assertEqual(report["graph_entity_ids"], [0, 1, 2])
        self.assertEqual(report["concept_ids"], [test_etl.B, test_etl.Z, test_etl.A])
        self.assertEqual(report["shape"], [3, 3])
        self.assertEqual(report["entries"], [[0, 0, 2], [0, 2, 2], [2, 0, 2], [2, 2, 2]])
        self.assertEqual(report["counts"], {
            "patients_processed": 3,
            "patients_with_present_targets": 2,
            "unique_diagnoses": 7,
            "mapped_diagnoses": 4,
            "unmapped_diagnoses_by_reason": {
                "missing_source": 1,
                "unsupported_source_format": 1,
                "empty_icd_mapping": 1,
                "empty_rollup": 0,
            },
        })
        self.assertEqual(stat.S_IMODE(output.stat().st_mode), 0o600)
        retry = subprocess.run(
            command, cwd=test_etl.PROJECT_ROOT, capture_output=True, text=True, check=False
        )
        self.assertEqual(retry.returncode, 1, retry.stderr)
        self.assertIn("Report path already exists", retry.stderr)
        self.assertEqual(output.read_bytes(), original)

    def test_pipeline_reports_the_failed_stage_without_private_values(self):
        root = self.write_mimic(4)
        with patch(
            "keep_etl.mimic.load_mimic_dataset", side_effect=PermissionError("private path")
        ), self.assertRaisesRegex(ValueError, "opening the MIMIC reader.*PermissionError") as error:
            run_mimic(
                root, self.directory, version=4, vocabulary_release="synthetic",
                cache_dir=self.directory / "cache",
            )
        self.assertNotIn("private path", str(error.exception))

    def test_worker_count_preserves_exact_report(self):
        root = self.write_mimic(4, shared_sequence=True)
        reports = [
            run_mimic(
                root, self.directory, version=4, vocabulary_release="synthetic",
                cache_dir=self.directory / f"cache-workers-{workers}",
                num_workers=workers,
            )
            for workers in (1, 2)
        ]
        self.assertEqual(reports[0], reports[1])
        self.assertEqual(reports[0]["entries"], [(0, 0, 2), (0, 2, 2), (2, 0, 2), (2, 2, 2)])
