"""Regression coverage for CLI validation, worker forwarding and report writes."""

import contextlib
import io
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from keep_comparison.runner import load_config as load_comparison_config
from keep_etl.__main__ import main, write_report
from keep_etl.pipeline import run, run_mimic

PROJECT = Path(__file__).resolve().parents[1]


class CLITest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=PROJECT, prefix=".synthetic-cli-")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def mimic_args(self):
        return [
            "--mimic-root",
            "unused",
            "--athena-directory",
            "unused",
            "--vocabulary-release",
            "synthetic",
            "--cache-dir",
            "unused",
            "--report",
            str(self.root / "report.json"),
        ]

    def test_invalid_cli_options_stop_before_pipeline(self):
        cases = [
            (["--config", "unused", "--num-workers", "2"], "cannot be combined"),
            (self.mimic_args() + ["--num-workers", "0"], "positive integer"),
            (self.mimic_args() + ["--num-workers", "-1"], "positive integer"),
            (self.mimic_args() + ["--num-workers", "1.5"], "invalid int value"),
            (["--mimic-root", "unused"], "requires --athena-directory"),
        ]
        for args, message in cases:
            with (
                self.subTest(args=args),
                patch("keep_etl.__main__.run_mimic") as pipeline,
            ):
                stderr = io.StringIO()
                with (
                    contextlib.redirect_stderr(stderr),
                    self.assertRaises(SystemExit) as error,
                ):
                    main(args)
                self.assertEqual(error.exception.code, 2)
                self.assertIn(message, stderr.getvalue())
                pipeline.assert_not_called()

    def test_default_and_explicit_workers_reach_pipeline(self):
        for workers in (None, 2):
            args = self.mimic_args()
            if workers is not None:
                args += ["--num-workers", str(workers)]
            with (
                self.subTest(workers=workers),
                patch("keep_etl.__main__.run_mimic", return_value={}) as pipeline,
                patch("keep_etl.__main__.write_report"),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                self.assertEqual(main(args), 0)
                self.assertEqual(pipeline.call_args.kwargs["num_workers"], workers or 1)

    def test_unknown_config_keys_and_values_are_not_logged(self):
        template = (PROJECT / "config.example.toml").read_text()
        for name in (
            "ATHENA_DIRECTORY",
            "CONDITION_OCCURRENCE_FILE",
            "VOCABULARY_RELEASE",
            "NEW_REPORT_JSON_PATH",
        ):
            template = template.replace("__SET_" + name + "__", "synthetic")
        template = template.replace(
            "max_depth = 5", '"SYNTHETIC_PRIVATE_KEY" = "SYNTHETIC_PRIVATE_VALUE"'
        )
        config = self.root / "config.toml"
        config.write_text(template)
        stderr = io.StringIO()
        with (
            contextlib.redirect_stderr(stderr),
            patch("keep_etl.__main__.run") as pipeline,
        ):
            self.assertEqual(main(["--config", str(config)]), 1)
            pipeline.assert_not_called()
        self.assertIn("set max_depth; remove unexpected options", stderr.getvalue())
        for value in (
            "SYNTHETIC_PRIVATE_KEY",
            "SYNTHETIC_PRIVATE_VALUE",
            str(self.root),
        ):
            self.assertNotIn(value, stderr.getvalue())

    def test_cleanup_failure_preserves_report_outcome(self):
        output = self.root / "report.json"
        with patch.object(Path, "unlink", side_effect=PermissionError("synthetic")):
            write_report(output, {"synthetic": True})
            original = output.read_bytes()
            with self.assertRaisesRegex(ValueError, "already exists"):
                write_report(output, {"synthetic": False})
        self.assertEqual(output.read_bytes(), original)
        self.assertEqual(stat.S_IMODE(output.stat().st_mode), 0o600)

    def test_missing_optional_task_apis_produce_safe_errors(self):
        import builtins

        original_import = builtins.__import__

        def missing_api(name, *args, **kwargs):
            if name in ("pyhealth.processors", "pyhealth.graph.cooccurrence"):
                raise ImportError("SYNTHETIC_PRIVATE_IMPORT_DETAIL")
            return original_import(name, *args, **kwargs)

        with (
            patch("builtins.__import__", side_effect=missing_api),
            patch("keep_etl.pipeline.load_pyhealth", return_value=(None, None, [], [])),
            patch(
                "keep_etl.pipeline.load_keep_rollup", return_value=(None, None, [], [])
            ),
        ):
            with self.assertRaisesRegex(
                ValueError, "does not provide the KEEP roll-up API"
            ) as error:
                run({"athena_directory": "unused"}, "synthetic", ",", {})
            self.assertNotIn("SYNTHETIC_PRIVATE", str(error.exception))
            with self.assertRaisesRegex(
                ValueError, "does not provide the KEEP task APIs"
            ) as error:
                run_mimic(
                    "unused",
                    "unused",
                    version=4,
                    vocabulary_release="synthetic",
                    cache_dir="unused",
                )
            self.assertNotIn("SYNTHETIC_PRIVATE", str(error.exception))

    def test_reference_python_defaults_to_current_environment(self):
        config = self.root / "comparison.toml"
        template = (PROJECT / "comparison.example.toml").read_text()
        config.write_text(template)
        self.assertEqual(
            load_comparison_config(config)["keep"]["python"], Path(sys.executable)
        )
        config.write_text(
            template.replace("[keep]", '[keep]\npython = "custom/bin/python"')
        )
        self.assertEqual(
            load_comparison_config(config)["keep"]["python"],
            self.root / "custom/bin/python",
        )
