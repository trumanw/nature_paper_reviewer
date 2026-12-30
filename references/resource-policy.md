# Resource policy

This policy applies to the orchestrator and to every skill under `agents/`, including when a skill is invoked alone. It bounds the size of each task, saves progress as work proceeds, and defines what to do when resources run out. Batch sizes, lengths, and retry counts are starting values and may be adjusted after measuring real runs.

Run the commands below from the paper project. `<root>` is the `nature-paper-reviewer` package root.

## Resource limits and failures

Treat `resource_exhausted`, HTTP 429, `rate limit`, `quota exceeded`, `overloaded`, timeouts, and context or output length errors as resource errors.

1. Save finished work and mark the current unit `interrupted` in the run state.
2. If the error names an exhausted quota, budget, or billing limit, stop and tell the user.
3. Otherwise wait before retrying, honoring any retry delay given by the host (for example 60 s, then 180 s). Retry at most twice, one unit at a time, with a smaller unit than the one that failed.
4. If the host offers no way to wait, stop and tell the user how to resume.
5. After the retries fail, stop launching subagents for this run.
6. Never switch to another model, account, or service without the user's approval.
7. Never record a unit that was not run as passed or as a finding.

A bare `resource_exhausted` error does not name a quota, so it follows rule 3. Record the error text and follow the instruction that the command prints:

```bash
python3 <root>/scripts/run_state.py update <unit> --status interrupted --error "<error text>" [--retry-after <seconds>]
```

To make a unit smaller, split it into batches (for example `rigor/code-01` and `rigor/code-02`), pass fewer input files, and shorten the expected output. Then mark the original unit `skipped` with the reason `split into ...`.

## Run state

Every run is a list of units tracked in `review_outputs/run_state.json`. Unit statuses are `pending`, `running`, `done`, `interrupted`, `failed`, and `skipped`.

```bash
python3 <root>/scripts/run_state.py init --workflow full-review --budget standard
python3 <root>/scripts/run_state.py update rigor/evidence --status running
python3 <root>/scripts/run_state.py update rigor/evidence --status done
python3 <root>/scripts/run_state.py update rigor/citations-01 --add
python3 <root>/scripts/run_state.py update rigor/code --status skipped --reason "no code supplied"
python3 <root>/scripts/run_state.py status
python3 <root>/scripts/run_state.py check --group rigor
python3 <root>/scripts/run_state.py resume
```

- Mark a unit `running` before starting it and `done` as soon as its output is saved. Skip units that are already `done`.
- `--force` overrides a guard. Use it only with the user's approval.
- `--usage "<note>"` stores an optional token or cost note. Durations are recorded automatically.

### When a skill is invoked alone

If the orchestrator did not start a run, run `run_state.py status` first.

- No run state: start one with `init --workflow single --skills <skill-name>` and prepare the inputs.
- An unfinished run that contains this skill: ask whether to resume it.
- Any other earlier results: ask whether to archive them with `init --archive`.

## Prepared inputs

Prepare shared inputs once per run:

```bash
python3 <root>/scripts/prepare_inputs.py <manuscript> [--supplement <file>] [--bib <file>] [--code <path-or-glob>] [--exclude <dir>] [--term <author-or-lab>]
```

`review_outputs/inputs/` then holds `manuscript.md`, `supplement.md`, `sections/`, `display_items.json`, `references.json`, `code_files.txt`, and `manifest.json`. `review_outputs/work/precheck/summary.json` holds the counts, anonymization candidates, and warnings. These files contain only extracted manuscript content and script results.

Read either the combined file or the section files you need, never both. For a PDF, open the original pages only when a figure must be inspected.

## Saving output

- Write each unit to its own file under `review_outputs/work/`. The CSV exporter reads only top-level reports, or finished units of the current run while their report is missing.
- Keep each write within about 20–30 KB. Split longer reports into chunks.
- Write to `<output>.tmp` and then run `update <unit> --status done`, which validates the file and renames it.
- Every top-level report starts with the `## Status` section from `templates/report_template.md` and ends with `<!-- END OF REPORT -->`. Keep those keys and values in English even when the report uses another language.
- Mark a report `complete` only when every planned unit is finished. Otherwise save it as `partial` and list what was not checked.

Join chunk files into one report with a short header file that holds the title, `## Status`, `## Scope`, `## Summary`, and `## Outcome`:

```bash
python3 <root>/scripts/run_state.py assemble --group rigor --header review_outputs/work/rigor/header.md [--partial]
```

To chunk a skill that has only a report unit, add units such as `fit/part-01` and assemble them the same way.

## Budget

Use the budget recorded in the run state. The default is `standard`. Use `exhaustive` only when the user asks for it. Each skill states what the tiers change for its own checks.

| Budget | Citations | Method-to-Code | Blind committee |
|---|---|---|---|
| `light` | Script checks all metadata; the model checks about 10 core citations | Core method only | Not run |
| `standard` | Script checks all metadata; the model checks doubtful entries and core citations | Code behind the main claims | Three reviewers, one at a time |
| `exhaustive` | Metadata and cited claim for every entry | All methods and hyperparameters | Three reviewers |

Work outside the chosen budget is not a failure. A report is `complete` when the planned units for that budget are finished, provided `coverage` states what was checked, for example `citations checked: 32/50`.

## Subagents

- A skill under `agents/` is a set of instructions. Run it in the current session by default.
- Use a subagent only for the isolated blind reviewers, or for an independent unit that is too large for the current context.
- Subagents must not create further subagents.
- Count every launch with `update <unit> --status running --subagent`. The limit is 6 per run, including retries.
- Give each subagent an explicit list of input files and forbid reading anything else.
- A subagent writes its output file and returns only the path, the status, and a few lines of summary.
- Assemble and synthesize in the current session.

## Report size

- Aim for 1,500–3,000 words per report. Keep every `critical` and `major` concern even if that exceeds the range.
- Merge similar `minor` concerns into one and list all locations.
- Write each concern once, as a concern block. Elsewhere refer to it by ID.
- Hand off work as file paths and concern IDs. Do not paste whole reports into prompts.

## Without scripts or file writing

If scripts cannot run, keep the same state by hand in `review_outputs/run_state.json`, or as a short block at the end of the reply when files cannot be written:

```text
RUN STATE run_id=20261230_1800 workflow=full-review budget=standard
done: rigor/evidence
interrupted: rigor/citations (resource_exhausted, attempts 1)
pending: rigor/code, rigor/report, fit/report
```

On resume, ask whether the manuscript or code changed, and redo the units that depend on changed inputs. Deliver long reports in chat one unit at a time.
