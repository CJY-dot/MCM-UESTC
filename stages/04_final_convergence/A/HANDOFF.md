# Stage 04 中文初稿交接

基线为 PR #22 合入后的 `5e30f12e0156c00505ede070c532c30c5b8d45c6`。沿用校赛修订版版式。正文采用同一炉次事件网、唯一持有、接收位容量及 EF 五车净距约束，再分别加入确定性历时、随机历时和运动学、故障门控和滚动修复。

| 交付 | 位置 |
| --- | --- |
| 中文可编辑源码 | [编译入口](../../../paper/main.tex)、[九章正文](../../../paper/sections/zh/)、[中文摘要](../../../paper/frontmatter/summary_zh.tex)、[算法附录](../../../paper/appendix/appendix_zh.tex) |
| 论文图及源代码 | [图表清单](FIGURE_MANIFEST.md)、[Matplotlib 脚本](../../../code/paper_stage04_figures.py)、[图表目录](../../../figures/) |
| 表格数值和出处 | [数值及表格 JSON](../../../results/stage04.json)、[提取脚本](../../../code/paper_stage04_evidence.py)、[统一指标准则](DATA_METRIC_LEDGER.md) |
| 审查材料 | [证据登记](EVIDENCE_REGISTER.md)、[结论—证据矩阵](CLAIM_EVIDENCE_MATRIX.csv)、[初稿审查](FINAL_DRAFT_AUDIT.md) |

## 复现

在仓库根目录使用项目环境的 Python。用现成图表可直接编译。全部重新绘图另需经授权的 Q1 基准轨迹包 `local/stage03_a_q1/delivery/`，使用 `--public-only` 可从公开输入重绘其余五幅。编译生成的 `paper/main.pdf` 和 Workbench 中间文件保留在本机。 [图源与输入要求](FIGURE_MANIFEST.md)

```powershell
python -X utf8 -B code/paper_stage04_evidence.py
python -X utf8 -B code/paper_stage04_figures.py
python -B .agents/skills/mathodology-workbench/scripts/mtd.py sync
latexmk -cd -xelatex -interaction=nonstopmode -halt-on-error paper/main.tex
python -B .agents/skills/mathodology-workbench/scripts/mtd.py check --no-sync
```

正文数据引用由 `results/stage04.json` 同步，修改来源后先重跑提取脚本。页面计数以 `paper/main.aux` 的 `MainSolutionLastPage` 与 PDF 页眉为准。本地 Word 原件由模板交接指明。提交前由队员按校赛要求核对队号、承诺书日期与签名，并根据全队实际使用情况确认文末的 [AI 使用报告](../../../paper/appendix/ai_use_zh.tex)。

## 正文结论边界

- Q1 的 9/17 上界及见证只适用于规定的封闭交接和窗内完整完工。最小间距用归一单位报告，门槛较高的可行见证仍依赖同套模型条件。
- Q2 的原历史条件窗口共 6,000 组配对，任务排序缺少竞争。S1/S2 支持带条件的排序机制及等待代价，真实竞争窗口和公告时间证据仍缺。保持 EF 交付、绑定工序完工及座包准点三项分母，保留未交与截尾。
- Q3 的故障均为注入。R1–R4 每种两个重复，图用已发布的配对分组均值。独立检查支持给定状态和许可下的见证，物理不可行需另有必要条件证书。
- 实际断浇、全生产计划完成率、现场轨道尺度和全部外部交接能力仍未确定。相邻供钢间隔、座包未交和恢复时长分别采用其原统计口径。
