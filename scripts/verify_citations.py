#!/usr/bin/env python3
"""Check bibliographic metadata against Crossref, arXiv, and OpenAlex.

Only public bibliographic fields (title, first author, DOI, arXiv ID) are sent.
Each result is appended to a JSONL file as soon as it is known, so a rerun
continues where the last one stopped. The script never assigns `hallucinated`.

  verify_citations.py refs.json --output citations.jsonl
  verify_citations.py --output citations.jsonl --summary
  verify_citations.py --output citations.jsonl --record KEY --status verified --source URL
"""

from __future__ import annotations

import argparse
import difflib
import hashlib
import html
import json
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

STATUSES = ["verified", "metadata-mismatch", "claim-mismatch", "not-found", "hallucinated", "unchecked"]
USER_AGENT = "nature-paper-reviewer/1.0 (bibliographic metadata check)"
DELAYS = {"crossref": 0.5, "openalex": 0.3, "arxiv": 3.0}
MAX_CONSECUTIVE_FAILURES = 3
TITLE_MATCH = 0.90
TITLE_NEAR = 0.75


# ---------------------------------------------------------------- parsing

def clean(value: str) -> str:
    value = html.unescape(re.sub(r"<[^>]+>", "", value or ""))
    value = re.sub(r"\\[`'^\"~=.uvHc]\{?\\?([a-zA-Z])\}?", r"\1", value)
    value = re.sub(r"\\[a-zA-Z]+\s*", " ", value)
    value = re.sub(r"[{}$\\]", "", value)
    return " ".join(value.split())


def norm(value: str) -> str:
    value = unicodedata.normalize("NFKD", clean(value))
    value = "".join(c for c in value if not unicodedata.combining(c)).lower()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", value).split())


def surname(author: str) -> str:
    author = clean(author)
    if "," in author:
        return author.split(",")[0].strip()
    parts = author.split()
    return parts[-1] if parts else ""


def arxiv_id(text: str) -> str:
    m = re.search(r"(?:arxiv(?:\.org/(?:abs|pdf)/|[.:/\s]*|\s*preprint\s*(?:arxiv)?)[\s:]*)(\d{4}\.\d{4,5})", text or "", re.I)
    return m.group(1) if m else ""


def find_doi(text: str) -> str:
    m = re.search(r"\b(10\.\d{4,9}/[^\s\"<>{}]+)", text or "")
    return m.group(1).rstrip(".,;)") if m else ""


def parse_bib_fields(body: str) -> dict[str, str]:
    fields, i = {}, 0
    pattern = re.compile(r"\s*,?\s*([\w-]+)\s*=\s*")
    while True:
        m = pattern.match(body, i)
        if not m:
            return fields
        i = m.end()
        values = []
        while i < len(body):
            if body[i] == "{":
                depth, j = 1, i + 1
                while j < len(body) and depth:
                    depth += {"{": 1, "}": -1}.get(body[j], 0)
                    j += 1
                values.append(body[i + 1:j - 1])
                i = j
            elif body[i] == '"':
                j = i + 1
                while j < len(body) and (body[j] != '"' or body[j - 1] == "\\"):
                    j += 1
                values.append(body[i + 1:j])
                i = j + 1
            else:
                v = re.match(r"[^,}\s#]+", body[i:])
                if not v:
                    break
                values.append(v.group(0))
                i += v.end()
            concat = re.match(r"\s*#\s*", body[i:])
            if not concat:
                break
            i += concat.end()
        fields[m.group(1).lower()] = "".join(values)


def parse_bibtex(text: str) -> list[dict]:
    entries = []
    for m in re.finditer(r"@(\w+)\s*\{\s*([^,\s]+)\s*,", text):
        kind = m.group(1).lower()
        if kind in {"comment", "string", "preamble"}:
            continue
        depth, j = 1, m.end()
        while j < len(text) and depth:
            depth += {"{": 1, "}": -1}.get(text[j], 0)
            j += 1
        f = parse_bib_fields(text[m.end():j - 1])
        blob = " ".join(f.get(k, "") for k in ("journal", "eprint", "url", "note", "howpublished", "doi", "booktitle"))
        eprint = f.get("eprint", "").strip()
        aid = eprint if re.fullmatch(r"\d{4}\.\d{4,5}(v\d+)?", eprint) else arxiv_id(blob)
        year = re.search(r"(19|20)\d{2}", f.get("year", f.get("date", "")))
        entries.append({
            "key": m.group(2), "type": kind, "title": clean(f.get("title", "")),
            "authors": [clean(a) for a in re.split(r"\s+and\s+", f.get("author", "")) if a.strip() and a.strip() != "others"],
            "year": int(year.group(0)) if year else None,
            "venue": clean(f.get("journal", f.get("booktitle", f.get("publisher", "")))),
            "doi": find_doi(f.get("doi", "")) or find_doi(f.get("url", "")),
            "arxiv": re.sub(r"v\d+$", "", aid),
        })
    return entries


