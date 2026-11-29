"""Enforce separate measured core and total branch-inclusive coverage gates."""

import json
import sys
from pathlib import Path


def main() -> int:
    """Inspect coverage.py JSON; absent or empty core coverage is an error."""
    report = json.loads(Path(".cache/coverage.json").read_text(encoding="utf-8"))
    core = [
        data["summary"]
        for name, data in report["files"].items()
        if any(
            f"/airboard/{layer}/" in name.replace("\\", "/") for layer in ("domain", "application")
        )
    ]
    covered = sum(item["covered_lines"] + item["covered_branches"] for item in core)
    possible = sum(item["num_statements"] + item["num_branches"] for item in core)
    if not possible:
        raise SystemExit("Core coverage is missing; the gate cannot pass.")
    core_percent = 100 * covered / possible
    total = report["totals"]["percent_covered"]
    print(f"Core branch-inclusive coverage: {core_percent:.2f}% (required >=90%)")
    print(f"Total branch-inclusive coverage: {total:.2f}% (required >=80%)")
    return 0 if core_percent >= 90 and total >= 80 else 1


if __name__ == "__main__":
    sys.exit(main())
