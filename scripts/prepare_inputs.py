#!/usr/bin/env python3
"""Prepare shared review inputs once and run the low-cost script checks.

Writes to <out>/inputs/:
  manuscript.md, supplement.md, sections/*.md, display_items.json,
  references.json, code_files.txt, manifest.json
and to <out>/work/precheck/: counts.json, anonymization.json, summary.json.
"""

from __future__ import annotations

import argparse
import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
COMPLIANCE = HERE.parent / "agents" / "nmi-compliance-editor" / "scripts"
sys.path[:0] = [str(HERE), str(COMPLIANCE)]

import count_manuscript as cm  # noqa: E402
import scan_anonymization as scan  # noqa: E402
import verify_citations as vc  # noqa: E402

CODE_SUFFIXES = {".py", ".r", ".jl", ".sh", ".c", ".cc", ".cpp", ".h", ".hpp", ".cu", ".m", ".rs", ".go", ".scala", ".ipynb"}
CONFIG_SUFFIXES = {".yaml", ".yml", ".toml", ".cfg", ".ini"}
CONFIG_JSON = re.compile(r"conf|hparam|hyper|param|args|setting", re.I)
MAX_CODE_KB = 512


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:16]


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def dump(path: Path, data) -> None:
    write(path, json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def extract(path: Path, target: Path) -> Path:
    """Convert PDF or DOCX into a text file that the parser can read."""
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        if shutil.which("pdftotext"):
            text = subprocess.run(["pdftotext", "-enc", "UTF-8", str(path), "-"], capture_output=True, text=True).stdout
        else:
            try:
                from pypdf import PdfReader
            except ImportError:
                raise SystemExit("Reading PDF needs `pdftotext` or `pip install pypdf`. Supply extracted text instead.")
            text = "\n\n".join(page.extract_text() or "" for page in PdfReader(str(path)).pages)
        target = target.with_suffix(".txt")
    elif suffix == ".docx":
        with zipfile.ZipFile(path) as z:
            xml = z.read("word/document.xml").decode("utf-8", "replace")
        paras = []
        for para in re.findall(r"<w:p[ >].*?</w:p>", xml, re.S):
            body = "".join(re.findall(r"<w:t[^>]*>([^<]*)</w:t>", para))
            if not body.strip():
                continue
            style = re.search(r'<w:pStyle w:val="(?:Heading|heading)(\d)"', para)
            body = body.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
            paras.append(("#" * (int(style.group(1)) + 1) + " " if style else "") + body)
        text = "\n\n".join(paras)
        target = target.with_suffix(".md")
    else:
        return path
    if len(text.strip()) < 500:
        raise SystemExit(f"Extracted almost no text from {path}. Ask for a text source.")
    write(target, text)
    return target


def load(path: Path, scratch: Path) -> dict:
    if not path.is_file():
        raise SystemExit(f"File not found: {path}")
    readable = extract(path, scratch)
    if readable.suffix.lower() not in cm.SUPPORTED:
        raise SystemExit(f"Unsupported input: {path}")
    doc = cm.load_document(readable)
    if readable != path:
        doc["files"] = [path]
        if path.suffix.lower() == ".pdf":
            doc["warnings"].append("text extracted from PDF; section splits and counts are approximate, so verify any count near a limit")
    return doc


def slug(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:40] or "section"


def section_text(section: dict) -> str:
    return f"## {section['title']}\n\n{section['text'].strip()}\n"


def is_code(path: Path) -> bool:
    suffix = path.suffix.lower()
    if suffix in CODE_SUFFIXES or suffix in CONFIG_SUFFIXES:
        return True
    return suffix == ".json" and bool(CONFIG_JSON.search(path.name) or any("conf" in p.lower() for p in path.parts[:-1]))


def code_files(patterns: list[str], exclude: list[str], limit: int) -> tuple[list[Path], list[str]]:
    excluded = scan.EXCLUDED_DIRS | {e.lower() for e in exclude}
    found: list[Path] = []
    warnings: list[str] = []
    for pattern in patterns:
        matches = [Path(m) for m in sorted(glob.glob(pattern, recursive=True))]
        if not matches:
            warnings.append(f"code path not found: {pattern}")
        for match in matches:
            if match.is_file():
                found.append(match)
                continue
            for folder, dirs, names in os.walk(match):
                dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d.lower() not in excluded)
                for name in sorted(names):
                    f = Path(folder) / name
                    if is_code(f) and f.stat().st_size <= MAX_CODE_KB * 1024:
                        found.append(f)
    found = list(dict.fromkeys(found))
    if len(found) > limit:
        warnings.append(f"{len(found)} code files found; only the first {limit} are listed. Narrow --code to the entry scripts and configs used by this manuscript.")
        found = found[:limit]
    return found, warnings