def parse_raw(key: str, raw: str) -> dict:
    """Best-effort parse of a free-text reference."""
    raw = re.sub(r"\\newblock", " ", raw)
    text = clean(re.sub(r"[*_]{1,2}", "", raw))
    years = re.findall(r"\b((?:19|20)\d{2})\b", text)
    title = ""
    quoted = re.search(r"[\"“]([^\"”]{12,})[\"”]", text)
    if quoted:
        title = quoted.group(1).strip(" .,")
    else:
        after_year = re.search(r"\((?:19|20)\d{2}[a-z]?\)\.?\s*(.+?[.?!])(?:\s|$)", text)
        if after_year:
            title = after_year.group(1).rstrip(".")
        else:
            parts = [p.strip() for p in re.split(r"(?<=[a-z0-9)?!])\.\s+|(?<=[?!])\s+", text)]
            candidates = [p for p in parts[1:3] if len(p.split()) >= 3]
            title = candidates[0].rstrip(".") if candidates else ""
    first = re.split(r",|\band\b|&|\.\s", text, maxsplit=1)[0]
    return {"key": key, "type": "raw", "title": title, "authors": [first] if first else [],
            "year": int(years[-1]) if years else None, "venue": "", "doi": find_doi(raw),
            "arxiv": arxiv_id(raw), "raw": text}


def load_refs(path: Path) -> list[dict]:
    text = path.read_text(encoding="utf-8", errors="replace")
    if path.suffix.lower() == ".bib":
        return parse_bibtex(text)
    refs = json.loads(text)
    return [r if r.get("title") or not r.get("raw") else {**r, **parse_raw(r["key"], r["raw"])} for r in refs]


# ---------------------------------------------------------------- lookup

class LookupError_(Exception):
    pass


class Client:
    def __init__(self, timeout: float = 15, mailto: str = ""):
        self.timeout, self.mailto, self.last = timeout, mailto, {}
        self.down: Counter = Counter()

    def get(self, source: str, url: str) -> bytes | None:
        """Return the body, None for HTTP 404, or raise LookupError_."""
        if self.down[source] >= MAX_CONSECUTIVE_FAILURES:
            raise LookupError_(f"{source}: disabled after repeated failures")
        wait = DELAYS[source] - (time.time() - self.last.get(source, 0))
        if wait > 0:
            time.sleep(wait)
        error = ""
        for attempt in range(2):
            self.last[source] = time.time()
            try:
                req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    self.down[source] = 0
                    return resp.read()
            except urllib.error.HTTPError as exc:
                if exc.code == 404:
                    self.down[source] = 0
                    return None
                error = f"HTTP {exc.code}"
                if exc.code not in (429, 500, 502, 503, 504):
                    break
                retry = exc.headers.get("Retry-After", "")
                delay = int(retry) if retry.isdigit() else 5
                if delay > 30:
                    break
            except (urllib.error.URLError, OSError) as exc:
                error, delay = str(getattr(exc, "reason", exc)), 3
            if attempt == 0:
                time.sleep(delay)
        self.down[source] += 1
        raise LookupError_(f"{source}: {error}")

    def get_json(self, source: str, url: str):
        body = self.get(source, url)
        if body is None:
            return None
        try:
            return json.loads(body)
        except ValueError:
            raise LookupError_(f"{source}: invalid response")


def crossref_item(item: dict) -> dict:
    parts = (item.get("issued") or item.get("published") or {}).get("date-parts") or [[None]]
    title = (item.get("title") or [""])[0]
    sub = (item.get("subtitle") or [""])[0]
    return {"source": "crossref", "title": clean(title), "alt_title": clean(f"{title}: {sub}") if sub else "",
            "authors": [a.get("family") or a.get("name", "") for a in item.get("author", [])],
            "year": parts[0][0], "venue": clean((item.get("container-title") or [""])[0]),
            "url": f"https://doi.org/{item['DOI']}" if item.get("DOI") else ""}


