# nature-paper-reviewer

面向 **Nature Machine Intelligence (NMI)** 投稿前自审的 Cursor / Claude Code / Codex Agent Skill。项目把审稿拆成四阶段漏斗：先核对实验与文码一致性，再判断期刊契合度，然后做 NMI 合规审查，最后进行三人盲审模拟并导出可追踪的问题表。

This repository is a standalone Agent Skill. Copy or symlink it into another paper project, or install it globally, and invoke it as an NMI pre-submission review tool.

## Architecture

```text
User request
    │
    ▼
SKILL.md  (orchestrator, stage gates)
    │
    ├─ Stage 1  agents/01-rigor-code-auditor     ML rigor, citations, Method-to-Code
    ├─ Stage 2  agents/02-nmi-fit-advocate       NMI fit + Devil's Advocate
    ├─ Stage 3  agents/03-nmi-compliance-editor  word/figure limits, anonymization, AI disclosure
    └─ Stage 4  agents/04-final-blind-committee  3-reviewer blind simulation + CSV tracker
```

```text
nature_paper_reviewer/
├── SKILL.md
├── README.md
├── LICENSE
├── install.sh
├── references/
│   ├── concern-schema.md
│   └── runtime.md
├── agents/
│   ├── 01-rigor-code-auditor/
│   ├── 02-nmi-fit-advocate/
│   ├── 03-nmi-compliance-editor/
│   └── 04-final-blind-committee/
└── templates/
    ├── meta_review_template.md
    ├── ai_disclosure_template.md
    └── stage_report_template.md
```

Each stage writes a separate report under the **paper project's** `review_outputs/` directory. The orchestrator does not merge the four stages into one dump. After each stage it lists the top blockers and asks whether to revise or continue.

## Install

### Cursor, global

```bash
git clone <this-repo-url> nature-paper-reviewer
cd nature-paper-reviewer
./install.sh --target cursor --scope user --with-stages
```

Equivalent manual install:

```bash
mkdir -p ~/.cursor/skills
cp -R nature-paper-reviewer ~/.cursor/skills/nature-paper-reviewer

ln -s ~/.cursor/skills/nature-paper-reviewer/agents/01-rigor-code-auditor ~/.cursor/skills/nmi-stage1-auditor
ln -s ~/.cursor/skills/nature-paper-reviewer/agents/02-nmi-fit-advocate ~/.cursor/skills/nmi-stage2-fit
ln -s ~/.cursor/skills/nature-paper-reviewer/agents/03-nmi-compliance-editor ~/.cursor/skills/nmi-stage3-compliance
ln -s ~/.cursor/skills/nature-paper-reviewer/agents/04-final-blind-committee ~/.cursor/skills/nmi-stage4-blind
```

### Embed in another Cursor paper project

```bash
cd /path/to/paper-project
/path/to/nature-paper-reviewer/install.sh --target cursor --scope project --project . --with-stages
```

This creates `.cursor/skills/nature-paper-reviewer`. Restart the Cursor session after install.

### Claude Code or Codex

```bash
./install.sh --target claude --scope user --with-stages
./install.sh --target codex --scope user --with-stages
./install.sh --target all --scope user --with-stages
```

Use `--copy` if the host does not follow symlinks.

## Use in Cursor

Full funnel:

```text
/nature-paper-reviewer 请对当前目录下的 main.tex 和 src/ 代码库执行完整的 NMI 四阶段审稿。
```

Single stage, for example after a code fix:

```text
/nmi-stage1-auditor 仅重新核对 Method 第 3.2 节与 model.py 的超参数一致性。
```

Other stage commands after `--with-stages`:

- `/nmi-stage2-fit`
- `/nmi-stage3-compliance`
- `/nmi-stage4-blind`

Outputs:

```text
review_outputs/
├── stage1_rigor_audit.md
├── stage2_nmi_fit.md
├── stage3_nmi_compliance.md
├── review_r1.md
├── review_r2.md
├── review_r3.md
├── stage4_blind_committee.md
├── meta_review.md
└── concerns_table.csv
```

## What each stage checks

**Stage 1.** Baseline fairness, ablations, statistics, citation hallucinations, and ScientistTwo-style Method-to-Code alignment. Critical mismatches are tagged `[CRITICAL CODE-TEXT MISMATCH]`.

**Stage 2.** Asks why the paper belongs in NMI rather than NeurIPS/ICML, flags overclaiming, and writes a Devil's Advocate rejection narrative.

**Stage 3.** Applies current NMI Article thresholds used by this skill:

- Main text up to 3,500 words, excluding abstract, Methods, references, and figure legends
- Abstract up to **150** words, unreferenced
- Up to 6 display items
- No standalone Related Work section
- Double-anonymized leak scan when that review option is chosen
- Methods disclosure of generative AI use, with model name and version
- No generative-AI figures

**Stage 4.** Three frozen reviewer reports, a meta-review, and `concerns_table.csv`.

Helper scripts:

```bash
python3 agents/03-nmi-compliance-editor/scripts/count_manuscript.py manuscript.tex
python3 agents/03-nmi-compliance-editor/scripts/scan_anonymization.py manuscript.tex --also src --term "Author Name"
python3 agents/04-final-blind-committee/scripts/export_concerns_csv.py --input-dir review_outputs
```

## Limits

- This tool assists authors. It is not an NMI editorial decision and not a substitute for human peer review.
- Journal reviewer policies currently ask reviewers not to upload manuscripts into generative AI tools. Use this skill on manuscripts you are authorized to process.
- Citation and novelty checks need source access. If search is unavailable, the report must say so.
- Word counts from `count_manuscript.py` are estimates. Confirm against the compiled manuscript before submission.
- Always re-check live NMI and Springer Nature policy pages before filing.

## Acknowledgements

This skill is an original NMI-oriented reimplementation. It does not vendor upstream repositories. Design credits:

- [jam-cc/paper-review.skill](https://github.com/jam-cc/paper-review.skill) for evidence-grounded ML review and citation verification
- ScientistTwo / CoE integrity audits for Method-to-Code alignment
- [Imbad0202/academic-research-skills](https://github.com/Imbad0202/academic-research-skills) `academic-paper-reviewer` for journal-fit and Devil's Advocate roles
- [Yuan1z0825/nature-skills](https://github.com/Yuan1z0825/nature-skills) for Nature-family review and compliance practice
- [AlexWortega/ai-peer-review-skill](https://github.com/AlexWortega/ai-peer-review-skill) for multi-reviewer synthesis and a concerns CSV

## License

MIT. See [LICENSE](LICENSE).
