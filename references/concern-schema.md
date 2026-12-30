# Concern schema

Every stage writes concerns in this block format so Stage 4 and `export_concerns_csv.py` can merge them.

```markdown
### CONCERN S1-C01
- **id**: S1-C01
- **stage**: 1
- **severity**: critical
- **blocking**: yes
- **category**: code-text-mismatch
- **location**: Methods 3.2; src/model.py
- **status**: open
- **reviewers**: stage1
- **concern**: Hidden size in Methods is 768, but model.py sets 1024.
- **evidence**: Methods paragraph 2 vs src/model.py line 41
- **resolution_test**: Methods and code report the same hidden size, or the discrepancy is justified.
```

## Field rules

| Field | Allowed values |
|---|---|
| `id` | `S{stage}-C{nn}` for stages 1-3. Stage 4 uses `R{n}-M{nn}` / `R{n}-m{nn}` for reviewer items and `META-C{nn}` for synthesis items. |
| `stage` | `1`, `2`, `3`, or `4` |
| `severity` | `critical`, `major`, `minor` |
| `blocking` | `yes` or `no` |
| `category` | `rigor`, `citation`, `code-text-mismatch`, `fit`, `overclaim`, `compliance`, `anonymization`, `ai-disclosure`, `statistics`, `reproducibility`, `clarity` |
| `status` | `open`, `fixed`, `wontfix`, `needs-author` |
| `reviewers` | `stage1`, `stage2`, `stage3`, `R1`, `R2`, `R3`, or a comma-separated list |

Do not invent locations. If a pointer is missing, write `not located` and keep the concern only when the manuscript text still supports it.

Severity calibration:

- `critical`: integrity, fabricated citation, code-text contradiction on a claimed mechanism, or a compliance failure that would block editorial assessment.
- `major`: the central claim is not established until this is resolved.
- `minor`: presentation, local clarity, or non-blocking completeness issues.