def crossref(client: Client, ref: dict) -> list[dict]:
    mail = f"&mailto={urllib.parse.quote(client.mailto)}" if client.mailto else ""
    if ref.get("doi"):
        data = client.get_json("crossref", f"https://api.crossref.org/works/{urllib.parse.quote(ref['doi'])}?{mail[1:]}")
        if data:
            return [{**crossref_item(data["message"]), "by_id": True}]
    query = ref.get("raw") or " ".join([ref["title"]] + [surname(a) for a in ref.get("authors", [])[:1]])
    data = client.get_json("crossref", f"https://api.crossref.org/works?rows=5&select=DOI,title,subtitle,author,issued,container-title&query.bibliographic={urllib.parse.quote(query[:300])}{mail}")
    return [crossref_item(i) for i in (data or {}).get("message", {}).get("items", [])]


def openalex(client: Client, ref: dict) -> list[dict]:
    if not ref.get("title"):
        return []
    mail = f"&mailto={urllib.parse.quote(client.mailto)}" if client.mailto else ""
    data = client.get_json("openalex", f"https://api.openalex.org/works?per-page=5&select=id,doi,title,authorships,publication_year,primary_location&search={urllib.parse.quote(norm(ref['title'])[:250])}{mail}")
    out = []
    for w in (data or {}).get("results", []):
        loc = (w.get("primary_location") or {}).get("source") or {}
        out.append({"source": "openalex", "title": clean(w.get("title") or ""), "alt_title": "",
                    "authors": [surname(a["author"].get("display_name", "")) for a in w.get("authorships", [])],
                    "year": w.get("publication_year"), "venue": loc.get("display_name") or "",
                    "url": w.get("doi") or w.get("id", "")})
    return out


def arxiv(client: Client, ref: dict) -> list[dict]:
    if ref.get("arxiv"):
        query = f"id_list={ref['arxiv']}"
    elif ref.get("title"):
        words = [w for w in norm(ref["title"]).split() if len(w) > 2][:10]
        if not words:
            return []
        query = "max_results=5&search_query=" + urllib.parse.quote(" AND ".join(f"ti:{w}" for w in words))
    else:
        return []
    body = client.get("arxiv", f"https://export.arxiv.org/api/query?{query}")
    if body is None:
        return []
    ns = {"a": "http://www.w3.org/2005/Atom", "x": "http://arxiv.org/schemas/atom"}
    try:
        root = ET.fromstring(body)
    except ET.ParseError:
        raise LookupError_("arxiv: invalid response")
    out = []
    for e in root.findall("a:entry", ns):
        url = e.findtext("a:id", "", ns)
        if "/abs/" not in url:
            continue
        year = e.findtext("a:published", "", ns)[:4]
        out.append({"source": "arxiv", "title": clean(e.findtext("a:title", "", ns)), "alt_title": "",
                    "authors": [surname(a.findtext("a:name", "", ns)) for a in e.findall("a:author", ns)],
                    "year": int(year) if year.isdigit() else None,
                    "venue": clean(e.findtext("x:journal_ref", "", ns)) or "arXiv",
                    "url": url, "by_id": bool(ref.get("arxiv"))})
    return out


SOURCES = {"openalex": openalex, "crossref": crossref, "arxiv": arxiv}


# ---------------------------------------------------------------- matching

def similarity(ref: dict, cand: dict) -> float:
    best = 0.0
    for title in filter(None, (cand["title"], cand.get("alt_title"))):
        t = norm(title)
        if ref.get("title"):
            best = max(best, difflib.SequenceMatcher(None, norm(ref["title"]), t).ratio())
        if ref.get("raw") and len(t) > 15 and t in norm(ref["raw"]):
            best = 1.0
    return best


def differences(ref: dict, cand: dict, score: float) -> list[str]:
    diffs = []
    if score < TITLE_MATCH and (ref.get("title") or ref.get("raw")):
        diffs.append(f"title differs (similarity {score:.2f})")
    if ref.get("year") and cand.get("year"):
        # Preprints often precede publication, so allow a wider gap for arXiv records.
        gap = ref["year"] - cand["year"]
        allowed = (-1, 2) if cand["source"] == "arxiv" else (-1, 1)
        if not allowed[0] <= gap <= allowed[1]:
            diffs.append(f"year {ref['year']} vs {cand['year']}")
    theirs = [norm(a) for a in cand.get("authors", []) if a]
    if theirs and ref.get("raw"):
        raw = f" {norm(ref['raw'])} "
        if not any(f" {a.split()[-1]} " in raw for a in theirs[:3] if a):
            diffs.append(f"authors differ (source first author: {cand['authors'][0]})")
    elif theirs and ref.get("authors"):
        mine = norm(surname(ref["authors"][0])).split()
        if mine and not any(mine[-1] in a.split() for a in theirs):
            diffs.append(f"first author {surname(ref['authors'][0])} vs {cand['authors'][0]}")
    return diffs


