# nature-paper-reviewer

[中文](#中文) | [English](#english)

---

# 中文

一套支持任何大语言模型的论文审阅与修订技能，帮助作者按照 Nature 系列期刊的投稿标准审阅和修订论文，具体阈值以 Nature Machine Intelligence（NMI）为准。项目集成了多个相互独立的审稿技能，分别负责实验与文码一致性、期刊契合度、NMI 合规审查和三人盲审模拟，并通过统一的编排器把它们组合成不同的审稿流程。

本仓库是可独立发布的完整技能包。可复制或软链接到其他论文项目，也可全局安装后，作为 NMI 论文发表前的人工智能审阅工具使用。

## 模型兼容性

本技能由通用的 Markdown 指令、审查规则和模板组成，不绑定任何模型、厂商或开发工具。Gemini、Grok、DeepSeek、Claude、GPT 以及其他任何大语言模型都可以同样使用。

- **支持技能加载的智能体工具**：把本仓库安装到该工具的技能目录，由工具自动加载。
- **对话界面、接口调用或自建智能体**：把 `SKILL.md`、各子技能的 `SKILL.md` 及其引用的规则和模板文件，连同论文一起提供给模型，并要求模型按这些指令执行。

联网检索、文件写入和脚本执行取决于所用环境提供的工具。缺少这些工具时，模型仍可完成审阅，并在对话中返回同样结构的报告，同时说明哪些检查受限。

## 架构

```text
用户请求
    │
    ▼
编排层    SKILL.md、references/workflows.md
          选择流程、安排顺序、传递报告、判断是否继续
    │
    ▼
子技能层  agents/nmi-rigor-code-auditor    实验严谨性、引用、文码一致性
          agents/nmi-fit-advocate          期刊契合度 + 魔鬼代言人
          agents/nmi-compliance-editor     篇幅与图表上限、脱敏、人工智能披露
          agents/nmi-blind-committee       三人盲审模拟 + 综合评审
    │
    ▼
共享层    references/、templates/、scripts/
          问题记录格式、运行约定、报告模板、问题追踪表导出
```

```text
nature_paper_reviewer/
├── SKILL.md
├── README.md
├── LICENSE
├── install.sh
├── references/
│   ├── workflows.md
│   ├── concern-schema.md
│   └── runtime.md
├── agents/
│   ├── nmi-rigor-code-auditor/
│   ├── nmi-fit-advocate/
│   ├── nmi-compliance-editor/
│   └── nmi-blind-committee/
├── scripts/
│   └── export_concerns_csv.py
└── templates/
    ├── meta_review_template.md
    ├── ai_disclosure_template.md
    └── report_template.md
```

子技能的目录名与技能名一致，只表示功能。执行顺序、报告传递和停止条件都集中在 `references/workflows.md`。每个子技能都会在**论文项目**的 `review_outputs/` 目录下单独写出报告。每完成一个子技能，编排器会列出最主要的阻断问题，并询问是立即修改还是继续。

## 推荐流程

| 流程 | 适用场景 | 执行顺序 |
|---|---|---|
| `full-review` | 投稿前的完整审查，也是默认流程 | 严谨性审计 → 契合度评估 → 合规审查 → 盲审模拟 |
| `fit-prescreen` | 判断是否值得投 NMI 或改投 NMI | 契合度评估 → 合规审查 |
| `revision-recheck` | 修改后复查 | 重跑仍有未解决问题的子技能 |
| `single` | 只做某一项检查 | 指定的一个子技能 |
| `custom` | 自行组合 | 按指定的子技能和顺序执行 |

使用建议：

- 完整审查先做严谨性审计，后面的契合度评估就能依据已经核实的证据。发现严重的文码不一致或虚构引用时，流程会暂停，等你决定是否继续。
- 如果稿件原本是为会议或其他期刊准备的，建议先跑 `fit-prescreen`。契合度偏弱时，流程会在评估后暂停。
- 盲审模拟放在最后。三位审稿人只看稿件，其他报告只在汇总时使用。
- `revision-recheck` 会先把上一轮结果归档到 `review_outputs/archive/`，并沿用原有的问题编号。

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
./install.sh --dest <skills-dir>
```

安装脚本中的 `--target` 只是常用技能目录的预设，不影响可以选用的大语言模型。

### 全局安装（以 Cursor 为例）

```bash
./install.sh --target cursor --scope user
```

等价的手动安装：

```bash
mkdir -p ~/.cursor/skills
cp -R . ~/.cursor/skills/nature-paper-reviewer
rm -rf ~/.cursor/skills/nature-paper-reviewer/.git
```

### 嵌入其他论文项目（以 Cursor 为例）

```bash
cd /path/to/paper-project
/path/to/nature-paper-reviewer/install.sh --target cursor --scope project --project .
```

上述命令会创建 `.cursor/skills/nature-paper-reviewer`。安装后请重启会话。

### 其他预设目录

```bash
./install.sh --target gemini --scope user
./install.sh --target claude --scope user
./install.sh --target codex --scope user
./install.sh --target all --scope user
```

### 可选参数

- `--copy`：复制文件。适用于宿主环境无法跟随软链接，或需要把技能提交进论文仓库的情况。
- `--with-subskills`：把各子技能同时安装到技能目录顶层。只在所用工具无法发现嵌套技能时使用，Cursor 不需要这个参数。

## 使用

下面的示例采用斜杠命令。请按所用工具的方式调用技能，例如直接说明技能名称。

完整审查：

```text
/nature-paper-reviewer 请对当前目录下的 main.tex 和 src/ 代码库执行完整的 NMI 审稿。
```

指定流程：

```text
/nature-paper-reviewer 用 fit-prescreen 流程评估 main.tex 是否适合改投 NMI。
```

单独调用一个子技能，例如代码修改后复查文码一致性：

```text
/nmi-rigor-code-auditor 仅重新核对方法第 3.2 节与 model.py 的超参数一致性。
```

其他可单独调用的子技能：

- `/nmi-fit-advocate`
- `/nmi-compliance-editor`
- `/nmi-blind-committee`

如果所用工具无法直接调用子技能，可以让编排器只运行其中一个：

```text
/nature-paper-reviewer 只运行 nmi-fit-advocate，评估 main.tex。
```

在对话界面中使用时，附上技能文件和论文后输入：

```text
请按照所附 SKILL.md 及其引用的流程和子技能指令，对这篇论文执行完整的 NMI 审稿，并给出修订建议。
```

完整审查的输出文件：

```text
review_outputs/
├── rigor_code_audit.md
├── nmi_fit.md
├── nmi_compliance.md
├── review_r1.md
├── review_r2.md
├── review_r3.md
├── blind_committee.md
├── meta_review.md
└── concerns_table.csv
```

## 各子技能的审查内容

**`nmi-rigor-code-auditor`**：检查基线是否公平、消融是否完整、统计是否充分、引用是否存在幻觉，以及文稿方法描述与代码是否一致。严重不一致会标记为 `[CRITICAL CODE-TEXT MISMATCH]`。

**`nmi-fit-advocate`**：追问这篇论文为何应发表在 NMI，而不是 NeurIPS 或 ICML；标出过度断言；并写出魔鬼代言人式的拒稿叙事。

**`nmi-compliance-editor`**：按本技能采用的现行 NMI 研究论文阈值进行合规审查：

- 正文不超过 3,500 词，不含摘要、方法、参考文献与图注
- 摘要不超过 **150** 词，且不引用文献
- 正文图表合计不超过 6 个
- 不设独立的相关工作章节
- 若选择双盲审稿，则扫描身份泄露
- 方法部分须披露生成式人工智能的使用，并写明模型名称与版本
- 不得使用生成式人工智能绘制的图像

**`nmi-blind-committee`**：产出三份已冻结的审稿报告和一份综合评审。

辅助脚本只需 Python 3，可以在任何环境中单独运行：

```bash
python3 agents/nmi-compliance-editor/scripts/count_manuscript.py manuscript.tex
python3 agents/nmi-compliance-editor/scripts/scan_anonymization.py manuscript.tex --also src --term "Author Name"
python3 scripts/export_concerns_csv.py --input-dir review_outputs
```

## 扩展

新增子技能时，在 `agents/` 下创建与技能名同名的目录，在 `references/concern-schema.md` 中登记它的来源名和问题编号前缀，再把它加入 `SKILL.md` 和 `references/workflows.md`。调整已有流程的顺序只需修改 `references/workflows.md`。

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

A paper review and revision skill that works with any large language model. It helps authors review and revise manuscripts to meet Nature Portfolio submission standards, with specific thresholds set for Nature Machine Intelligence (NMI). The project brings together several independent review skills covering experimental rigor and method-to-code consistency, journal fit, NMI compliance, and a three-reviewer blind simulation. One orchestrator combines them into different review workflows.

This repository is a complete, independently publishable skill package. Copy or symlink it into another paper project, or install it globally, and use it as an AI review tool before an NMI submission.

## Model compatibility

This skill consists of general Markdown instructions, review rules, and templates, and is independent of any model, vendor, or development tool. Gemini, Grok, DeepSeek, Claude, GPT, and any other large language model can use it in the same way.

- **Agent tools that load skills**: install this repository into the tool's skill directory and let the tool load it automatically.
- **Chat interfaces, API calls, or custom agents**: give the model `SKILL.md`, each sub-skill's `SKILL.md`, and the rules and templates they reference, together with the paper, and ask the model to follow those instructions.

Web search, file writing, and script execution depend on the tools available in your environment. Without them, the model can still complete the review, return reports with the same structure in the conversation, and state which checks were limited.

## Architecture

```text
User request
    │
    ▼
Orchestration  SKILL.md, references/workflows.md
               choose a workflow, order skills, pass reports, decide whether to continue
    │
    ▼
Sub-skills     agents/nmi-rigor-code-auditor    rigor, citations, method-to-code
               agents/nmi-fit-advocate          journal fit + devil's advocate
               agents/nmi-compliance-editor     length and figure caps, anonymization, AI disclosure
               agents/nmi-blind-committee       3-reviewer blind simulation + meta-review
    │
    ▼
Shared         references/, templates/, scripts/
               concern format, runtime conventions, report templates, tracker export
```

```text
nature_paper_reviewer/
├── SKILL.md
├── README.md
├── LICENSE
├── install.sh
├── references/
│   ├── workflows.md
│   ├── concern-schema.md
│   └── runtime.md
├── agents/
│   ├── nmi-rigor-code-auditor/
│   ├── nmi-fit-advocate/
│   ├── nmi-compliance-editor/
│   └── nmi-blind-committee/
├── scripts/
│   └── export_concerns_csv.py
└── templates/
    ├── meta_review_template.md
    ├── ai_disclosure_template.md
    └── report_template.md
```

Each sub-skill's folder name matches its skill name and describes only its function. Execution order, report handoffs, and stop conditions all live in `references/workflows.md`. Each sub-skill writes a separate report under the **paper project's** `review_outputs/` directory. After each sub-skill, the orchestrator lists the main blockers and asks whether to revise immediately or continue.

## Recommended workflows

| Workflow | When to use | Order |
|---|---|---|
| `full-review` | A complete pre-submission review; the default | Rigor audit → fit assessment → compliance check → blind simulation |
| `fit-prescreen` | Deciding whether to submit or retarget to NMI | Fit assessment → compliance check |
| `revision-recheck` | Rechecking after revisions | Rerun sub-skills that still have unresolved concerns |
| `single` | One specific check | The one named sub-skill |
| `custom` | Your own combination | The sub-skills and order you specify |

Guidance:

- The full review starts with the rigor audit so that the fit assessment builds on verified evidence. If a critical code-text mismatch or a fabricated citation turns up, the workflow pauses until you decide whether to continue.
- If the manuscript was prepared for a conference or another journal, start with `fit-prescreen`. The workflow pauses after the assessment when the fit is weak.
- Run the blind simulation last. The three reviewers see only the manuscript, and other reports are used only during synthesis.
- `revision-recheck` archives the previous results under `review_outputs/archive/` first and keeps the existing concern IDs.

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
./install.sh --dest <skills-dir>
```

The `--target` values in the install script are only presets for common skill directories. They do not limit which large language model you can use.

### Global install (Cursor example)

```bash
./install.sh --target cursor --scope user
```

Equivalent manual install:

```bash
mkdir -p ~/.cursor/skills
cp -R . ~/.cursor/skills/nature-paper-reviewer
rm -rf ~/.cursor/skills/nature-paper-reviewer/.git
```

### Embed in another paper project (Cursor example)

```bash
cd /path/to/paper-project
/path/to/nature-paper-reviewer/install.sh --target cursor --scope project --project .
```

This creates `.cursor/skills/nature-paper-reviewer`. Restart the session after install.

### Other preset directories

```bash
./install.sh --target gemini --scope user
./install.sh --target claude --scope user
./install.sh --target codex --scope user
./install.sh --target all --scope user
```

### Optional flags

- `--copy`: copy the files. Use it when the host does not follow symlinks or when you want to commit the skill into a paper repository.
- `--with-subskills`: also install each sub-skill at the top level of the skill directory. Use it only when your tool cannot discover nested skills. Cursor does not need it.

## Usage

The examples below use slash commands. Invoke the skill the way your tool supports, for example by naming the skill directly.

Full review:

```text
/nature-paper-reviewer Run the full NMI review on main.tex and the src/ codebase in the current directory.
```

A specific workflow:

```text
/nature-paper-reviewer Use the fit-prescreen workflow to assess whether main.tex is suitable for retargeting to NMI.
```

A single sub-skill, for example to recheck method-to-code consistency after a code fix:

```text
/nmi-rigor-code-auditor Recheck only the hyperparameter consistency between Method section 3.2 and model.py.
```

Other sub-skills you can invoke directly:

- `/nmi-fit-advocate`
- `/nmi-compliance-editor`
- `/nmi-blind-committee`

If your tool cannot invoke sub-skills directly, ask the orchestrator to run just one:

```text
/nature-paper-reviewer Run only nmi-fit-advocate on main.tex.
```

In a chat interface, attach the skill files and the paper, then enter:

```text
Follow the attached SKILL.md and the workflow and sub-skill instructions it references to run the full NMI review on this paper, and give revision suggestions.
```

Output files of a full review:

```text
review_outputs/
├── rigor_code_audit.md
├── nmi_fit.md
├── nmi_compliance.md
├── review_r1.md
├── review_r2.md
├── review_r3.md
├── blind_committee.md
├── meta_review.md
└── concerns_table.csv
```

## What each sub-skill checks

**`nmi-rigor-code-auditor`**: Checks baseline fairness, ablation completeness, statistical support, citation hallucinations, and consistency between the manuscript method description and the code. Critical mismatches are tagged `[CRITICAL CODE-TEXT MISMATCH]`.

**`nmi-fit-advocate`**: Asks why the paper should appear in NMI rather than NeurIPS or ICML, flags overclaiming, and writes a devil's-advocate rejection narrative.

**`nmi-compliance-editor`**: Applies the current NMI Article thresholds used by this skill:

- Main text up to 3,500 words, excluding the abstract, Methods, references, and figure legends
- Abstract up to **150** words, with no references
- Up to 6 display items in total
- No standalone Related Work section
- Identity-leak scan when double-anonymized review is selected
- Methods disclosure of generative AI use, including model name and version
- No figures drawn with generative AI

**`nmi-blind-committee`**: Produces three frozen reviewer reports and one meta-review.

The helper scripts need only Python 3 and can run on their own in any environment:

```bash
python3 agents/nmi-compliance-editor/scripts/count_manuscript.py manuscript.tex
python3 agents/nmi-compliance-editor/scripts/scan_anonymization.py manuscript.tex --also src --term "Author Name"
python3 scripts/export_concerns_csv.py --input-dir review_outputs
```

## Extending

To add a sub-skill, create a folder under `agents/` with the same name as the skill, register its source name and concern ID prefix in `references/concern-schema.md`, and add it to `SKILL.md` and `references/workflows.md`. To reorder an existing workflow, edit only `references/workflows.md`.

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
