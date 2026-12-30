#!/usr/bin/env python3
"""Parse review Markdown concern blocks and write a tracking CSV."""

from __future__ import annotations

import argparse
import csv
import re
import sys
from pathlib import Path


CONCERN_HEADER = re.compile(r"^###\s+CONCERN\s+(\S+)\s*$", re.M)
FIELD_RE = re.compile(r"^-\s+\*\*([^*]+)\*\*:\s*(.*)$")
CSV_FIELDS = [
    "id",
    "stage",
    "severity",
    "blocking",
    "category",
    "location",
    "status",
    "reviewers",
    "concern",
    "evidence",
    "resolution_test",
    "source_file",
]


def parse_concerns(path: Path) -> list[dict[str, str]]:
    text = path.read_text(encoding="utf-8", errors="replace")
    matches = list(CONCERN_HEADER.finditer(text))
    rows: list[dict[str, str]] = []
    for index, match in enumerate(matches):
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        block = text[start:end]
        row = {field: "" for field in CSV_FIELDS}
        row["id"] = match.group(1).strip()
        row["source_file"] = path.name
        row["status"] = "open"
        for line in block.splitlines():
            field_match = FIELD_RE.match(line.strip())
            if not field_match:
                continue
            key = field_match.group(1).strip().lower().replace(" ", "_")
            value = field_match.group(2).strip()
            if key in row:
                row[key] = value
        if not row["concern"]:
            row["concern"] = " ".join(
                line.strip() for line in block.splitlines() if line.strip() and not line.strip().startswith("-")
            )
        rows.append(row)
    return rows


def merge_rows(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    merged: dict[str, dict[str, str]] = {}
    for row in rows:
        key = row["id"] or f"{row['source_file']}:{row['concern'][:40]}"
        if key not in merged:
            merged[key] = row
            continue
        current = merged[key]
        reviewers = {
            item.strip()
            for item in (current.get("reviewers", "") + "," + row.get("reviewers", "")).split(",")
            if item.strip()
        }
        current["reviewers"] = ", ".join(sorted(reviewers))
        sources = {
            item.strip()
            for item in (current.get("source_file", "") + "," + row.get("source_file", "")).split(",")
            if item.strip()
        }
        current["source_file"] = ", ".join(sorted(sources))
        for field in CSV_FIELDS:
            if not current.get(field) and row.get(field):
                current[field] = row[field]
    return list(merged.values())


def collect_markdown(input_dir: Path) -> list[Path]:
    preferred = [
        "stage1_rigor_audit.md",
        "stage2_nmi_fit.md",
        "stage3_nmi_compliance.md",
        "review_r1.md",
        "review_r2.md",
        "review_r3.md",
        "stage4_blind_committee.md",
        "meta_review.md",
    ]
    files = [input_dir / name for name in preferred if (input_dir / name).is_file()]
    extras = sorted(
        path
        for path in input_dir.glob("*.md")
        if path.name not in preferred and path.is_file()
    )
    return files + extras


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, default=Path("review_outputs"))
    parser.add_argument("--output", type=Path, default=Path("review_outputs/concerns_table.csv"))
    args = parser.parse_args()

    if not args.input_dir.is_dir():
        print(f"Input directory not found: {args.input_dir}", file=sys.stderr)
        return 1

    rows: list[dict[str, str]] = []
    files = collect_markdown(args.input_dir)
    if not files:
        print(f"No Markdown reports found in {args.input_dir}", file=sys.stderr)
        return 1

    for path in files:
        rows.extend(parse_concerns(path))

    merged = merge_rows(rows)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS)
        writer.writeheader()
        for row in merged:
            writer.writerow({field: row.get(field, "") for field in CSV_FIELDS})

    print(f"wrote {args.output} ({len(merged)} concerns from {len(files)} files)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
