import csv
import re
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path


def event_rows(path, required, *, delimiter):
    """Yield records with errors that omit filenames and field values."""
    label = "CONDITION_OCCURRENCE"
    try:
        with path.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream, delimiter=delimiter, strict=True)
            fields = reader.fieldnames or []
            if len(fields) != len(set(fields)) or not set(required).issubset(fields):
                raise ValueError(f"{label} is missing required columns or has duplicate headers")
            if not {"condition_start_date", "condition_start_datetime"}.intersection(fields):
                raise ValueError(f"{label} is missing a condition start date or datetime column")
            for row in reader:
                if None in row or None in row.values():
                    raise ValueError(f"{label} contains a row with the wrong number of fields")
                yield row
    except OSError:
        raise ValueError(f"Could not read {label}") from None
    except (csv.Error, UnicodeError):
        raise ValueError(f"Could not parse {label} as a UTF-8 delimited file") from None


def concept_id(value):
    if not value.isascii() or not value.isdecimal() or len(value) > 19:
        raise ValueError("Invalid OMOP concept ID")
    return str(int(value))


@dataclass(frozen=True)
class Diagnosis:
    canonical_id: str
    source_value: str
    visit_id: str
    start_date: str
    start_datetime: str


def load_patients(path: Path, delimiter: str):
    """Group an unsorted validation extract and deduplicate within each patient."""
    patients = defaultdict(dict)
    required = (
        "person_id", "condition_occurrence_id", "condition_concept_id",
        "condition_source_value", "visit_occurrence_id",
    )
    for row in event_rows(path, required, delimiter=delimiter):
        patient_id = row["person_id"].strip()
        event_id = row["condition_occurrence_id"].strip()
        if not patient_id or not event_id:
            raise ValueError("CONDITION_OCCURRENCE contains a missing patient or diagnosis ID")
        canonical_id = row["condition_concept_id"].strip()
        event = Diagnosis(
            concept_id(canonical_id) if canonical_id else "0",
            row["condition_source_value"],
            row["visit_occurrence_id"],
            row.get("condition_start_date", ""),
            row.get("condition_start_datetime", ""),
        )
        if patients[patient_id].setdefault(event_id, event) != event:
            raise ValueError("CONDITION_OCCURRENCE contains conflicting copies of a diagnosis ID")
    return patients


def resolve_event(event, icd_mapper):
    if event.canonical_id != "0":
        return (event.canonical_id,), None
    source = event.source_value.strip()
    if not source:
        return (), "missing_source"
    match = re.fullmatch(r"(ICD9CM|ICD10CM):([A-Za-z0-9]+(?:\.[A-Za-z0-9]+)?)", source)
    if not match:
        return (), "unsupported_source_format"
    vocabulary, code = match.groups()
    targets = icd_mapper.map(code, version=9 if vocabulary == "ICD9CM" else 10)
    if not targets:
        return (), "empty_icd_mapping"
    return tuple(map(str, targets)), None
