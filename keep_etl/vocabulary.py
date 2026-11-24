ATHENA_TABLES = ("CONCEPT.csv", "CONCEPT_RELATIONSHIP.csv", "CONCEPT_ANCESTOR.csv")


def load_keep_rollup(athena_directory, profile):
    """Build the PyHealth vocabulary, roll-up, and ordered matrix axes."""
    try:
        from polars.exceptions import PolarsError
        from pyhealth.medcode import OMOPVocabulary
        from pyhealth.tasks import build_keep_omop_ancestor_rollup
    except ImportError:
        raise ValueError(
            "Load the PyHealth keep-cooccurrence checkout with its graph dependencies"
        ) from None

    try:
        vocabulary = OMOPVocabulary(athena_directory)
    except FileNotFoundError as error:
        # PyHealth reports a fixed table name followed by the private directory.
        table = str(error).partition(" not found in ")[0]
        if table in ATHENA_TABLES:
            raise ValueError(f"Missing Athena table {table} in --athena-directory") from None
        raise ValueError(
            "Athena directory not found. Pass the folder containing the unzipped vocabulary tables."
        ) from None
    except OSError:
        raise ValueError("Could not read the Athena table headers. Check file permissions.") from None
    except ValueError as error:
        # OMOPVocabulary's header check lists only the table and required column names.
        raise ValueError(f"Invalid Athena table header. {error}") from None

    try:
        rollup = build_keep_omop_ancestor_rollup(vocabulary, **profile)
    except OSError:
        raise ValueError("Could not read the Athena tables while building the KEEP hierarchy") from None
    except PolarsError as error:
        # Polars can include row values and absolute paths in its error text.
        raise ValueError(
            f"Could not parse the Athena tables ({type(error).__name__}). "
            "Use the original unzipped, tab-separated files from one Athena release."
        ) from None
    except (ValueError, TypeError) as error:
        detail = str(error)
        if detail.startswith("Root concept 4274025 is not a valid standard SNOMED"):
            raise ValueError(
                "CONCEPT.csv must include Disease (4274025) as a valid standard "
                "SNOMED Condition concept. Check that the Athena bundle includes SNOMED."
            ) from None
        if detail.startswith("the hierarchy contains a directed cycle"):
            raise ValueError(
                "PyHealth found a directed cycle in the selected SNOMED hierarchy. "
                "Check that CONCEPT_RELATIONSHIP.csv and CONCEPT_ANCESTOR.csv are from the same release."
            ) from None
        if detail.startswith("root_depths") or "is a self-edge" in detail:
            raise ValueError("Invalid depths or self-edges in CONCEPT_ANCESTOR.csv") from None
        raise ValueError("PyHealth rejected the KEEP roll-up profile or SNOMED hierarchy") from None

    graph = rollup.knowledge_graph
    graph_ids = sorted(graph.entity2id[code] for code in rollup.retained_codes)
    concept_ids = tuple(graph.id2entity[index] for index in graph_ids)
    return vocabulary, rollup, concept_ids, graph_ids


def load_pyhealth(athena_directory, profile):
    """Build the roll-up and ICD mapper for the diagnosis-only OMOP path."""
    vocabulary, rollup, concept_ids, graph_ids = load_keep_rollup(athena_directory, profile)
    from polars.exceptions import PolarsError

    try:
        mapper = vocabulary.icd_mapper()
    except (OSError, PolarsError, ValueError, TypeError):
        raise ValueError("PyHealth could not build the Athena ICD mapper") from None
    return rollup, mapper, concept_ids, graph_ids
