import argparse
import json
import logging
import sys
import tomllib
from pathlib import Path
from tempfile import NamedTemporaryFile

from .pipeline import run, run_mimic


def configured_text(section, key):
    value = section.get(key)
    if not isinstance(value, str) or not value.strip() or value.startswith("__SET_"):
        raise ValueError(f"Set {key} in the local configuration")
    return value


def load_config(config_path):
    try:
        with config_path.open("rb") as stream:
            config = tomllib.load(stream)
    except OSError:
        raise ValueError("Could not read the local configuration") from None
    except (tomllib.TOMLDecodeError, UnicodeError):
        raise ValueError("Invalid TOML in the local configuration") from None

    try:
        inputs = config["inputs"]
        paths = {
            key: config_path.parent / configured_text(inputs, key)
            for key in ("athena_directory", "condition_occurrence")
        }
        release = configured_text(inputs, "vocabulary_release")
        delimiter = inputs["event_delimiter"]
        if delimiter not in (",", "\t"):
            raise ValueError("event_delimiter must be a comma or a tab")
        profile = config["rollup"]
        if not isinstance(profile, dict):
            raise ValueError("The rollup section must hold the five KEEP options")  # noqa: TRY004 -- CLI config errors use ValueError.
        keys = set(profile)
        expected = {
            "max_depth", "include_root", "target_policy", "path_source", "on_unmapped",
        }
        if keys != expected:
            raise ValueError(
                "KEEP rollup options mismatch: set "
                + (", ".join(sorted(expected - keys)) or "nothing")
                + ("; remove unexpected options" if keys - expected else "")
            )
        output = config_path.parent / configured_text(config["output"], "report")
    except (KeyError, AttributeError, TypeError):
        raise ValueError("Configuration sections or settings are invalid") from None
    return paths, release, delimiter, profile, output


def write_report(output, report):
    """Publish a completed report with private permissions and no overwrite."""
    temp_path = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=output.parent, delete=False) as stream:
            temp_path = Path(stream.name)
            json.dump(report, stream, separators=(",", ":"))
            stream.write("\n")
        output.hardlink_to(temp_path)
    except FileExistsError:
        raise ValueError("Report path already exists. Choose a new output file.") from None
    except OSError:
        raise ValueError("Could not write the report at the configured location") from None
    finally:
        if temp_path is not None:
            try:
                temp_path.unlink()
            except OSError:
                # Best effort: a leftover 0600 temporary file must never mask
                # the error that explains the run's actual outcome.
                pass


def main(argv=None):
    parser = argparse.ArgumentParser(description="Validate KEEP roll-up and co-occurrence")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--config", type=Path, help="TOML configuration for an OMOP extract")
    source.add_argument("--mimic-root", type=Path, help="MIMIC dataset folder")
    parser.add_argument("--mimic-version", type=int, choices=(3, 4), help="MIMIC version (default: 4)")
    parser.add_argument("--athena-directory", type=Path, help="Athena vocabulary folder")
    parser.add_argument("--vocabulary-release", help="Athena release label for the task cache and report")
    parser.add_argument("--cache-dir", type=Path, help="Private directory for PyHealth event and task caches")
    parser.add_argument(
        "--num-workers", type=int, help="Dask workers for MIMIC loading (default: 1)"
    )
    parser.add_argument("--report", type=Path, help="New JSON report file in an existing private directory")
    args = parser.parse_args(argv)
    required_mimic = {
        "--athena-directory": args.athena_directory,
        "--vocabulary-release": args.vocabulary_release,
        "--cache-dir": args.cache_dir,
        "--report": args.report,
    }
    if args.config is not None:
        if any(
            value is not None
            for value in (args.mimic_version, args.num_workers, *required_mimic.values())
        ):
            parser.error("MIMIC options cannot be combined with --config")
    else:
        missing = [flag for flag, value in required_mimic.items() if value is None]
        if missing:
            parser.error("--mimic-root requires " + ", ".join(missing))
        if not args.vocabulary_release.strip():
            parser.error("--vocabulary-release must be a nonempty release label")
        if args.num_workers is not None and args.num_workers < 1:
            parser.error("--num-workers must be a positive integer")

    # PyHealth logs private input and cache paths during loading.
    logging.getLogger("pyhealth.medcode.omop").setLevel(logging.WARNING)
    try:
        if args.config is not None:
            paths, release, delimiter, profile, output = load_config(args.config)
            report = run(paths, release, delimiter, profile)
        else:
            output = args.report
            if not output.parent.is_dir():
                raise ValueError("Report directory not found. Check the parent directory in --report.")
            if output.exists():
                raise ValueError("Report path already exists. Choose a new output file.")
            logging.getLogger("pyhealth.datasets").setLevel(logging.CRITICAL)
            report = run_mimic(
                args.mimic_root,
                args.athena_directory,
                version=args.mimic_version or 4,
                vocabulary_release=args.vocabulary_release,
                cache_dir=args.cache_dir,
                num_workers=args.num_workers or 1,
            )
        write_report(output, report)
    except ValueError as error:
        print(f"KEEP ETL: {error}", file=sys.stderr)
        return 1
    print("KEEP ETL report written.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
