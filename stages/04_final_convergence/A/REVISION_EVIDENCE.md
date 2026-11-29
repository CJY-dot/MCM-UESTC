# 修订稿数据与证据核对清单

模型与实验采用已合并的 `5e30f12e0156c00505ede070c532c30c5b8d45c6`，论文底本为 `224c413`。修订从冻结 JSON 汇总抽取已有结果，保留各窗任务、重复数和指标语义。生成文件登记各公开来源的 Git LF 哈希。 [提取程序](../../../code/paper_stage04_evidence.py) · [论文汇总](../../../results/stage04.json)

| 位置 | 核对项 | 数据位置 |
| --- | --- | --- |
| Q1 完工与上界 | W06 确认任务 17 项、座包目标 6 项，基准完工 9 项、准点 3 项。独立枚举 131,072 个子集，封闭交接与完整完工口径下得到唯一 9 项最大集。 | [冻结排程](../../03_implementation/A/results/q1_summary.json) 的 `runs`，[独立枚举](../../03_implementation/C/Q1_REPRODUCTION_RECORD.json) 的 `coverage`、`witnesses` |
| Q1 净距和工艺 | 基准最小间距与门槛均为 4 个归一单位。门槛 6 时原排序找到 6 项，备选找到 9 项且最小间距 8。原计划最大供钢重叠 42 s，排程保留炉序及单容量。 | [Q1 独立验收](../../03_implementation/C/Q1_INDEPENDENT_AUDIT.md) · [图源核对](FIGURE_MANIFEST.md) |
| Q2 历时与公告 | 账本 8,870 条，分区 4,765/1,148/1,647/1,310，前三组可用历时 2,258/556/774。CC3/L0 冻结比例模型和 LF1/L0 邻炉块的回顾留出 CDF 最大差分别为 0.203、0.087。49,653 条规范实际事件缺可见时刻。 | [B 样本](../../03_implementation/B/Q2_EVIDENCE_SUMMARY.json) 的 `samples`，[A2 启用层](../../03_implementation/A/Q2_A2_EVIDENCE_MATRIX.json) 的 `windows.*.active_random_strata`，[可见性](../../03_implementation/B/q2_window_manifest.json) |
| Q2 历史窗口 | 24 组配置、6,000 组配对、18,000 次仿真。25,407 次成功派车每次只有一项任务，56,806 个是任务与车辆组合。缺服务许可的 8 条运输腿仍在相应 EF 分母。 | [冻结策略汇总](../../03_implementation/A/q2_results/q2_summary.json) 的 `experiments`，[归档核对](../../03_implementation/A/Q2_A2_EVIDENCE_MATRIX.json) 的 `archived_priority_benchmark` |
| Q2 合成 S1/S2 | 每窗 500 组正式配对，准点均由 1/2 到 2/2。S1 空载移动少 200 车秒，共同完工组等待由 2,206.16 降到 1,996.75 s。S2 完工差 +0.338，95% 区间 [0.296396, 0.379604]。共同完工组等待由 1,409.00 增至 1,633.25 s。 | [正式配对](../../03_implementation/A/Q2_A2_EVIDENCE_MATRIX.json) 的 `synthetic.formal`，[最终复算](../../03_implementation/C/Q2_FINAL_CLOSURE_REPORT.md) |
| Q2 等待与敏感性 | 等待缺起点及窗末右截尾分别保留。相邻供钢间隔为风险代理。灵敏度表取分位缓冲策略均值，名义组每窗 500 次、单因素组各 200 次。 | [等待与车时](../../03_implementation/A/Q2_METRIC_SUPPLEMENT_SUMMARY.json) 的 `experiments`，[条件敏感性](../../03_implementation/A/q2_results/q2_summary.json) 的 `experiments.*.statistics` |
| Q3 F 系列 | 36 对、108 次运行。F3B 中 C 的三次恢复为 2,180.5 s，A/B 的截尾下界 2,580 s。F4 高延迟档只建立超过计划软目标的下界。 | [基础结果](../../03_implementation/C/q3_experiment_summary.json) 的 `groups`，[独立复核](../../03_implementation/C/Q3_INDEPENDENT_REVIEW.md) |
| Q3 R 系列 | 四情景各两对，共 8 对、24 次。B/C 完工均 4/5。C 在 R1/R3/R4 各多一项准点，平均恢复耗时各缩短约 433.7 s，R2 同为 1,687 s。A 全部右截尾，B/C 全部观察到恢复。四组的最小连续间距均为 16 m。 | [R 系列](../../03_implementation/C/q3_revision_summary.json) 的 `groups.*.policies.*.{metrics,recovery,interlock_times}`，[返修复核](../../03_implementation/C/Q3_REVISION_REPORT.md) |

座包准点按到期目标作分母，EF 绑定完工按确认运输腿作分母。Q2 供钢间隔只反映可观察的风险。整体生产计划完成率和实际断浇尚缺分母及可靠观测。R 系列图使用公开分组均值及右截尾下界。
