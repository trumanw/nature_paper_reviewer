# nature-paper-reviewer

[中文](#中文) | [English](#english)

---

# 中文

一套支持任何大语言模型的论文审阅与修订技能，帮助作者按照 Nature 系列期刊的投稿标准审阅和修订论文，具体阈值以 Nature Machine Intelligence（NMI）为准。项目把审稿拆成四阶段漏斗：先核对实验与文码一致性，再判断期刊契合度，然后做 NMI 合规审查，最后进行三人盲审模拟并导出可追踪的问题表。

本仓库是可独立发布的完整技能包。可复制或软链接到其他论文项目，也可全局安装后，作为 NMI 论文发表前的人工智能审阅工具使用。

## 模型兼容性

本技能由通用的 Markdown 指令、审查规则和模板组成，不绑定任何模型、厂商或开发工具。Gemini、Grok、DeepSeek、Claude、GPT 以及其他任何大语言模型都可以同样使用。

- **支持技能加载的智能体工具**：把本仓库安装到该工具的技能目录，由工具自动加载。
- **对话界面、接口调用或自建智能体**：把 `SKILL.md`、各阶段的 `SKILL.md` 及其引用的规则和模板文件，连同论文一起提供给模型，并要求模型按这些指令执行。

联网检索、文件写入和脚本执行取决于所用环境提供的工具。缺少这些工具时，模型仍可完成审阅，并在对话中返回同样结构的报告，同时说明哪些检查受限。

## 架构

```text
用户请求
    │
    ▼
SKILL.md  （主控编排器，阶段门控）
    │
    ├─ 阶段 1  agents/01-rigor-code-auditor     实验严谨性、引用、文码一致性
    ├─ 阶段 2  agents/02-nmi-fit-advocate       期刊契合度 + 魔鬼代言人
    ├─ 阶段 3  agents/03-nmi-compliance-editor  篇幅与图表上限、脱敏、人工智能披露
    └─ 阶段 4  agents/04-final-blind-committee  三人盲审模拟 + 问题追踪表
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

每个阶段都会在**论文项目**的 `review_outputs/` 目录下单独写出报告。主控编排器不会把四个阶段的意见合并成一份混杂文本。每个阶段结束后，它会列出最主要的阻断问题，并询问是立即修改还是进入下一阶段。

## 安装

只有支持技能加载的智能体工具需要安装。直接把技能内容提供给模型时，可以跳过本节。

先获取仓库：

```bash
git clone <this-repo-url> nature-paper-reviewer
cd nature-paper-reviewer
```

### 安装到任意技能目录

把 `<skills-dir>` 换成所用工具的技能目录：

```bash
./install.sh --dest <skills-dir> --with-stages
```

安装脚本中的 `--target` 只是常用技能目录的预设，不影响可以选用的大语言模型。

### 全局安装（以 Cursor 为例）

```bash
./install.sh --target cursor --scope user --with-stages
```

等价的手动安装：

```bash
mkdir -p ~/.cursor/skills
cp -R nature-paper-reviewer ~/.cursor/skills/nature-paper-reviewer

ln -s ~/.cursor/skills/nature-paper-reviewer/agents/01-rigor-code-auditor ~/.cursor/skills/nmi-stage1-auditor
ln -s ~/.cursor/skills/nature-paper-reviewer/agents/02-nmi-fit-advocate ~/.cursor/skills/nmi-stage2-fit
ln -s ~/.cursor/skills/nature-paper-reviewer/agents/03-nmi-compliance-editor ~/.cursor/skills/nmi-stage3-compliance
ln -s ~/.cursor/skills/nature-paper-reviewer/agents/04-final-blind-committee ~/.cursor/skills/nmi-stage4-blind
```

### 嵌入其他论文项目（以 Cursor 为例）

```bash
cd /path/to/paper-project
/path/to/nature-paper-reviewer/install.sh --target cursor --scope project --project . --with-stages
```

上述命令会创建 `.cursor/skills/nature-paper-reviewer`。安装后请重启会话。

### 其他预设目录

```bash
./install.sh --target gemini --scope user --with-stages
./install.sh --target claude --scope user --with-stages
./install.sh --target codex --scope user --with-stages
./install.sh --target all --scope user --with-stages
```

如果宿主环境无法跟随软链接，请加上 `--copy`。

## 使用

下面的示例采用斜杠命令。请按所用工具的方式调用技能，例如直接说明技能名称。

完整四阶段漏斗：

```text
/nature-paper-reviewer 请对当前目录下的 main.tex 和 src/ 代码库执行完整的 NMI 四阶段审稿。
```

只重跑某一阶段，例如代码修改后复查文码一致性：

```text
/nmi-stage1-auditor 仅重新核对 Method 第 3.2 节与 model.py 的超参数一致性。
```

使用 `--with-stages` 安装后，还可单独调用：

- `/nmi-stage2-fit`
- `/nmi-stage3-compliance`
- `/nmi-stage4-blind`

在对话界面中使用时，附上技能文件和论文后输入：

```text
请按照所附 SKILL.md 及其引用的各阶段指令，对这篇论文执行完整的 NMI 四阶段审稿，并给出修订建议。
```

输出文件：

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

## 各阶段审查内容

**阶段 1.** 检查基线是否公平、消融是否完整、统计是否充分、引用是否存在幻觉，以及文稿方法描述与代码是否一致。严重不一致会标记为 `[CRITICAL CODE-TEXT MISMATCH]`。

**阶段 2.** 追问这篇论文为何应发表在 NMI，而不是 NeurIPS 或 ICML；标出过度断言；并写出魔鬼代言人式的拒稿叙事。

**阶段 3.** 按本技能采用的现行 NMI 研究论文阈值进行合规审查：

- 正文不超过 3,500 词，不含摘要、方法、参考文献与图注
- 摘要不超过 **150** 词，且不引用文献
- 正文图表合计不超过 6 个
- 不设独立的相关工作章节
- 若选择双盲审稿，则扫描身份泄露
- 方法部分须披露生成式人工智能的使用，并写明模型名称与版本
- 不得使用生成式人工智能绘制的图像

**阶段 4.** 产出三份已冻结的审稿报告、一份综合评审，以及 `concerns_table.csv`。

辅助脚本只需 Python 3，可以在任何环境中单独运行：

```bash
python3 agents/03-nmi-compliance-editor/scripts/count_manuscript.py manuscript.tex
python3 agents/03-nmi-compliance-editor/scripts/scan_anonymization.py manuscript.tex --also src --term "Author Name"
python3 agents/04-final-blind-committee/scripts/export_concerns_csv.py --input-dir review_outputs
```

## 使用边界

- 本工具用于协助作者自审，不构成 NMI 编辑决定，也不能替代人工同行评审。
- 期刊目前要求审稿人不要把稿件上传到生成式人工智能工具。请仅处理你有权处理的稿件。
- 引用与新颖性核查需要能够访问原始文献。若无法检索，报告中必须写明这一限制。
- `count_manuscript.py` 给出的是估计词数。投稿前请以排版后的文稿为准再次确认。
- 正式投稿前，请再次核对 NMI 与 Springer Nature 的现行政策页面。

## 致谢

本技能是面向 NMI 的原创再实现，没有直接打包上游仓库源码。设计上参考了以下工作：

- [jam-cc/paper-review.skill](https://github.com/jam-cc/paper-review.skill)：基于证据的机器学习审稿与引用核验
- ScientistTwo / CoE 完整性审计：方法与代码一致性核对
- [Imbad0202/academic-research-skills](https://github.com/Imbad0202/academic-research-skills) 中的 `academic-paper-reviewer`：期刊契合度与魔鬼代言人角色
- [Yuan1z0825/nature-skills](https://github.com/Yuan1z0825/nature-skills)：Nature 系列审稿与合规实践
- [AlexWortega/ai-peer-review-skill](https://github.com/AlexWortega/ai-peer-review-skill)：多审稿人综合与问题追踪表

## 许可证

MIT。详见 [LICENSE](LICENSE)。

---

# English

A paper review and revision skill that works with any large language model. It helps authors review and revise manuscripts to meet Nature Portfolio submission standards, with specific thresholds set for Nature Machine Intelligence (NMI). The review is split into a four-stage funnel: first check experimental rigor and method-to-code consistency, then judge journal fit, then audit NMI compliance, and finally run a three-reviewer blind simulation and export a trackable concern table.

This repository is a complete, independently publishable skill package. Copy or symlink it into another paper project, or install it globally, and use it as an AI review tool before an NMI submission.

## Model compatibility

This skill consists of general Markdown instructions, review rules, and templates, and is independent of any model, vendor, or development tool. Gemini, Grok, DeepSeek, Claude, GPT, and any other large language model can use it in the same way.

- **Agent tools that load skills**: install this repository into the tool's skill directory and let the tool load it automatically.
- **Chat interfaces, API calls, or custom agents**: give the model `SKILL.md`, each stage's `SKILL.md`, and the rules and templates they reference, together with the paper, and ask the model to follow those instructions.

Web search, file writing, and script execution depend on the tools available in your environment. Without them, the model can still complete the review, return reports with the same structure in the conversation, and state which checks were limited.

## Architecture

```text
User request
    │
    ▼
SKILL.md  (orchestrator, stage gates)
    │
    ├─ Stage 1  agents/01-rigor-code-auditor     rigor, citations, method-to-code
    ├─ Stage 2  agents/02-nmi-fit-advocate       journal fit + devil's advocate
    ├─ Stage 3  agents/03-nmi-compliance-editor  length and figure caps, anonymization, AI disclosure
    └─ Stage 4  agents/04-final-blind-committee  3-reviewer blind simulation + concern tracker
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

Each stage writes a separate report under the **paper project's** `review_outputs/` directory. The orchestrator does not merge the four stages into one mixed dump. After each stage it lists the main blockers and asks whether to revise immediately or continue.

## Install

Installation is needed only for agent tools that load skills. Skip this section if you give the skill content directly to a model.

First, get the repository:

```bash
git clone <this-repo-url> nature-paper-reviewer
cd nature-paper-reviewer
```

### Install into any skill directory

Replace `<skills-dir>` with the skill directory of your tool:

```bash
./install.sh --dest <skills-dir> --with-stages
```

The `--target` values in the install script are only presets for common skill directories. They do not limit which large language model you can use.

### Global install (Cursor example)

```bash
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

### Embed in another paper project (Cursor example)

```bash
cd /path/to/paper-project
/path/to/nature-paper-reviewer/install.sh --target cursor --scope project --project . --with-stages
```

This creates `.cursor/skills/nature-paper-reviewer`. Restart the session after install.

### Other preset directories

```bash
./install.sh --target gemini --scope user --with-stages
./install.sh --target claude --scope user --with-stages
./install.sh --target codex --scope user --with-stages
./install.sh --target all --scope user --with-stages
```

Add `--copy` if the host does not follow symlinks.

## Usage

The examples below use slash commands. Invoke the skill the way your tool supports, for example by naming the skill directly.

Full four-stage funnel:

```text
/nature-paper-reviewer Run the full NMI four-stage review on main.tex and the src/ codebase in the current directory.
```

Rerun a single stage, for example after a code fix:

```text
/nmi-stage1-auditor Recheck only the hyperparameter consistency between Method section 3.2 and model.py.
```

After installing with `--with-stages`, these stage commands are also available:

- `/nmi-stage2-fit`
- `/nmi-stage3-compliance`
- `/nmi-stage4-blind`

In a chat interface, attach the skill files and the paper, then enter:

```text
Follow the attached SKILL.md and the stage instructions it references to run the full NMI four-stage review on this paper, and give revision suggestions.
```

Output files:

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

**Stage 1.** Checks baseline fairness, ablation completeness, statistical support, citation hallucinations, and consistency between the manuscript method description and the code. Critical mismatches are tagged `[CRITICAL CODE-TEXT MISMATCH]`.

**Stage 2.** Asks why the paper should appear in NMI rather than NeurIPS or ICML, flags overclaiming, and writes a devil's-advocate rejection narrative.

**Stage 3.** Applies the current NMI Article thresholds used by this skill:

- Main text up to 3,500 words, excluding the abstract, Methods, references, and figure legends
- Abstract up to **150** words, with no references
- Up to 6 display items in total
- No standalone Related Work section
- Identity-leak scan when double-anonymized review is selected
- Methods disclosure of generative AI use, including model name and version
- No figures drawn with generative AI

**Stage 4.** Produces three frozen reviewer reports, one meta-review, and `concerns_table.csv`.

The helper scripts need only Python 3 and can run on their own in any environment:

```bash
python3 agents/03-nmi-compliance-editor/scripts/count_manuscript.py manuscript.tex
python3 agents/03-nmi-compliance-editor/scripts/scan_anonymization.py manuscript.tex --also src --term "Author Name"
python3 agents/04-final-blind-committee/scripts/export_concerns_csv.py --input-dir review_outputs
```

## Limits

- This tool assists authors. It is not an NMI editorial decision and not a substitute for human peer review.
- Journal policy currently asks reviewers not to upload manuscripts into generative AI tools. Use this skill only on manuscripts you are authorized to process.
- Citation and novelty checks need access to the original sources. If search is unavailable, the report must say so.
- Word counts from `count_manuscript.py` are estimates. Confirm against the compiled manuscript before submission.
- Recheck the live NMI and Springer Nature policy pages before filing.

## Acknowledgements

This skill is an original NMI-oriented reimplementation. It does not vendor upstream repository source. The design draws on:

- [jam-cc/paper-review.skill](https://github.com/jam-cc/paper-review.skill): evidence-grounded machine-learning review and citation verification
- ScientistTwo / CoE integrity audits: method-to-code alignment
- `academic-paper-reviewer` in [Imbad0202/academic-research-skills](https://github.com/Imbad0202/academic-research-skills): journal-fit and devil's-advocate roles
- [Yuan1z0825/nature-skills](https://github.com/Yuan1z0825/nature-skills): Nature-family review and compliance practice
- [AlexWortega/ai-peer-review-skill](https://github.com/AlexWortega/ai-peer-review-skill): multi-reviewer synthesis and a concern tracker

## License

MIT. See [LICENSE](LICENSE).
