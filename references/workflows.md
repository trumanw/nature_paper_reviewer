# Review workflows

This file is the only place that defines execution order, handoffs, and stop conditions. The skills under `agents/` have no fixed order.

## Choosing a workflow

| User request | Workflow |
|---|---|
| A full review, or no workflow specified | `full-review` |
| Whether the paper suits NMI, or whether to retarget it | `fit-prescreen` |
| Rechecking a manuscript after revisions | `revision-recheck` |
| Continuing an interrupted run | `resume` |
| One named skill or one specific check | `single` |
| An explicit list or order of skills | `custom` |

When no workflow is specified and the manuscript was written for a conference or another venue, recommend `fit-prescreen` first and let the user choose.

## Budget

| Budget | Citations | Method-to-Code | Blind committee |
|---|---|---|---|
| `light` | Script checks all metadata; the model checks about 10 core citations | Core method only | Not run |
| `standard` (default) | Script checks all metadata; the model checks doubtful entries and core citations | Code behind the main claims | Three reviewers, one at a time |
| `exhaustive` | Metadata and cited claim for every entry | All methods and hyperparameters | Three reviewers |

Use `exhaustive` only when the user explicitly chooses it. At the start, tell the user the budget and the number of planned units. Every report states its coverage, such as `citations checked: 32/50`. See [resource-policy.md](resource-policy.md) for the operating rules.

## Precheck

`full-review`, `fit-prescreen`, and `revision-recheck` begin with the low-cost script checks in unit `precheck/scripts`.

1. Run `scripts/prepare_inputs.py`. It prepares the shared inputs and records word and display-item counts and anonymization candidates in `review_outputs/work/precheck/summary.json`.
2. When the plan includes `nmi-rigor-code-auditor`, also check citation metadata with `scripts/verify_citations.py review_outputs/inputs/references.json --max-seconds 120`. Repeat while entries remain deferred and lookups succeed.
3. Mark `precheck/scripts` done and mention any limit flags or warnings to the user. These do not stop the run.

## Handoff rules

- A skill receives only the reports produced earlier in the same run, plus any reports the user or the workflow names. Ignore other reports left in `review_outputs/`. The exception is `resume`, which may read every finished output recorded under the same `run_id`.
- Hand off file paths and concern IDs. Read `top_blockers` and `coverage` first and open the rest of a report only when needed.
- Pass reports to `nmi-blind-committee` for synthesis only. Its three reviewers never see them, nor any analysis written by earlier skills.
- If `nmi-blind-committee` is included, run it last so that its synthesis covers every other report.

## Workflows

### full-review

The default pre-submission funnel.

1. Precheck
2. `nmi-rigor-code-auditor`
3. `nmi-fit-advocate`
4. `nmi-compliance-editor`
5. `nmi-blind-committee` (omitted under the `light` budget)

Run these in this order.

Stop condition: after each unit of `nmi-rigor-code-auditor`, look for unresolved `[CRITICAL CODE-TEXT MISMATCH]` items or citations with status `hallucinated`. If any exist, save a `partial` report with `run_state.py assemble --partial`, or the complete report if all units are finished, and stop. Advance only if the user asks to continue. `not-found`, `unchecked`, and mismatch statuses never trigger this stop.

Budget check: before `nmi-blind-committee`, including in unattended runs, inspect the run state. Stop here and ask the user if subagents are disabled, fewer than 3 subagent launches remain, a unit failed, or the host reports that little quota is left.

### fit-prescreen

A low-cost check before investing in a full review or a change of venue.

1. Precheck
2. `nmi-fit-advocate`
3. `nmi-compliance-editor`

Stop condition: if the fit posture is `weak` or `out of scope`, stop after `nmi-fit-advocate` and ask whether to continue.

### revision-recheck

1. Read the previous reports and `concerns_table.csv` in `review_outputs/`. If none exist, ask the user for them or offer `full-review`.
2. `run_state.py init --workflow revision-recheck` archives the previous results to `review_outputs/archive/<YYYYMMDD_HHMMSS>/` and plans each skill that has `open` or `needs-author` concerns, in the `full-review` order. Pass `--skills` when the user names the skills. Include `nmi-blind-committee` only when the user asks for a new blind review. Reports of skills that are not rerun are carried over.
3. Run the precheck with `--compare <archive>/inputs/manifest.json` to list changed sections.
4. By default recheck only the units that hold unresolved concerns and the changed sections. For an unaffected unit, reuse its archived unit file, or copy its concerns from the archived report, and say in `coverage` that it was carried over.
5. Give each rerun skill its previous report. Keep existing concern IDs for the same issues, set resolved ones to `fixed`, and number new ones after the highest existing ID.

### resume

1. Run `run_state.py status` and show the user where the run stopped.
2. Run `run_state.py resume`. It returns interrupted units to `pending` and invalidates units whose inputs changed, moving their old outputs to `review_outputs/work/stale/`. Use `--accept-changes` only when the user confirms the edits are immaterial. Use `--force` for `failed` units only with the user's approval.
3. If `precheck/scripts` is pending again, run the precheck with `prepare_inputs.py --refresh`.
4. Run only the unfinished units, in the original order and with the original budget and stop conditions. Reuse finished outputs of the same `run_id`.

### single

Run the one requested skill. Pass other reports only when the user names them. Prepare the inputs as in the precheck when that helps.

### custom

Run the skills in the order the user gave, passed to `init --skills`. Apply the handoff rules and completion checks, and no other stop conditions.

## Completion checks

A skill is complete when `run_state.py check --group <group>` passes: every planned unit is `done` or `skipped` with a reason, each report has `status: complete` with `coverage` and `top_blockers` filled in, and each report ends with `<!-- END OF REPORT -->`.

| Skill | Group | Required output | Also present |
|---|---|---|---|
| `nmi-rigor-code-auditor` | `rigor` | `rigor_code_audit.md` | Coverage for citations and code |
| `nmi-fit-advocate` | `fit` | `nmi_fit.md` | Fit posture and overclaim list |
| `nmi-compliance-editor` | `compliance` | `nmi_compliance.md` | Word and display-item counts, Related Work, anonymization, and AI disclosure checks |
| `nmi-blind-committee` | `committee` | `review_r1.md`, `review_r2.md`, `review_r3.md`, `blind_committee.md`, `meta_review.md` | Three frozen reviewer reports plus synthesis |

## Adding a skill

1. Create `agents/<skill-name>/SKILL.md`, with the frontmatter `name` identical to the folder name.
2. Describe its inputs, optional context reports, and outputs. Keep ordering and stop conditions out of it.
3. Declare the units it can be split into and what each budget covers. Reference `references/resource-policy.md` in its Setup and follow `templates/report_template.md`.
4. Register its `source` value and ID prefix in `concern-schema.md`.
5. Add it to the table in the root `SKILL.md` and to the completion checks above, then place it in any workflow that needs it.
6. Register its units in `GROUPS` and `WORKFLOWS` in `scripts/run_state.py`. An unregistered skill gets one `<skill-name>/report` unit.