def check(client: Client, ref: dict, sources: list[str]) -> dict:
    record = {"key": ref["key"], "title": ref.get("title") or ref.get("raw", "")[:120], "checked_by": "script"}
    if not (ref.get("title") or ref.get("doi") or ref.get("arxiv") or ref.get("raw")):
        return {**record, "status": "unchecked", "note": "no title or identifier to look up"}
    first = "arxiv" if ref.get("arxiv") else "crossref" if ref.get("doi") or not ref.get("title") else ""
    order = [first] + [s for s in sources if s != first] if first in sources else sources
    checked, errors, best = [], [], None
    for name in order:
        try:
            candidates = SOURCES[name](client, ref)
        except LookupError_ as exc:
            errors.append(str(exc))
            continue
        if name == "crossref" or ref.get("title") or (name == "arxiv" and ref.get("arxiv")):
            checked.append(name)
        for cand in candidates:
            score = similarity(ref, cand)
            if score < TITLE_NEAR and not cand.get("by_id"):
                continue
            diffs = differences(ref, cand, score)
            rank = (-len(diffs), score)
            if best is None or rank > best[0]:
                best = (rank, cand, diffs)
        if best and not best[2]:
            break
    record["sources_checked"] = checked
    if best:
        _, cand, diffs = best
        record["match"] = {k: cand[k] for k in ("source", "title", "year", "venue", "url")}
        record["match"]["first_author"] = cand["authors"][0] if cand["authors"] else ""
        if not diffs:
            return {**record, "status": "verified"}
        return {**record, "status": "metadata-mismatch", "note": "; ".join(diffs)}
    if errors or len(checked) < 2:
        return {**record, "status": "unchecked", "note": "; ".join(errors) or "fewer than two sources searched"}
    if ref.get("raw") and not ref.get("title"):
        return {**record, "status": "unchecked", "note": "could not parse a title from the reference"}
    return {**record, "status": "not-found", "note": "no match in " + ", ".join(checked)}


# ---------------------------------------------------------------- storage

def read_records(path: Path) -> dict[str, dict]:
    records: dict[str, dict] = {}
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                rec = json.loads(line)
            except ValueError:
                continue  # a line cut off by an interruption
            records[rec["key"]] = rec
    return records


