"""Load MIMIC with the opt-in KEEP history configuration."""

from pathlib import Path

from pyhealth import datasets
from pyhealth.datasets import MIMIC3Dataset, MIMIC4Dataset

_CONFIGS = Path(datasets.__file__).with_name("configs")


def _check_mimic_version(version):
    if version not in (3, 4):
        raise ValueError("MIMIC version must be 3 or 4")


def load_mimic_dataset(root, *, version, cache_dir, num_workers=1):
    """Load the EHR tables with the KEEP-specific PyHealth configuration."""
    _check_mimic_version(version)
    if cache_dir is None:
        raise ValueError("Specify an approved cache directory for MIMIC histories")
    if version == 3:
        return MIMIC3Dataset(
            root=str(root),
            tables=["diagnoses_icd"],
            config_path=str(_CONFIGS / "mimic3_keep.yaml"),
            cache_dir=cache_dir,
            num_workers=num_workers,
        )
    dataset = MIMIC4Dataset(
        ehr_root=str(root),
        ehr_tables=["diagnoses_icd"],
        ehr_config_path=str(_CONFIGS / "mimic4_keep.yaml"),
        cache_dir=cache_dir,
        num_workers=num_workers,
    )
    # The EHR-only wrapper loads exactly the child tables. Use a cache keyed by
    # the EHR config and files, which the wrapper's own cache key omits.
    dataset.cache_dir = dataset.sub_datasets["ehr"].cache_dir
    return dataset