def citation_contexts(doc: dict) -> dict[str, list[str]]:
    contexts: dict[str, list[str]] = {}
    for section in doc["sections"]:
        if section["kind"] == "references":
            continue
        for sentence in re.split(r"(?<=[.!?])\s+(?=[A-Z\\])|\n\s*\n", section["text"]):
            keys = cm.cite_keys(sentence) if doc["format"] == "tex" else re.findall(r"@([\w:.-]*\w)", sentence)
            for key in keys:
                bucket = contexts.setdefault(key, [])
                if len(bucket) < 2:
                    bucket.append(f"[{section['title']}] " + " ".join(sentence.split())[:400])
    return contexts


def build_refs(doc: dict, extra_bibs: list[Path]) -> tuple[list[dict], list[str]]:
    warnings = []
    bibs = list(dict.fromkeys(doc["bib_files"] + extra_bibs))
    entries = {}
    for bib in bibs:
        for entry in vc.parse_bibtex(cm.read_text(bib)):
            entries[entry["key"]] = entry
    keys = doc["cite_keys"]
    if entries:
        if keys and "*" not in keys:
            refs = [entries[k] for k in keys if k in entries]
            missing = [k for k in keys if k not in entries]
            if missing:
                warnings.append("cited keys missing from the bibliography: " + ", ".join(missing))
        else:
            refs = list(entries.values())
    else:
        refs = [vc.parse_raw(r["key"], r["raw"]) for r in doc["references"]]
    contexts = citation_contexts(doc)
    for ref in refs:
        ref["contexts"] = contexts.get(ref["key"], [])
    return refs, warnings


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("manuscript", type=Path, nargs="?")
    p.add_argument("--supplement", type=Path, action="append", default=[])
    p.add_argument("--bib", type=Path, action="append", default=[])
    p.add_argument("--code", action="append", default=[], help="Code file, directory, or glob; repeatable")
    p.add_argument("--exclude", action="append", default=[], help="Directory name to skip when listing code")
    p.add_argument("--max-code-files", type=int, default=200)
    p.add_argument("--term", action="append", default=[], help="Author or lab name for the anonymization scan")
    p.add_argument("--out", type=Path, default=Path("review_outputs"))
    p.add_argument("--compare", type=Path, help="Earlier manifest.json; report changed sections")
    p.add_argument("--refresh", action="store_true", help="Reuse the arguments stored in the existing manifest")
    args = p.parse_args()

    inputs, pre = args.out / "inputs", args.out / "work" / "precheck"
    if args.refresh:
        old = json.loads((inputs / "manifest.json").read_text(encoding="utf-8"))["args"]
        args.manuscript = Path(old["manuscript"])
        args.supplement = [Path(x) for x in old["supplement"]]
        args.bib = [Path(x) for x in old["bib"]]
        args.code, args.exclude, args.term = old["code"], old["exclude"], old["term"]
        args.max_code_files = old["max_code_files"]
        args.compare = args.compare or inputs / "manifest.json"
    if not args.manuscript:
        p.error("manuscript is required")
    previous = json.loads(args.compare.read_text(encoding="utf-8")) if args.compare and args.compare.is_file() else None

    for bib in args.bib:
        if not bib.is_file():
            raise SystemExit(f"File not found: {bib}")
    doc = load(args.manuscript, inputs / "extracted_manuscript")
    if (inputs / "sections").is_dir():
        shutil.rmtree(inputs / "sections")
    (inputs / "sections").mkdir(parents=True)
    warnings = list(doc["warnings"])
    sections = ([{"title": "Abstract", "kind": "abstract", "text": doc["abstract"]}] if doc["abstract"].strip() else []) + doc["sections"]
    items = list(doc["display_items"])
    supp_files: list[Path] = []
    for n, path in enumerate(args.supplement):
        extra = load(path, inputs / f"extracted_supplement_{n}")
        warnings += extra["warnings"]
        supp_files += extra["files"]
        sections += [{**s, "kind": "supplement"} for s in extra["sections"] if s["kind"] != "references"]
        items += [{**i, "placement": "supplement"} for i in extra["display_items"]]
        doc["bib_files"] += extra["bib_files"]
        doc["cite_keys"] += [k for k in extra["cite_keys"] if k not in doc["cite_keys"]]

    listing, main_parts, supp_parts = [], [], []
    for n, s in enumerate(sections):
        if s["kind"] == "references":
            continue
        text = section_text(s)
        name = f"sections/{n:02d}-{slug(s['title'])}.md"
        write(inputs / name, text)
        listing.append({"title": s["title"], "kind": s["kind"], "file": name, "hash": sha(text.encode()),
                        "kb": round(len(text.encode()) / 1024, 1)})
        (supp_parts if s["kind"] == "supplement" else main_parts).append(text)
    write(inputs / "manuscript.md", "\n".join(main_parts))
    if supp_parts:
        write(inputs / "supplement.md", "\n".join(supp_parts))
    elif (inputs / "supplement.md").exists():
        (inputs / "supplement.md").unlink()

    refs, ref_warnings = build_refs(doc, args.bib)
    code, code_warnings = code_files(args.code, args.exclude, args.max_code_files)
    warnings += ref_warnings + code_warnings
    dump(inputs / "references.json", refs)
    dump(inputs / "display_items.json", items)
    write(inputs / "code_files.txt", "".join(f"{c}\n" for c in code))

    # Fingerprint the prepared content, so that editing only the bibliography
    # or an appendix does not invalidate work on the main text.
    prints_dir = inputs / "fingerprints"
    bib_core = [{k: v for k, v in r.items() if k != "contexts"} for r in refs]
    content = {"manuscript": "\n".join(main_parts), "supplement": "\n".join(supp_parts),
               "bibliography": json.dumps(bib_core, sort_keys=True)}
    for kind, text in content.items():
        write(prints_dir / kind, sha(text.encode()))
    source_files = {kind: [str(prints_dir / kind)] for kind in content}
    source_files["code"] = [str(c) for c in code]
    originals = {str(f): sha(f.read_bytes()) for f in dict.fromkeys(doc["files"] + supp_files + doc["bib_files"] + args.bib)}

    manifest = {
        "args": {"manuscript": str(args.manuscript), "supplement": [str(x) for x in args.supplement],
                 "bib": [str(x) for x in args.bib], "code": args.code, "exclude": args.exclude,
                 "term": args.term, "max_code_files": args.max_code_files},
        "source_files": source_files, "original_files": originals, "sections": listing,
        "references": len(refs), "code_files": len(code), "warnings": warnings,
    }
    if previous:
        before = {(s["kind"], s["title"]): s["hash"] for s in previous["sections"]}
        after = {(s["kind"], s["title"]): s["hash"] for s in listing}
        manifest["changed_sections"] = [s["file"] for s in listing if before.get((s["kind"], s["title"])) != s["hash"]]
        manifest["removed_sections"] = [t for k, t in before if (k, t) not in after]
    dump(inputs / "manifest.json", manifest)

    counts = cm.count(doc)
    counts["file"] = str(args.manuscript)
    if refs and not counts["references"]:
        counts["references"] = len(refs)
        counts["flags"]["references_over_guideline"] = len(refs) > cm.LIMITS["references_guideline"]
        counts["warnings"] = [w for w in counts["warnings"] if w != "no references found"]
    dump(pre / "counts.json", counts)
    scan_cmd = [sys.executable, str(COMPLIANCE / "scan_anonymization.py"), str(inputs / "manuscript.md"),
                "--files-from", str(inputs / "code_files.txt"), "--output", str(pre / "anonymization.json"), "--max-findings", "1"]
    if supp_parts:
        scan_cmd.insert(3, str(inputs / "supplement.md"))
    if doc["format"] == "tex":
        scan_cmd.insert(3, str(args.manuscript))  # includes the title block and preamble
    for term in args.term:
        scan_cmd += ["--term", term]
    anon_path = pre / "anonymization.json"
    anon_path.unlink(missing_ok=True)
    result = subprocess.run(scan_cmd, capture_output=True, text=True, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    if result.returncode:
        warnings.append(f"anonymization scan failed: {result.stderr.strip()}")
    anon = json.loads(anon_path.read_text(encoding="utf-8")) if anon_path.is_file() else {}

    summary = {
        "counts": {k: v for k, v in counts.items() if k not in {"sections", "limits", "warnings", "file"}},
        "anonymization": {"distinct_findings": anon.get("distinct_findings"), "by_kind": anon.get("by_kind", {}),
                          "top": [f"[{f['kind']}] {f['match']} (x{f['count']}) {f['file']}:{f['line']}" for f in anon.get("findings", [])[:20]]},
        "references": len(refs), "code_files": len(code), "sections": len(listing),
        "warnings": list(dict.fromkeys(warnings + counts["warnings"])),
    }
    if previous:
        summary["changed_sections"] = manifest["changed_sections"]
    dump(pre / "summary.json", summary)

    print(f"Prepared {inputs}: {len(listing)} sections, {len(items)} display items, {len(refs)} references, {len(code)} code files")
    print(cm.render({**counts, "warnings": summary["warnings"]}))
    print(f"anonymization candidates: {anon.get('distinct_findings', 'n/a')} {anon.get('by_kind', '')}")
    print(f"summary: {pre / 'summary.json'}")
    for s in listing:
        print(f"  {s['file']} [{s['kind']}, {s['kb']} KB]")
    if previous:
        print("changed sections: " + (", ".join(manifest["changed_sections"]) or "none"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
