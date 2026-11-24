import argparse
import sys

from .compare import assert_required


def main():
    parser = argparse.ArgumentParser(
        description="Exact synthetic KEEP/PyHealth comparison"
    )
    parser.add_argument("--config")
    parser.add_argument("--output", required=True)
    parser.add_argument("--generate-fixture", action="store_true")
    args = parser.parse_args()
    try:
        if args.generate_fixture:
            from .fixture import generate

            generate(args.output)
            print("Generated synthetic comparison fixture")
            return 0
        if not args.config:
            parser.error("--config is required for a comparison")
        from .runner import run

        summary = run(args.config, args.output)
        for boundary, result in summary["boundaries"].items():
            print(f"{boundary}: {result['status']}")
        assert_required(summary)
        return 0
    except Exception as error:  # noqa: BLE001 -- CLI privacy boundary, always exits nonzero.
        # Do not disclose filenames, patient IDs, or dependency error payloads.
        print(
            f"KEEP comparison failed ({type(error).__name__}); inspect the synthetic summary locally.",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    sys.exit(main())
