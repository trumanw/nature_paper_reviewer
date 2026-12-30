#!/usr/bin/env python3
"""Parse review Markdown concern blocks and write a tracking CSV."""

from __future__ import annotations

import argparse
import csv
import re
import sys
from pathlib import Path


CONCERN_HEADER = re.compile(r"^###\s+CONCERN\s+(\S+)\s*$", re.M)
NEXT_HEADING = re.compile(r"^#{1,3}\s", re.M)
FIELD_RE = re.compile(r"^-\s+\*\*([^*]+)\*\*:\s*(.*)$")
CSV_FIELDS = [
    "id",
    "source",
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
# Synthesis reports are merged last so the originating report wins on conflicts.
SYNTHESIS_FILES = ["blind_committee.md", "meta_review.md"]
# Reports written before `stage` was replaced by `source`.
LEGACY_STAGES = {
    "1": "nmi-rigor-code-auditor",
    "2": "nmi-fit-advocate",
    "3": "nmi-compliance-editor",
    "4": "nmi-blind-committee",
}


def parse_concerns(path: Path) -> list[dict[str, str]]:
    text = path.read_text(encoding="utf-8", errors="replace")
    rows: list[dict[str, str]] = []
    for match in CONCERN_HEADER.finditer(text):
        block = text[match.end() :]
        heading = NEXT_HEADING.search(block)
        if heading:
            block = block[: heading.start()]
        row = {field: "" for field in CSV_FIELDS}
        row["id"] = match.group(1).strip()
        row["source_file"] = path.name
        for line in block.splitlines():
            field_match = FIELD_RE.match(line.strip())
            if not field_match:
                continue
            key = field_match.group(1).strip().lower().replace(" ", "_")
            value = field_match.group(2).strip()
            if key == "stage" and not row["source"]:
                row["source"] = LEGACY_STAGES.get(value, value)
            elif key in row and key != "source_file" and value:
                row[key] = value
        if not row["concern"]:
            row["concern"] = " ".join(
                line.strip() for line in block.splitlines() if line.strip() and not line.strip().startswith("-")
            )
        rows.append(row)
    return rows


def union(first: str, second: str) -> str:
    items = {item.strip() for item in f"{first},{second}".split(",") if item.strip()}
    return ", ".join(sorted(items))


def merge_rows(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    merged: dict[str, dict[str, str]] = {}
    for row in rows:
        current = merged.get(row["id"])
        if current is None:
            merged[row["id"]] = row
            continue
        for field in ("reviewers", "source_file"):
            current[field] = union(current[field], row[field])
        for field in CSV_FIELDS:
            if not current[field] and row[field]:
                current[field] = row[field]
    for row in merged.values():
        row["status"] = row["status"] or "open"
    return list(merged.values())


def collect_markdown(input_dir: Path) -> list[Path]:
    files = [path for path in input_dir.glob("*.md") if path.is_file()]
    order = {name: index for index, name in enumerate(SYNTHESIS_FILES)}
    return sorted(files, key=lambda path: (order.get(path.name, -1), path.name))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, default=Path("review_outputs"))
    parser.add_argument("--output", type=Path, default=Path("review_outputs/concerns_table.csv"))
    args = parser.parse_args()

    if not args.input_dir.is_dir():
        print(f"Input directory not found: {args.input_dir}", file=sys.stderr)
        return 1

    files = collect_markdown(args.input_dir)
    if not files:
        print(f"No Markdown reports found in {args.input_dir}", file=sys.stderr)
        return 1

    rows: list[dict[str, str]] = []
    for path in files:
        rows.extend(parse_concerns(path))

    merged = merge_rows(rows)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS)
        writer.writeheader()
        writer.writerows(merged)

    print(f"wrote {args.output} ({len(merged)} concerns from {len(files)} files)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
