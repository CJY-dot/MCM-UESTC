# Stage 04 收敛与写作工作底稿

本轮以 PR #22 合并后的 `main` 提交 `5e30f12e0156c00505ede070c532c30c5b8d45c6` 为基线，在 `stage04-final-convergence-a` 组织中文论文和可复现图表。三问沿用 [统一模型](../../02_modeling/model_spec.md)、[实现契约](../../02_modeling/implementation_contract.md) 和 [EF 范围修订](../../02_modeling/model_scope_revision.md)。

| 步骤 | 冻结依据与操作 | 交付 |
| --- | --- | --- |
| 证据登记 | 逐问核对题目、规范、独立验收及版本匹配的结果文件。区分实测、推导、参数假设、条件回放和故障注入 | [证据登记](EVIDENCE_REGISTER.md)、[结论—证据矩阵](CLAIM_EVIDENCE_MATRIX.csv) |
| 模型收敛 | 统一炉次事件、唯一持有、接收容量和共轨约束，区分 Q1 的归一化距离与 Q2/Q3 的条件米制尺度 | [中文正文](../../../paper/sections/zh/)、[指标台账](DATA_METRIC_LEDGER.md) |
| 图表 | 从已验收的轨迹和汇总提取数据，以匿名相对时间绘制 Q1 轨迹，按实际重复规模呈现 Q2 和 Q3 | [图表计划](FIGURE_TABLE_PLAN.md)、[图表清单](FIGURE_MANIFEST.md) |
| 写作 | 按现有九章组织问题、约束、求解与证据。保留承诺书、摘要表单、字体、版式及页码 | [中文编译入口](../../../paper/main.tex) |
| 交付 | 同步 Workbench 数值，检查数学与分母口径，编译后核对计数页、正文与附录 | [初稿审查](FINAL_DRAFT_AUDIT.md)、[交接及复现](HANDOFF.md) |

校赛修订版为 PR #21 的中文版 LaTeX 模板。其授权对照原件为本地 `docs/校赛word模板/2027年校赛论文模板.docx`，本轮只读核对各节纸张和页边距。Word 设定为 Letter，上下 1 英寸、左右 0.75 英寸，与 LaTeX 导言一致。总计数包括摘要、目录、正文及参考文献。按 B 题原文，AI 使用报告接在原附录之后，与承诺书和附录均在计数区间之外。[模板交接](../../04_paper_plan/B/LATEX_TEMPLATE_HANDOFF.md)

本轮用项目的 Mathodology Workbench 同步数值并编译检查，使用已安装的 Mathodology 图表规范、研究论文写作和 Nature Figure 规范。图由 Python 与 Matplotlib 绘制。 `academic-figure-prompt` 可用，当前数值图与流程图均由可编辑脚本生成。项目和用户技能目录中未检出 PaperSpine 或独立的 Supervisor Figure Design Advisor。
