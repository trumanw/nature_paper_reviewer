#!/usr/bin/env python3
"""Parse review Markdown concern blocks and write a tracking CSV."""

from __future__ import annotations

import argparse
import csv
import json
import os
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
BLOCKER_FIELDS = ["id", "source", "severity", "category", "location", "status", "reviewers", "concern"]
SEVERITY_ORDER = {"critical": 0, "major": 1, "minor": 2}
# Synthesis reports are merged last so the originating report wins on conflicts.
SYNTHESIS_FILES = ["blind_committee.md", "meta_review.md"]
# The report that owns each source's concerns wins when an ID appears in several reports.
OWNER_FILES = {
    "nmi-rigor-code-auditor": "rigor_code_audit.md",
    "nmi-fit-advocate": "nmi_fit.md",
    "nmi-compliance-editor": "nmi_compliance.md",
}
PREFIX_SOURCES = {"RIGOR": "nmi-rigor-code-auditor", "FIT": "nmi-fit-advocate", "COMP": "nmi-compliance-editor"}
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
                line.strip() for line in block.splitlines()
                if line.strip() and not line.strip().startswith(("-", "<!--"))
            )
        rows.append(row)
    return rows


def union(first: str, second: str) -> str:
    items = {item.strip() for item in f"{first},{second}".split(",") if item.strip()}
    return ", ".join(sorted(items))


def is_owner(row: dict[str, str]) -> bool:
    name = row["source_file"]
    reviewer = re.match(r"R(\d)-", row["id"])
    if reviewer:
        return name == f"review_r{reviewer.group(1)}.md"
    if row["id"].startswith("META-"):
        return name == "meta_review.md"
    source = PREFIX_SOURCES.get(row["id"].split("-", 1)[0], row["source"])
    owner = OWNER_FILES.get(source)
    if owner:
        return name == owner or name.startswith(f"work/{'rigor' if source == 'nmi-rigor-code-auditor' else ''}/")
    return name == source.replace("-", "_") + ".md"


def merge_rows(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    merged: dict[str, dict[str, str]] = {}
    order = list(dict.fromkeys(row["id"] for row in rows))
    for row in sorted(rows, key=lambda r: not is_owner(r)):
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
    return [merged[cid] for cid in order]


def collect_run(state_path: Path) -> list[Path]:
    """Reports of one run. Finished work units stand in for a report not yet assembled."""
    state = json.loads(state_path.read_text(encoding="utf-8"))
    root = state_path.parent
    files = [root / name for name in state.get("carried_reports", []) if (root / name).is_file()]
    groups: dict[str, list[dict]] = {}
    for unit in state["units"]:
        groups.setdefault(unit["id"].split("/", 1)[0], []).append(unit)
    for units in groups.values():
        reports = [u for u in units if "/" not in u["output"] and u["output"].endswith(".md")]
        files += [root / u["output"] for u in reports if (root / u["output"]).is_file()]
        if not any((root / u["output"]).is_file() for u in reports):
            for u in units:
                if u not in reports and u["status"] == "done" and u["output"].endswith(".md") and (root / u["output"]).is_file():
                    files.append(root / u["output"])
    order = {name: index for index, name in enumerate(SYNTHESIS_FILES)}
    return sorted(files, key=lambda path: order.get(path.name, -1))


def collect_markdown(input_dir: Path) -> list[Path]:
    files = [path for path in input_dir.glob("*.md") if path.is_file()]
    order = {name: index for index, name in enumerate(SYNTHESIS_FILES)}
    return sorted(files, key=lambda path: (order.get(path.name, -1), path.name))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, default=Path("review_outputs"))
    parser.add_argument("--output", type=Path, help="Default: concerns_table.csv, or blockers.csv with --blockers-only")
    parser.add_argument("--run-state", type=Path, help="Export only reports belonging to this run_state.json")
    parser.add_argument("--blockers-only", action="store_true", help="Compact list of unresolved blocking or critical concerns")
    args = parser.parse_args()

    if args.run_state:
        if not args.run_state.is_file():
            print(f"Run state not found: {args.run_state}", file=sys.stderr)
            return 1
        base = args.run_state.parent
        files = collect_run(args.run_state)
    else:
        base = args.input_dir
        if not base.is_dir():
            print(f"Input directory not found: {base}", file=sys.stderr)
            return 1
        files = collect_markdown(base)
    if not files and not args.run_state:
        print(f"No Markdown reports found in {base}", file=sys.stderr)
        return 1

    rows: list[dict[str, str]] = []
    for path in files:
        parsed = parse_concerns(path)
        for row in parsed:
            row["source_file"] = path.relative_to(base).as_posix()
        rows.extend(parsed)

    merged = merge_rows(rows)
    fields, default_name = CSV_FIELDS, "concerns_table.csv"
    if args.blockers_only:
        merged = [r for r in merged if r["status"] in {"open", "needs-author"}
                  and (r["blocking"].lower() == "yes" or r["severity"].lower() == "critical")]
        merged.sort(key=lambda r: SEVERITY_ORDER.get(r["severity"].lower(), 3))
        fields, default_name = BLOCKER_FIELDS, "blockers.csv"

    output = args.output or base / default_name
    output.parent.mkdir(parents=True, exist_ok=True)
    tmp = output.with_name(output.name + ".tmp")
    with tmp.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(merged)
    os.replace(tmp, output)

    print(f"wrote {output} ({len(merged)} concerns from {len(files)} files)")
    if args.blockers_only:
        for row in merged[:20]:
            print(f"- {row['id']} [{row['severity']}] {row['concern']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
