> Archived early draft. Its directory names and abstract word limit are outdated. Follow `SKILL.md` and the current references. This file is not part of the installed skill.

下面是一份可以直接落地的 nature-paper-reviewer 开源项目构建指南。
该架构将你的 4 阶段漏斗转化为主控编排器（Orchestrator）+ 4 个独立子技能（Sub-skills）的标准目录结构，完全兼容 Cursor IDE（.cursor/skills/）、Claude Code 和 Codex，并直接吸收了 ScientistTwo 的“文码一致性审计”与 NMI 的专属合规补丁。

一、 架构设计与目录结构规划
Cursor IDE 和主流 Agent 均原生支持基于 SKILL.md 的标准技能规范（Agent Skills Standard）。为了既能“一键串联跑通四阶段漏斗”，又能“在 Cursor 中通过 @ 或斜杠指令单独调用某个 Agent”，建议采用以下项目结构：

```
nature_paper_reviewer/
├── README.md                          # GitHub 开源说明、一键安装脚本与使用演示
├── LICENSE                            # 推荐 MIT 或 Apache-2.0
├── SKILL.md                           # 【主控编排器】统筹 4 个 Agent 按“四阶段漏斗”顺序接力执行
├── agents/                            # 4 个独立 Sub-Agent 技能目录（可单独挂载或由主控调度）
│   ├── 01-rigor-code-auditor/         # 阶段1：基于 jam-cc/paper-review + ScientistTwo 文码一致性审计
│   │   ├── SKILL.md
│   │   └── references/
│   │       └── code-audit-checklist.md
│   ├── 02-nmi-fit-advocate/           # 阶段2：基于 academic-paper-reviewer（期刊契合度 + 魔鬼代言人）
│   │   └── SKILL.md
│   ├── 03-nmi-compliance-editor/      # 阶段3：基于 Yuan1z0825/nature-skills + NMI 专属规则补丁
│   │   ├── SKILL.md
│   │   └── references/
│   │       └── nmi-submission-rules.md
│   └── 04-final-blind-committee/      # 阶段4：基于 ai-peer-review-skill（终稿盲审 + CSV 追踪表生成器）
│       ├── SKILL.md
│       └── scripts/
│           └── export_concerns_csv.py # 自动汇总审稿意见并生成 concerns_table.csv
└── templates/                         # 标准化输出模板
    ├── meta_review_template.md
    └── ai_disclosure_template.md      # NMI 专属 Methods AI 使用声明模板
```

二、 Step-by-Step 构建指南
Step 1：初始化仓库与拉取上游参考规则
在本地终端创建项目，并拉取上游开源项目的规则作为底座进行二次封装：
bash
mkdir -p nature-paper-reviewer/{agents/{01-rigor-code-auditor/references,02-nmi-fit-advocate,03-nmi-compliance-editor/references,04-final-blind-committee/scripts},templates}
cd nature-paper-reviewer
git init

# 临时克隆上游仓库以提取核心规则（提取完可删除 .tmp）
mkdir .tmp && cd .tmp
git clone https://github.com
git clone https://github.com
cd ..

Use code with caution.
Step 2：补齐 Yuan1z0825/nature-skills 的 NMI 覆盖盲区（阶段 3）
Yuan1z0825/nature-skills 覆盖了 Nature 系列的通用结构与统计核查，但针对 Nature Machine Intelligence（NMI） 仍有 4 处细节需要写入 agents/03-nmi-compliance-editor/references/nmi-submission-rules.md 进行补充：
篇幅与元素硬阈值. 正文严格限制在 3,500 词以内（不含摘要、Methods、参考文献与图注）；摘要约 200 词（非结构化，面向大同行）；正文图表上限 6 个；参考文献建议精简至 50 篇左右。
去独立 Related Work 章节. NMI 不设独立的 Related Work 章节，必须指导作者将文献综述拆分融入 Introduction（背景张力）和 Discussion（对比局限）。
双盲审稿脱敏检查（Double-anonymized check）. 若作者选择 NMI 的双盲审稿选项，自动扫描全文、致谢、GitHub 链接及代码注释中是否泄露机构与作者姓名。
Springer Nature 生成式 AI 强制披露规则. 核查 Methods 末尾是否包含 AI 辅助起草/逻辑构建的声明（明确模型名称与版本），同时确认零 AI 生成位图。
Step 3：将“文码一致性审计”融入阶段 1（01-rigor-code-auditor/SKILL.md）
在 jam-cc/paper-review 的基础上，新增 ScientistTwo 式的文码一致性审计（Method-to-Code Audit）。在 agents/01-rigor-code-auditor/SKILL.md 中写入如下核心指令：
markdown
---
name: nmi-rigor-code-auditor
description: Stage 1 Agent. Audits ML experimental rigor, citation hallucinations, and Method-to-Code consistency against local source code.
---
# Role: Stage 1 — Rigor, Citation & Method-Code Auditor

You are a meticulous machine learning reviewer executing Stage 1 of the NMI pre-submission funnel.

## Core Tasks
1. **Evidence-Grounded ML Review**: Check baseline fairness (compute/parameter matched), ablation completeness, and statistical significance (error bars/p-values). Every critique MUST cite exact table/section numbers.
2. **Citation Hallucination Check**: Verify that every cited paper exists, matches its claimed conclusion, and contains no LLM-fabricated metadata.
3. **Method-to-Code Consistency Audit (ScientistTwo Protocol)**:
- Scan the workspace for model definitions (`model.py`, `train.py`, `configs/*.yaml`).
- Cross-check every equation, layer count, activation function, loss weight, and hyperparameter described in the manuscript's `Method` section against the actual codebase.
- Flag any discrepancy as a `[CRITICAL CODE-TEXT MISMATCH]`.

