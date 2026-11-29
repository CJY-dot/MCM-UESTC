# Stage 04 中文初稿图表

## 正文插图

| 正文位置 | 图 | 读者应能核对的内容 |
| --- | --- | --- |
| 问题分析 | 钢包工艺流、EF 调度边界及三问框架 | 工艺路线随炉次变化。EF 五车、重空包任务与外部交接沿用同一事件和资源状态。 |
| Q1 结果 | W06 排程甘特图 | 比较条件性起吊等待、运输、工序等待和工位占用。显示匿名的 9 项完工任务及重空包类别，完工口径以正文表为准。 |
| Q1 结果 | W06 五车时空轨迹 | 两台 150 t 行车持续占轨。五车全窗轨迹中的最小间距为 4 个归一化单位。 |
| Q2 校准 | 启用层的样本划分与留出评价 | 并列显示各层训练、验证、回顾留出样本数及冻结模型的留出 CDF 最大差。3 号翻渣的两种模型使用同一分层样本。 |
| Q2 实验 | 三策略配对结果 | 历史来源条件窗与合成竞争分别标注。按相同条件和重复编号比较 EF 绑定完工和准点座包。 |
| Q3 模型 | 故障时钟与重调度流程 | 物理状态与策略信息分别推进，保留已执行前缀、占轨及钢包持有状态。 |
| Q3 实验 | R1–R4 策略结果 | 合成注入每情景 2 对，以准点和恢复耗时描述方法响应，截尾下界用箭头表示。完工及观察到恢复的次数用正文表补充。 |

[图源与复现说明](FIGURE_MANIFEST.md)

## 正文表格

| 正文位置 | 内容 | 对账材料 |
| --- | --- | --- |
| 数据与假设 | 数据来源、证据覆盖、主要符号及单位 | [范围修订](../../02_modeling/model_scope_revision.md) · [实现契约](../../02_modeling/implementation_contract.md) · [B 样本审计](../../03_implementation/B/Q2_EVIDENCE_SUMMARY.json) |
| Q1 结果 | W06 基准、条件上界及敏感性见证 | [C 独立复算](../../03_implementation/C/Q1_REPRODUCTION_RECORD.json) |
| Q2 运动模型 | 三类载荷的名义档位与加减速上限 | [B 冻结参数包](../../03_implementation/B/q2_parameter_pack.json) |
| Q2 实验 | 历史主条件状态和合成配对比较 | [停车修复后归档汇总](../../03_implementation/A/q2_results/q2_summary.json) · [补充指标汇总](../../03_implementation/A/Q2_METRIC_SUPPLEMENT_SUMMARY.json) · [A2 证据矩阵](../../03_implementation/A/Q2_A2_EVIDENCE_MATRIX.json) |
| 模型评价 | 各窗分位缓冲策略对轨道、初态、速度、净距和分布的敏感性 | [条件实验汇总](../../03_implementation/A/q2_results/q2_summary.json) |
| Q3 实验 | 基础故障与 R1–R4 追加情景 | [基础故障汇总](../../03_implementation/C/q3_experiment_summary.json) · [PR #22 追加故障汇总](../../03_implementation/C/q3_revision_summary.json) |
| 模型评价 | 已证实范围与待核条件 | [Q1 独立验收](../../03_implementation/C/Q1_INDEPENDENT_AUDIT.md) · [Q2 独立验收](../../03_implementation/C/Q2_C_INDEPENDENT_ACCEPTANCE.md) · [Q3 追加故障报告](../../03_implementation/C/Q3_REVISION_REPORT.md) |
