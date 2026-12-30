#!/usr/bin/env python3
"""Track review progress per work unit so an interrupted run can resume.

Commands:
  init      Plan a run and create run_state.json
  update    Change a unit's status, or add a unit with --add
  status    Print the progress table
  check     Validate that reports and units are complete
  resume    Invalidate stale units and list the work that remains
  assemble  Join finished unit files into one report
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

END_MARKER = "<!-- END OF REPORT -->"
STATUSES = ["pending", "running", "done", "interrupted", "failed", "skipped"]
FINISHED = {"done", "skipped"}
MAX_RETRIES = 2
RETRY_DELAYS = [60, 180]
MAX_SUBAGENTS = 6
MAX_CHUNK_KB = 30
KEPT = {"archive", "cache"}

PAPER = ["manuscript", "supplement"]
ALL = ["manuscript", "supplement", "bibliography", "code"]

# group -> (skill name, [(unit, output, deps)])
GROUPS = {
    "precheck": ("precheck", [("scripts", "work/precheck/summary.json", ALL)]),
    "rigor": ("nmi-rigor-code-auditor", [
        ("evidence", "work/rigor/evidence.md", PAPER),
        ("citations", "work/rigor/citations.md", ["manuscript", "bibliography"]),
        ("code", "work/rigor/code.md", PAPER + ["code"]),
        ("report", "rigor_code_audit.md", ALL),
    ]),
    "fit": ("nmi-fit-advocate", [("report", "nmi_fit.md", PAPER)]),
    "compliance": ("nmi-compliance-editor", [("report", "nmi_compliance.md", ALL)]),
    "committee": ("nmi-blind-committee", [
        ("r1", "review_r1.md", PAPER),
        ("r2", "review_r2.md", PAPER),
        ("r3", "review_r3.md", PAPER),
        ("summary", "blind_committee.md", ALL),
        ("meta", "meta_review.md", ALL),
    ]),
}
ALIASES = {skill: group for group, (skill, _) in GROUPS.items()}
WORKFLOWS = {
    "full-review": ["precheck", "rigor", "fit", "compliance", "committee"],
    "fit-prescreen": ["precheck", "fit", "compliance"],
    "revision-recheck": None,  # derived from open concerns
    "single": None,
    "custom": None,
}
# Files written by scripts inside a group; removed when that group is invalidated.
DERIVED = {"rigor/citations": ["work/rigor/citations.jsonl"]}
QUOTA_RE = re.compile(r"quota|billing|budget|insufficient|credit|payment|usage limit", re.I)


class StateError(Exception):
    pass


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def write_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp-write")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def load(path: Path) -> dict:
    if not path.is_file():
        raise StateError(f"No run state at {path}. Start one with `run_state.py init`.")
    return json.loads(path.read_text(encoding="utf-8"))


def save(path: Path, state: dict) -> None:
    state["updated_at"] = now()
    write_atomic(path, json.dumps(state, indent=2, ensure_ascii=False) + "\n")


def group_of(unit_id: str) -> str:
    return unit_id.split("/", 1)[0]


def is_report(unit: dict) -> bool:
    return "/" not in unit["output"] and unit["output"].endswith(".md")


def find(state: dict, unit_id: str) -> dict:
    for unit in state["units"]:
        if unit["id"] == unit_id:
            return unit
    raise StateError(f"Unknown unit '{unit_id}'. Known: {', '.join(u['id'] for u in state['units'])}")


def resolve_group(name: str) -> str:
    group = ALIASES.get(name, name)
    if not re.fullmatch(r"[a-z0-9-]+", group):
        raise StateError(f"Invalid skill name: {name}")
    return group


def new_unit(unit_id: str, output: str, deps: list[str]) -> dict:
    return {"id": unit_id, "status": "pending", "output": output, "deps": deps, "attempts": 0, "failures": 0}


def plan(group: str) -> list[dict]:
    if group in GROUPS:
        return [new_unit(f"{group}/{u}", out, list(deps)) for u, out, deps in GROUPS[group][1]]
    return [new_unit(f"{group}/report", group.replace("-", "_") + ".md", list(ALL))]


# ---------------------------------------------------------------- fingerprints

def file_hash(path: str) -> str:
    p = Path(path)
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else "missing"


def fingerprints(inputs: dict[str, list[str]]) -> dict[str, str]:
    result = {}
    for kind, files in inputs.items():
        digest = hashlib.sha256()
        for f in sorted(files):
            digest.update(f"{f}\0{file_hash(f)}\n".encode())
        result[kind] = digest.hexdigest()[:16]
    return result


def combined(prints: dict[str, str]) -> str:
    return hashlib.sha256(json.dumps(prints, sort_keys=True).encode()).hexdigest()[:16]


def manifest_inputs(manifest: Path) -> dict[str, list[str]]:
    if not manifest.is_file():
        return {}
    return json.loads(manifest.read_text(encoding="utf-8")).get("source_files", {})


def refresh_inputs(root: Path) -> None:
    """Re-prepare inputs when an original manuscript or bibliography file changed."""
    manifest = root / "inputs" / "manifest.json"
    if not manifest.is_file():
        return
    originals = json.loads(manifest.read_text(encoding="utf-8")).get("original_files", {})
    if all(file_hash(f)[:16] == h for f, h in originals.items()):
        return
    script = Path(__file__).resolve().parent / "prepare_inputs.py"
    result = subprocess.run([sys.executable, str(script), "--refresh", "--out", str(root)], capture_output=True, text=True)
    if result.returncode:
        raise StateError(f"Inputs changed but could not be re-prepared: {result.stderr.strip()}")
    changed = json.loads(manifest.read_text(encoding="utf-8")).get("changed_sections", [])
    print(f"Re-prepared inputs. Changed sections: {', '.join(changed) or 'none'}", file=sys.stderr)


def changed_inputs(state: dict, root: Path) -> list[str]:
    refresh_inputs(root)
    current_inputs = manifest_inputs(root / "inputs" / "manifest.json") or state.get("inputs", {})
    current = fingerprints(current_inputs)
    old = state.get("fingerprints", {})
    return sorted(k for k in set(old) | set(current) if old.get(k) != current.get(k))


# ---------------------------------------------------------------- validation

def header_fields(text: str) -> dict[str, list[str]]:
    """Parse `- key: value` fields, with indented children, from the Status section."""
    match = re.search(r"^##\s+Status\s*$(.*?)(?=^#{1,3}\s|\Z)", text, re.M | re.S)
    fields: dict[str, list[str]] = {}
    if not match:
        return fields
    key = None
    for line in match.group(1).splitlines():
        top = re.match(r"^-\s*\**([a-z_]+)\**\s*:\s*\**\s*(.*)$", line)
        if top and top.group(1) in fields:
            break
        if top:
            key = top.group(1)
            fields[key] = [top.group(2).strip()] if top.group(2).strip() else []
        elif key and re.match(r"^\s+(?:-|\d+\.)\s+\S", line):
            fields[key].append(re.sub(r"^\s+(?:-|\d+\.)\s+", "", line).strip())
    return fields


def report_problems(path: Path, require_complete: bool = True) -> list[str]:
    if not path.is_file():
        return [f"{path.name} is missing"]
    text = path.read_text(encoding="utf-8", errors="replace")
    problems = []
    if not text.rstrip().endswith(END_MARKER):
        problems.append(f"{path.name} lacks the final `{END_MARKER}` marker (possibly truncated)")
    fields = header_fields(text)
    if not fields:
        return problems + [f"{path.name} has no `## Status` section"]
    status = (fields.get("status") or [""])[0].strip("`").lower()
    if status not in {"complete", "partial"}:
        problems.append(f"{path.name}: `status` must be complete or partial")
    elif require_complete and status != "complete":
        problems.append(f"{path.name} is marked partial")
    for key in ("coverage", "top_blockers"):
        values = [v for v in fields.get(key, []) if v and not re.fullmatch(r"\[.*\]|.*:\s*(\[.*\]|N/N|N)?", v)]
        if not values:
            problems.append(f"{path.name}: `{key}` is empty")
    return problems


def output_problems(root: Path, unit: dict, path: Path | None = None) -> list[str]:
    path = path or root / unit["output"]
    if is_report(unit):
        return [p.replace(path.name, Path(unit["output"]).name) for p in report_problems(path)]
    if not path.is_file() or not path.read_text(encoding="utf-8", errors="replace").strip():
        return [f"{unit['output']} is missing or empty"]
    if path.suffix == ".json" or unit["output"].endswith(".json"):
        try:
            json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            return [f"{unit['output']} is not valid JSON"]
    return []


def group_problems(state: dict, root: Path, group: str) -> list[str]:
    units = [u for u in state["units"] if group_of(u["id"]) == group]
    if not units:
        return [f"no units planned for '{group}'"]
    problems = []
    for unit in units:
        if unit["status"] not in FINISHED:
            problems.append(f"{unit['id']} is {unit['status']}")
        elif unit["status"] == "done":
            problems += output_problems(root, unit)
    return problems


# ---------------------------------------------------------------- commands

def archive(root: Path, state_path: Path) -> Path:
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    target = root / "archive" / stamp
    n = 1
    while target.exists():
        n += 1
        target = root / "archive" / f"{stamp}_{n}"
    target.mkdir(parents=True)
    for item in root.iterdir():
        if item.name in KEPT:
            continue
        shutil.move(str(item), str(target / item.name))
    return target


def open_groups(csv_path: Path) -> list[str]:
    if not csv_path.is_file():
        return []
    with csv_path.open(encoding="utf-8", newline="") as handle:
        sources = {row.get("source", "") for row in csv.DictReader(handle) if row.get("status") in {"open", "needs-author"}}
    return [g for g in ("rigor", "fit", "compliance") if GROUPS[g][0] in sources]


def cmd_init(args) -> int:
    root = args.state.parent
    root.mkdir(parents=True, exist_ok=True)
    groups = [resolve_group(s.strip()) for s in (args.skills or "").split(",") if s.strip()]
    previous = None

    if args.workflow == "revision-recheck":
        if not groups:
            groups = open_groups(root / "concerns_table.csv")
            if not groups:
                raise StateError("No open concerns found in concerns_table.csv. Pass --skills or choose full-review.")
        groups = ["precheck"] + [g for g in groups if g != "precheck"]
    elif not groups:
        groups = WORKFLOWS[args.workflow]
        if groups is None:
            raise StateError(f"--workflow {args.workflow} needs --skills")
        groups = list(groups)
        if args.budget == "light" and "committee" in groups:
            groups.remove("committee")
    if args.budget == "light" and "committee" in groups:
        print("Note: the light budget normally omits the blind committee; running it because it was requested explicitly.")
    if args.workflow == "single" and len(groups) != 1:
        raise StateError("--workflow single takes exactly one skill")
    groups = list(dict.fromkeys(groups))
    if "committee" in groups:
        groups = [g for g in groups if g != "committee"] + ["committee"]

    has_old = args.state.exists() or any(root.glob("*.md"))
    if has_old:
        if not (args.archive or args.workflow == "revision-recheck"):
            raise StateError(f"{root} already holds review results. Use `resume` to continue, or `init --archive` to archive them and start over.")
        previous = archive(root, args.state)

    units = [unit for g in groups for unit in plan(g)]
    carried = []
    if previous and args.workflow == "revision-recheck":
        planned = {u["output"] for u in units}
        for old in sorted(previous.glob("*.md")):
            if old.name not in planned:
                shutil.copy2(old, root / old.name)
                carried.append(old.name)

    inputs = manifest_inputs(root / "inputs" / "manifest.json")
    if args.input and not inputs:
        inputs = {"manuscript": [str(p) for p in args.input]}
    prints = fingerprints(inputs)
    state = {
        "run_id": datetime.now().strftime("%Y%m%d_%H%M%S"),
        "workflow": args.workflow,
        "budget": args.budget,
        "created_at": now(),
        "previous_run": str(previous) if previous else None,
        "inputs": inputs,
        "fingerprints": prints,
        "input_fingerprint": combined(prints),
        "subagents": {"used": 0, "limit": args.max_subagents, "disabled": False},
        "carried_reports": carried,
        "units": units,
    }
    save(args.state, state)
    if previous:
        print(f"Archived previous results to {previous}")
    print(f"Planned {len(units)} units for {args.workflow} with budget '{args.budget}'.")
    print_status(state)
    return 0


def adopt_inputs(state: dict, root: Path) -> None:
    """Record fingerprints once inputs are prepared, before any review unit has finished."""
    inputs = manifest_inputs(root / "inputs" / "manifest.json")
    started = any(u["status"] == "done" and group_of(u["id"]) != "precheck" for u in state["units"])
    if inputs and not started and inputs != state.get("inputs"):
        state["inputs"] = inputs
        state["fingerprints"] = fingerprints(inputs)
        state["input_fingerprint"] = combined(state["fingerprints"])


def cmd_update(args) -> int:
    state = load(args.state)
    root = args.state.parent
    adopt_inputs(state, root)

    if args.add:
        if any(u["id"] == args.unit for u in state["units"]):
            raise StateError(f"Unit '{args.unit}' already exists")
        group, _, name = args.unit.partition("/")
        if not name:
            raise StateError("Unit ids have the form group/name")
        siblings = [u for u in state["units"] if group_of(u["id"]) == group]
        base = next((u for u in siblings if name.startswith(u["id"].split("/", 1)[1])), siblings[0] if siblings else None)
        deps = args.deps.split(",") if args.deps else list(base["deps"]) if base else list(ALL)
        unit = new_unit(args.unit, args.output or f"work/{group}/{name}.md", deps)
        index = len(state["units"])
        for i, u in enumerate(state["units"]):
            if group_of(u["id"]) == group:
                if is_report(u) and group != "committee":
                    index = i
                    break
                index = i + 1
        state["units"].insert(index, unit)
        if not args.status:
            save(args.state, state)
            print(f"{unit['id']}: pending -> {unit['output']}")
            return 0
    unit = find(state, args.unit)
    if not args.status:
        raise StateError("--status is required")
    if args.output:
        unit["output"] = args.output
    if args.deps:
        unit["deps"] = args.deps.split(",")

    message = ""
    if args.status == "running":
        if unit["status"] == "done" and not args.force:
            raise StateError(f"{unit['id']} is already done. Skip it, or pass --force to rerun.")
        if state.get("halted") and not args.force:
            raise StateError(f"Run is halted ({state['halted']}). Tell the user, then continue later with `resume`.")
        if unit["status"] == "failed" and not args.force:
            raise StateError(f"{unit['id']} failed after {unit['failures']} attempts. Stop and ask the user; pass --force only with their approval.")
        if args.subagent:
            sub = state["subagents"]
            if sub["disabled"] and not args.force:
                raise StateError("Subagents are disabled for this run after repeated failures. Ask the user how to proceed.")
            if sub["used"] >= sub["limit"] and not args.force:
                raise StateError(f"Subagent limit reached ({sub['used']}/{sub['limit']}). Ask the user how to proceed.")
            sub["used"] += 1
        if args.force:
            unit["failures"] = 0
            state.pop("halted", None)
        unit["attempts"] += 1
        unit["started_at"] = now()
        unit["_t0"] = time.time()
        unit.pop("error", None)

    elif args.status == "done":
        group = group_of(unit["id"])
        if is_report(unit) and not re.fullmatch(r"r\d", unit["id"].split("/", 1)[1]):
            open_units = [u["id"] for u in state["units"] if group_of(u["id"]) == group and not is_report(u) and u["status"] not in FINISHED]
            if group == "committee":
                open_units += [u["id"] for u in state["units"] if re.fullmatch(r"committee/r\d", u["id"]) and u["status"] != "done"]
            if open_units:
                raise StateError(f"Cannot mark {unit['id']} done; unfinished units: {', '.join(open_units)}")
        final = root / unit["output"]
        tmp = final.with_name(final.name + ".tmp")
        candidate = tmp if tmp.is_file() else final
        problems = output_problems(root, unit, candidate)
        if problems:
            raise StateError("Not marked done: " + "; ".join(problems))
        if candidate == tmp:
            os.replace(tmp, final)
        size_kb = final.stat().st_size / 1024
        if not is_report(unit) and size_kb > MAX_CHUNK_KB and final.suffix == ".md":
            message = f" (warning: {size_kb:.0f} KB exceeds the {MAX_CHUNK_KB} KB chunk guideline)"
        unit.pop("error", None)
        unit.pop("stale", None)

    elif args.status in {"interrupted", "failed"}:
        unit["error"] = args.error or "unspecified"
        unit["failures"] = unit.get("failures", 0) + 1
        if QUOTA_RE.search(unit["error"]):
            state["halted"] = unit["error"]
            message = "\nSTOP: quota or billing limit. Do not retry; tell the user and resume later."
        elif args.status == "failed" or unit["failures"] > MAX_RETRIES:
            args.status = "failed"
            state["subagents"]["disabled"] = True
            message = "\nSTOP: retries exhausted. Subagents are disabled for this run. Tell the user."
        else:
            delay = args.retry_after or RETRY_DELAYS[unit["failures"] - 1]
            message = f"\nRETRY {unit['failures']}/{MAX_RETRIES}: wait {delay} s, then retry one smaller unit."

    elif args.status == "skipped":
        if not args.reason:
            raise StateError("--status skipped needs --reason")
        unit["reason"] = args.reason

    if args.status != "running" and "_t0" in unit:
        unit["seconds"] = round(unit.get("seconds", 0) + time.time() - unit.pop("_t0"), 1)
        unit["finished_at"] = now()
    if args.usage:
        unit["usage"] = args.usage
    unit["status"] = args.status
    save(args.state, state)
    print(f"{unit['id']}: {unit['status']}{message}")
    return 0


def print_status(state: dict) -> None:
    units = state["units"]
    done = sum(u["status"] in FINISHED for u in units)
    sub = state["subagents"]
    print(f"run {state['run_id']} | {state['workflow']} | budget {state['budget']} | {done}/{len(units)} units finished | "
          f"subagents {sub['used']}/{sub['limit']}{' (disabled)' if sub['disabled'] else ''}")
    print("| unit | status | attempts | seconds | output | note |")
    print("|---|---|---|---|---|---|")
    for u in units:
        note = u.get("error") or u.get("reason") or (f"stale: {u['stale']}" if u.get("stale") else "") or u.get("usage", "")
        print(f"| {u['id']} | {u['status']} | {u['attempts']} | {u.get('seconds', '')} | {u['output']} | {note} |")
    if state.get("halted"):
        print(f"halted: {state['halted']}")
    remaining = [u["id"] for u in units if u["status"] not in FINISHED]
    print(f"next: {remaining[0]}" if remaining else "next: none (all units finished)")


def cmd_status(args) -> int:
    state = load(args.state)
    adopt_inputs(state, args.state.parent)
    if args.json:
        print(json.dumps(state, indent=2, ensure_ascii=False))
        return 0
    print_status(state)
    changed = changed_inputs(state, args.state.parent)
    if changed:
        print(f"WARNING: inputs changed since this run started: {', '.join(changed)}. Run `resume`.")
    return 0


def cmd_check(args) -> int:
    if args.file:
        problems = report_problems(args.file)
        print("\n".join(problems) if problems else f"OK: {args.file}")
        return 1 if problems else 0
    state = load(args.state)
    root = args.state.parent
    adopt_inputs(state, root)
    groups = [resolve_group(args.group)] if args.group else list(dict.fromkeys(group_of(u["id"]) for u in state["units"]))
    failed = False
    changed = set(changed_inputs(state, root))
    for group in groups:
        problems = group_problems(state, root, group)
        affected = sorted({d for u in state["units"] if group_of(u["id"]) == group and u["status"] == "done" for d in u["deps"]} & changed)
        if affected:
            problems.append(f"inputs changed: {', '.join(affected)}")
        failed |= bool(problems)
        print(f"{group}: {'INCOMPLETE' if problems else 'COMPLETE'}")
        for p in problems:
            print(f"  - {p}")
    return 1 if failed else 0


def cmd_resume(args) -> int:
    state = load(args.state)
    root = args.state.parent
    adopt_inputs(state, root)
    changed = set(changed_inputs(state, root))
    if changed and args.accept_changes:
        print(f"Keeping finished units despite changes in: {', '.join(sorted(changed))}")
    invalidated = []
    for unit in state["units"]:
        hit = sorted(changed & set(unit["deps"]))
        if hit and not args.accept_changes and unit["status"] != "pending":
            if unit["status"] == "skipped":
                continue
            out = root / unit["output"]
            if out.is_file():
                stale = root / "work" / "stale" / unit["output"]
                stale.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(out), str(stale))
            unit.update(status="pending", failures=0, stale=", ".join(hit))
            unit.pop("error", None)
            invalidated.append(unit["id"])
        elif unit["status"] in {"running", "interrupted"} or (unit["status"] == "failed" and args.force):
            unit.update(status="pending", failures=0)
        unit.pop("_t0", None)
    if changed and not args.accept_changes:
        for unit in state["units"]:
            for extra in DERIVED.get(unit["id"], []):
                if changed & set(unit["deps"]) and (root / extra).is_file():
                    (root / "work" / "stale").mkdir(parents=True, exist_ok=True)
                    shutil.move(str(root / extra), str(root / "work" / "stale" / Path(extra).name))
    if changed:
        state["inputs"] = manifest_inputs(root / "inputs" / "manifest.json") or state["inputs"]
        state["fingerprints"] = fingerprints(state["inputs"])
        state["input_fingerprint"] = combined(state["fingerprints"])
    state.pop("halted", None)
    if args.force:
        state["subagents"]["disabled"] = False
    if args.max_subagents:
        state["subagents"]["limit"] = args.max_subagents
    save(args.state, state)
    if invalidated:
        print(f"Invalidated because inputs changed ({', '.join(sorted(changed))}): {', '.join(invalidated)}")
        print("Earlier outputs were moved to work/stale/.")
    print_status(state)
    return 0


CONCERN_RE = re.compile(r"^###\s+CONCERN\s+(\S+)\s*$", re.M)


def cmd_assemble(args) -> int:
    state = load(args.state)
    root = args.state.parent
    adopt_inputs(state, root)
    group = resolve_group(args.group)
    units = [u for u in state["units"] if group_of(u["id"]) == group]
    report = next((u for u in units if is_report(u)), None)
    if not report:
        raise StateError(f"No report unit for '{group}'")
    parts = [u for u in units if not is_report(u) and u["output"].endswith(".md")]
    unfinished = [u["id"] for u in parts if u["status"] not in FINISHED]
    if unfinished and not args.partial:
        raise StateError(f"Unfinished units: {', '.join(unfinished)}. Use --partial to save an interim report.")
    if not args.header.is_file():
        raise StateError(f"Header file not found: {args.header}")

    header = args.header.read_text(encoding="utf-8").replace(END_MARKER, "").rstrip()
    chunks = [header]
    used = set(CONCERN_RE.findall(header))
    for unit in parts:
        if unit["status"] != "done":
            continue
        text = (root / unit["output"]).read_text(encoding="utf-8").replace(END_MARKER, "").strip()
        mapping = {}
        for cid in CONCERN_RE.findall(text):
            new = cid
            m = re.fullmatch(r"(.*?)(\d+)", cid)
            if cid in used and m:
                prefix, width = m.group(1), len(m.group(2))
                taken = [int(x[len(prefix):]) for x in used | set(CONCERN_RE.findall(text)) if x.startswith(prefix) and x[len(prefix):].isdigit()]
                new = f"{prefix}{max(taken) + 1:0{width}d}"
                mapping[cid] = new
            used.add(new)
        if mapping:
            pattern = re.compile(r"(?<![\w-])(" + "|".join(map(re.escape, mapping)) + r")(?![\w-])")
            text = pattern.sub(lambda mm: mapping[mm.group(1)], text)
            print(f"Renumbered duplicate IDs in {unit['id']}: " + ", ".join(f"{a}->{b}" for a, b in mapping.items()))
        chunks.append(text)
    if unfinished:
        chunks.append("## Unchecked units\n" + "\n".join(f"- {u}" for u in unfinished))
        chunks[0] = re.sub(r"^(-\s*\**status\**\s*:\s*\**\s*)complete", r"\1partial", chunks[0], flags=re.M)
    skipped = [u for u in parts if u["status"] == "skipped"]
    if skipped:
        chunks.append("## Skipped units\n" + "\n".join(f"- {u['id']}: {u.get('reason', '')}" for u in skipped))
    text = "\n\n".join(chunks) + f"\n\n{END_MARKER}\n"

    final = root / report["output"]
    tmp = final.with_name(final.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    problems = report_problems(tmp, require_complete=not args.partial)
    if problems:
        tmp.unlink()
        raise StateError("Report not written: " + "; ".join(p.replace(tmp.name, final.name) for p in problems))
    os.replace(tmp, final)
    complete = not unfinished and not report_problems(final)
    if complete:
        report["status"] = "done"
        report["attempts"] = max(report["attempts"], 1)
        report["finished_at"] = now()
        report.pop("stale", None)
        report.pop("error", None)
        save(args.state, state)
    print(f"wrote {final} ({'complete' if complete else 'partial'}, {len(text) // 1024} KB)")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--state", type=Path, default=Path("review_outputs/run_state.json"))
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("init")
    p.add_argument("--workflow", choices=list(WORKFLOWS), default="full-review")
    p.add_argument("--budget", choices=["light", "standard", "exhaustive"], default="standard")
    p.add_argument("--skills", help="Comma-separated skills or groups, e.g. rigor,fit")
    p.add_argument("--input", action="append", type=Path, help="Manuscript file to fingerprint when inputs are not prepared")
    p.add_argument("--archive", action="store_true", help="Archive existing results first")
    p.add_argument("--max-subagents", type=int, default=MAX_SUBAGENTS)
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("update")
    p.add_argument("unit")
    p.add_argument("--status", choices=STATUSES)
    p.add_argument("--add", action="store_true", help="Add a new unit")
    p.add_argument("--output")
    p.add_argument("--deps", help="Comma-separated input kinds: manuscript,supplement,bibliography,code")
    p.add_argument("--error")
    p.add_argument("--reason")
    p.add_argument("--retry-after", type=int)
    p.add_argument("--usage", help="Optional usage note, e.g. tokens")
    p.add_argument("--subagent", action="store_true", help="Count this start against the subagent limit")
    p.add_argument("--force", action="store_true", help="Override a guard; requires user approval")
    p.set_defaults(func=cmd_update)

    p = sub.add_parser("status")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("check")
    p.add_argument("--group")
    p.add_argument("--file", type=Path, help="Validate one report file only")
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("resume")
    p.add_argument("--accept-changes", action="store_true", help="Keep finished units although inputs changed")
    p.add_argument("--force", action="store_true", help="Retry failed units and re-enable subagents")
    p.add_argument("--max-subagents", type=int)
    p.set_defaults(func=cmd_resume)

    p = sub.add_parser("assemble")
    p.add_argument("--group", required=True)
    p.add_argument("--header", type=Path, required=True)
    p.add_argument("--partial", action="store_true")
    p.set_defaults(func=cmd_assemble)

    args = parser.parse_args()
    try:
        return args.func(args)
    except StateError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