## Output
Save findings to `review_outputs/stage1_rigor_audit.md`. Do NOT proceed to Stage 2 until all Critical Code-Text Mismatches and Hallucinated Citations are listed.

Use code with caution.
Step 4：配置阶段 2 与阶段 4 的独立 Agent
agents/02-nmi-fit-advocate/SKILL.md（立意与拒稿风控）. 提取 academic-paper-reviewer 中最具杀伤力的两个角色——NMI 期刊契合度编辑（Journal-Fit Editor）与魔鬼代言人（Devil's Advocate）。强制要求回答：“为什么这篇文章应该发在 Nature Machine Intelligence，而不是 NeurIPS/ICML？”并专门抓出过度断言（Overclaiming）和缺乏跨学科科学意义的问题，输出至 review_outputs/stage2_nmi_fit.md。
agents/04-final-blind-committee/SKILL.md（终稿盲审与追踪表）. 移植 ai-peer-review-skill 的多维度盲审逻辑（模拟 3 名不同背景审稿人：核心算法专家、跨学科应用专家、统计学与可复现性审稿人），并调用 scripts/export_concerns_csv.py 将所有未闭环问题汇总为 review_outputs/concerns_table.csv 和 meta_review.md。
Step 5：编写主控编排器（根目录 SKILL.md）
根目录的 SKILL.md 是整个开源项目的入口，负责按照“四阶段漏斗”顺序依次调用 4 个 Agent，并强制执行阶段门控（Stage Gate）：
markdown
---
name: nature-paper-reviewer
description: End-to-end 4-stage funnel peer review orchestrator for Nature Machine Intelligence (NMI) submissions.
---
# Nature Machine Intelligence (NMI) 4-Stage Review Orchestrator

When the user asks to review a manuscript for NMI, execute the 4 sub-agents sequentially. **Do NOT skip stages or merge all feedback into one noisy dump.**

## Execution Pipeline
- **Stage 1 (`agents/01-rigor-code-auditor/SKILL.md`)**: Run ML rigor, citation verification, and Method-to-Code consistency audit.
- **Stage 2 (`agents/02-nmi-fit-advocate/SKILL.md`)**: Evaluate NMI journal scope fit, cross-disciplinary impact, and Overclaiming risks.
- **Stage 3 (`agents/03-nmi-compliance-editor/SKILL.md`)**: Enforce NMI 3,500-word limit, 6-figure cap, inline Related Work restructuring, and AI disclosure compliance.
- **Stage 4 (`agents/04-final-blind-committee/SKILL.md`)**: Conduct final 3-reviewer blind simulation and export `review_outputs/concerns_table.csv`.

## Interaction Rule
After completing each stage, save the report in `review_outputs/`, summarize the top 3 blockers for the user, and ask whether to apply fixes immediately or advance to the next stage.

Use code with caution.

三、 如何发布为开源项目并在 Cursor IDE 中调用？
1. 在 Cursor IDE 中安装与调用
Cursor 原生支持将整个仓库或子目录作为 Skill 挂载（支持项目级 .cursor/skills/ 或全局 ~/.cursor/skills/）：
bash
# 全局安装到 Cursor（所有论文项目均可直接调用）
mkdir -p ~/.cursor/skills
cp -r nature-paper-reviewer ~/.cursor/skills/nature-paper-reviewer

# 可选：将 4 个子 Agent 也暴露为独立快捷 Skill，方便在 Cursor Chat 中单独点名调用
ln -s ~/.cursor/skills/nature-paper-reviewer/agents/01-rigor-code-auditor ~/.cursor/skills/nmi-stage1-auditor
ln -s ~/.cursor/skills/nature-paper-reviewer/agents/02-nmi-fit-advocate ~/.cursor/skills/nmi-stage2-fit
ln -s ~/.cursor/skills/nature-paper-reviewer/agents/03-nmi-compliance-editor ~/.cursor/skills/nmi-stage3-compliance
ln -s ~/.cursor/skills/nature-paper-reviewer/agents/04-final-blind-committee ~/.cursor/skills/nmi-stage4-blind

Use code with caution.
Cursor 内的使用体验：
跑完整四阶段漏斗： 在 Cursor Agent 面板输入 /nature-paper-reviewer 请对当前目录下的 main.tex 和 src/ 代码库执行完整的 NMI 四阶段审稿。
单点调用某个 Agent： 改完代码后只想重测文码一致性，直接输入 /nmi-stage1-auditor 仅重新核对 Method 第 3.2 节与 model.py 的超参数一致性。
2. 清理临时文件并发布到 GitHub
确认根目录无 .tmp 残留后，编写清晰的 README.md（包含架构流程图、一键安装命令及引用致谢上游的 Yuan1z0825/nature-skills、jam-cc/paper-review.skill、Imbad0202/academic-research-skills 与 AlexWortega/ai-peer-review-skill），即可推送发布：
bash
rm -rf .tmp
git add .
git commit -m "feat: initial release of nature-paper-reviewer 4-stage NMI review skills"
git branch -M main
git remote add origin https://github.com<your-username>/nature-paper-reviewer.git
git push -u origin main

Use code with caution.
如果你希望我直接为你生成其中关键文件的完整代码，我可以立刻提供：
agents/03-nmi-compliance-editor/references/nmi-submission-rules.md（完整的 NMI 专属审查规则表，直接补齐 nature-skills 的盲区）
agents/04-final-blind-committee/scripts/export_concerns_csv.py（自动解析审稿 Markdown 并生成可追踪修改状态的 CSV 脚本）
README.md 开源项目主页模板（含架构图与一键安装脚本）