def append(path: Path, record: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    prefix = ""
    if path.is_file() and path.stat().st_size and not path.read_bytes().endswith(b"\n"):
        prefix = "\n"
    with path.open("a", encoding="utf-8") as handle:
        handle.write(prefix + json.dumps(record, ensure_ascii=False) + "\n")


def cache_key(ref: dict) -> str:
    core = {k: ref.get(k) for k in ("title", "authors", "year", "doi", "arxiv", "raw")}
    return hashlib.sha256(json.dumps(core, sort_keys=True).encode()).hexdigest()[:20]


def summary(records: dict[str, dict], total: int | None = None) -> str:
    counts = Counter(r["status"] for r in records.values())
    total = max(total or 0, len(records))
    checked = len(records) - counts["unchecked"]
    lines = [f"citations checked: {checked}/{total}",
             "  " + ", ".join(f"{s}={counts[s]}" for s in STATUSES if counts[s])]
    claims = sum(1 for r in records.values() if r.get("claim_checked"))
    lines.append(f"claims checked: {claims}/{total}")
    waiting: dict[str, list[str]] = {}
    for r in records.values():
        if r["status"] == "unchecked":
            waiting.setdefault(r.get("note", ""), []).append(r["key"])
        elif r["status"] != "verified":
            url = r.get("match", {}).get("url") or r.get("source", "")
            lines.append(f"- [{r['status']}] {r['key']}: {r.get('title', '')[:90]} | {r.get('note', '')} {url}".rstrip())
    for note, keys in waiting.items():
        shown = ", ".join(keys[:15]) + (f", ... (+{len(keys) - 15})" if len(keys) > 15 else "")
        lines.append(f"- [unchecked] {len(keys)} ({note}): {shown}")
    return "\n".join(lines)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("refs", nargs="?", type=Path, help="references.json from prepare_inputs.py, or a .bib file")
    p.add_argument("--output", type=Path, default=Path("review_outputs/work/rigor/citations.jsonl"))
    p.add_argument("--cache", type=Path, default=Path("review_outputs/cache/citations.json"))
    p.add_argument("--sources", default="openalex,crossref,arxiv")
    p.add_argument("--keys", help="Only check these comma-separated keys")
    p.add_argument("--limit", type=int, default=0, help="Stop after this many new lookups")
    p.add_argument("--max-seconds", type=int, default=0, help="Stop starting lookups after this many seconds")
    p.add_argument("--mailto", default="", help="Optional contact email for the Crossref/OpenAlex polite pool")
    p.add_argument("--offline", action="store_true", help="Use the cache only; mark the rest unchecked")
    p.add_argument("--summary", action="store_true")
    p.add_argument("--record", metavar="KEY", help="Record a manual result for KEY")
    p.add_argument("--status", choices=STATUSES)
    p.add_argument("--source", default="", help="URL or identifier that supports a manual result")
    p.add_argument("--note", default="")
    p.add_argument("--claim-checked", action="store_true", help="The cited claim was compared with the source")
    args = p.parse_args()

    records = read_records(args.output)
    refs = []
    if args.refs:
        if not args.refs.is_file():
            print(f"File not found: {args.refs}", file=sys.stderr)
            return 1
        refs = load_refs(args.refs)

    if args.record:
        if not args.status:
            p.error("--record needs --status")
        old = records.get(args.record) or next(({"key": r["key"], "title": r.get("title", "")} for r in refs if r["key"] == args.record), {"key": args.record})
        source = args.source or old.get("source") or old.get("match", {}).get("url", "")
        if args.status in {"verified", "metadata-mismatch", "claim-mismatch"} and not source:
            p.error(f"--status {args.status} needs --source")
        if args.status in {"hallucinated", "not-found"} and not args.note:
            p.error(f"--status {args.status} needs --note describing the evidence")
        rec = {**old, "status": args.status, "checked_by": "model", "source": source, "note": args.note}
        rec["claim_checked"] = args.claim_checked or args.status == "claim-mismatch" or old.get("claim_checked", False)
        append(args.output, rec)
        print(f"{args.record}: {args.status}")
        return 0
    if args.summary:
        print(summary(records, len(refs)))
        return 0
    if not args.refs:
        p.error("refs is required")

    sources = [s.strip() for s in args.sources.split(",") if s.strip()]
    unknown = [s for s in sources if s not in SOURCES]
    if unknown:
        p.error(f"unknown sources: {', '.join(unknown)}")
    wanted = set(args.keys.split(",")) if args.keys else None
    cache = json.loads(args.cache.read_text(encoding="utf-8")) if args.cache.is_file() else {}
    client = Client(mailto=args.mailto)
    lookups = failures = 0
    started = time.time()
    stopped = ""
    for ref in refs:
        key = ref["key"]
        if wanted and key not in wanted:
            continue
        old = records.get(key)
        if old and old["status"] != "unchecked":
            continue
        ck = cache_key(ref)
        if ck in cache:
            rec = {**cache[ck], "key": key}
        elif args.offline or stopped or (args.limit and lookups >= args.limit) or (args.max_seconds and time.time() - started > args.max_seconds):
            if old:
                continue
            rec = {"key": key, "title": ref.get("title") or ref.get("raw", "")[:120], "checked_by": "script",
                   "status": "unchecked", "note": stopped or ("offline" if args.offline else "deferred to a later batch")}
        else:
            lookups += 1
            rec = check(client, ref, sources)
            if rec["status"] == "unchecked" and len(rec.get("sources_checked", [])) < 2 and any(s + ":" in rec.get("note", "") for s in sources):
                failures += 1
                if failures >= MAX_CONSECUTIVE_FAILURES:
                    stopped = "lookup stopped after repeated network failures"
            else:
                failures = 0
            if rec["status"] in {"verified", "metadata-mismatch"}:
                cache[ck] = rec
                args.cache.parent.mkdir(parents=True, exist_ok=True)
                tmp = args.cache.with_suffix(".tmp")
                tmp.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
                os.replace(tmp, args.cache)
            print(f"[{rec['status']}] {key}", file=sys.stderr)
        records[key] = rec
        append(args.output, rec)
    if stopped:
        print(f"WARNING: {stopped}. Rerun the same command later to continue.")
    print(summary(records, len(refs)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
