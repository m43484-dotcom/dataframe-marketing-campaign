#!/usr/bin/env python3
"""Validate the campaign CSV shards and write a compact summary report."""

import argparse
import csv
import json
import sys
from pathlib import Path


EXPECTED_COLUMNS = ["Age", "Gender", "Impressions", "Clicks", "Signed_In"]
EXPECTED_FILES = {
    "nyt1.csv",
    "nyt2.csv",
    *(f"nyt{number}.csv" for number in range(5, 32)),
    "marketing_campaign.csv",
}
BINARY_COLUMNS = {"Gender", "Signed_In"}
NONNEGATIVE_COLUMNS = {"Age", "Impressions", "Clicks"}
MAX_EXAMPLES = 20


def inspect_file(path):
    result = {
        "file": path.name,
        "rows": 0,
        "impressions": 0,
        "clicks": 0,
        "signed_in_rows": 0,
        "invalid_rows": 0,
    }
    examples = []

    def report_issue(row_number, message):
        result["invalid_rows"] += 1
        if len(examples) < MAX_EXAMPLES:
            examples.append(f"{path.name}:{row_number}: {message}")

    with path.open("r", encoding="utf-8-sig", newline="") as source:
        reader = csv.reader(source)
        header = next(reader, None)
        if header != EXPECTED_COLUMNS:
            report_issue(1, f"expected header {EXPECTED_COLUMNS!r}, got {header!r}")
            return result, examples

        for row_number, row in enumerate(reader, start=2):
            result["rows"] += 1
            if len(row) != len(EXPECTED_COLUMNS):
                report_issue(row_number, f"expected 5 columns, got {len(row)}")
                continue

            try:
                values = {
                    column: int(value)
                    for column, value in zip(EXPECTED_COLUMNS, row)
                }
            except ValueError:
                report_issue(row_number, "contains a non-integer value")
                continue

            invalid_values = []
            for column in BINARY_COLUMNS:
                if values[column] not in (0, 1):
                    invalid_values.append(f"{column} must be 0 or 1")
            for column in NONNEGATIVE_COLUMNS:
                if values[column] < 0:
                    invalid_values.append(f"{column} must be non-negative")
            if invalid_values:
                report_issue(row_number, "; ".join(invalid_values))
                continue

            result["impressions"] += values["Impressions"]
            result["clicks"] += values["Clicks"]
            result["signed_in_rows"] += values["Signed_In"]

    result["click_through_rate"] = (
        result["clicks"] / result["impressions"]
        if result["impressions"]
        else None
    )
    return result, examples


def main():
    project_root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=project_root / "data" / "raw",
        help="directory containing the 30 original CSV files",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=project_root / "reports" / "data_summary.json",
        help="where to write the JSON summary",
    )
    args = parser.parse_args()

    if not args.data_dir.is_dir():
        parser.error(f"data directory does not exist: {args.data_dir}")

    actual_files = {path.name for path in args.data_dir.glob("*.csv")}
    missing = sorted(EXPECTED_FILES - actual_files)
    unexpected = sorted(actual_files - EXPECTED_FILES)
    if missing or unexpected:
        if missing:
            print(f"Missing expected files: {', '.join(missing)}", file=sys.stderr)
        if unexpected:
            print(f"Unexpected CSV files: {', '.join(unexpected)}", file=sys.stderr)
        return 1

    file_summaries = []
    examples = []
    for name in sorted(EXPECTED_FILES):
        summary, file_examples = inspect_file(args.data_dir / name)
        file_summaries.append(summary)
        examples.extend(file_examples[: MAX_EXAMPLES - len(examples)])

    total = {
        "file_count": len(file_summaries),
        "row_count": sum(item["rows"] for item in file_summaries),
        "impressions": sum(item["impressions"] for item in file_summaries),
        "clicks": sum(item["clicks"] for item in file_summaries),
        "signed_in_rows": sum(item["signed_in_rows"] for item in file_summaries),
        "invalid_rows": sum(item["invalid_rows"] for item in file_summaries),
    }
    total["click_through_rate"] = (
        total["clicks"] / total["impressions"]
        if total["impressions"]
        else None
    )
    report = {
        "columns": EXPECTED_COLUMNS,
        "total": total,
        "files": file_summaries,
        "validation_examples": examples,
    }

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({"total": total, "report": str(args.output)}, indent=2))
    return 1 if total["invalid_rows"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
