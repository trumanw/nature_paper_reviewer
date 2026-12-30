# Concern schema

Every skill writes concerns in this block format so that other skills and `scripts/export_concerns_csv.py` can read and merge them.

```markdown
### CONCERN RIGOR-C01
- **id**: RIGOR-C01
- **source**: nmi-rigor-code-auditor
- **severity**: critical
- **blocking**: yes
- **category**: code-text-mismatch
- **location**: Methods 3.2; src/model.py
- **status**: open
- **reviewers**: rigor
- **concern**: Hidden size in Methods is 768, but model.py sets 1024.
- **evidence**: Methods paragraph 2 vs src/model.py line 41
- **resolution_test**: Methods and code report the same hidden size, or the discrepancy is justified.
```

## Sources

| `source` | `id` | `reviewers` |
|---|---|---|
| `nmi-rigor-code-auditor` | `RIGOR-C{nn}` | `rigor` |
| `nmi-fit-advocate` | `FIT-C{nn}` | `fit` |
| `nmi-compliance-editor` | `COMP-C{nn}` | `compliance` |
| `nmi-blind-committee` | `R{n}-M{nn}` or `R{n}-m{nn}` for reviewer items, `META-C{nn}` for synthesis items | `R1`, `R2`, `R3` |

## Field rules

| Field | Allowed values |
|---|---|
| `id` | See Sources |
| `source` | The skill that first raised the concern |
| `severity` | `critical`, `major`, `minor` |
| `blocking` | `yes` or `no` |
| `category` | `rigor`, `citation`, `code-text-mismatch`, `fit`, `overclaim`, `compliance`, `anonymization`, `ai-disclosure`, `statistics`, `reproducibility`, `clarity` |
| `status` | `open`, `fixed`, `wontfix`, `needs-author` |
| `reviewers` | One value from Sources, or a comma-separated list |

Keep each field on one line. When carrying a concern into another report, reuse its `id` and `source` and add to `reviewers`. The exporter merges blocks that share an `id`, and the report of the skill that owns the ID wins on conflicts.

Write each concern once per report. Other sections refer to it by ID. Keep every `critical` and `major` concern, and merge similar `minor` concerns into one block that lists all locations. Never raise a concern for a check that was not run; record that gap under `coverage`.

When a report is built from several units, reserve an ID range per unit so that IDs cited in `top_blockers` stay valid: `rigor/evidence` uses `RIGOR-C01`–`C39`, `rigor/citations` uses `C40`–`C69`, and `rigor/code` uses `C70` onward. During a recheck, existing IDs are kept.

Do not invent locations. If a pointer is missing, write `not located` and keep the concern only when the manuscript text still supports it.

Severity calibration:

- `critical`: integrity, fabricated citation, code-text contradiction on a claimed mechanism, or a compliance failure that would block editorial assessment.
- `major`: the central claim is not established until this is resolved.
- `minor`: presentation, local clarity, or non-blocking completeness issues.
