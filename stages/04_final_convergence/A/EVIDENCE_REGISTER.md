# Stage 04 论文证据登记

正式基线为 PR #22 合并后的 `5e30f12e0156c00505ede070c532c30c5b8d45c6`。本阶段用 [数值提取脚本](../../../code/paper_stage04_evidence.py) 读取十三个冻结 JSON，生成 [论文数值与表格](../../../results/stage04.json)。结果的 `provenance.source_sha256_lf` 按仓库 LF 字节记录源文件 SHA-256。已逐一与该提交的 Git 对象比对，十三个文件一致。图表使用同一基线及经核实的授权归档。

[结论—证据矩阵](CLAIM_EVIDENCE_MATRIX.csv) 标出论文位置、适用边界与证据状态。[统一指标台账](DATA_METRIC_LEDGER.md) 定义三问分母、截尾、配对与单位。论文证据状态使用 OBSERVED（观测）、DERIVED（由数据或数学关系推导）、ASSUMED（假设）、CONDITIONAL（指定情景下成立）、SYNTHETIC（合成输入或注入）、PENDING / UNKNOWN（未取得证据）。

## 冻结来源

| 主题 | 正式证据来源 | 基线历史与用途 |
|---|---|---|
| 原题及边界 | [子问题](../../../problem/questions.json) · [子问题拆解](../../../problem/problem_decomposition.md) · [范围修订](../../../stages/02_modeling/model_scope_revision.md) · [统一模型](../../../stages/02_modeling/model_spec.md) · [实现契约](../../../stages/02_modeling/implementation_contract.md) | 三问共享炉次事件、钢包持有、设备容量及五车共轨约束。仅 EF 为优化决策范围。 |
| Q1 结果与独立复算 | [A 公开结果](../../../stages/03_implementation/A/results/q1_summary.json) · [C 复现记录](../../../stages/03_implementation/C/Q1_REPRODUCTION_RECORD.json) · [参数登记](../../../stages/03_implementation/A/Q1_ASSUMPTION_REGISTER.md) | PR #7（`65663a7`）和 #8（`56736cf`）。\(9/17\) 的任务数证书依赖封闭交接，时空结果依赖场景参数。 |
| Q2 账本、分割与动力学 | [B 证据汇总](../../../stages/03_implementation/B/Q2_EVIDENCE_SUMMARY.json) · [校准](../../../stages/03_implementation/B/Q2_CALIBRATION_REPORT.md) · [参数包](../../../stages/03_implementation/B/q2_parameter_pack.json) · [动力学假设](../../../stages/03_implementation/B/Q2_MOTION_ASSUMPTIONS.md) · [窗口清单](../../../stages/03_implementation/B/q2_window_manifest.json) | PR #9（`6d8aa34`）及 #14（`79823e3`）。历史账本支持分布校准和覆盖统计，运动参数采用条件假设。 |
| Q2 历史条件、指标与合成比较 | [停车修复后汇总](../../../stages/03_implementation/A/q2_results/q2_summary.json) · [指标后处理](../../../stages/03_implementation/A/Q2_METRIC_SUPPLEMENT_SUMMARY.json) · [A2 证据矩阵](../../../stages/03_implementation/A/Q2_A2_EVIDENCE_MATRIX.json) · [C 独立台账](../../../stages/03_implementation/C/Q2_CLAIM_EVIDENCE_LEDGER.json) | PR #12（`788c267`）、#15（`b8e6808`）、#16（`dbebeb2`）及 #17/#18（`17fa1b9` / `17f0f78`）。W01/W07 的结论为历史任务结构下的条件模拟。S1/S2 仅支撑优先级机制。 |
| Q3 故障注入与返修 | [F 系列配置](../../../stages/03_implementation/C/q3_experiment_config.json) · [F 系列汇总](../../../stages/03_implementation/C/q3_experiment_summary.json) · [R 系列配置](../../../stages/03_implementation/C/q3_revision_config.json) · [R 系列汇总](../../../stages/03_implementation/C/q3_revision_summary.json) · [Q3 证据台账](../../../stages/03_implementation/C/Q3_EVIDENCE_LEDGER.json) | PR #22（`5e30f12`）。F 系列和 R1–R4 作为不同实验组报告。配置的 LF SHA 与对应结果声明一致。 |

## 本机授权档案状态

| 档案位置（相对项目根目录） | 本轮核验结果 |
|---|---|
| `local/stage03_a_q1/delivery/` | Q1 汇总原字节 SHA-256 为 `0cc74d2ef17bd44d1e402a62d85c88de169077e17880102dfcd493d1edf3a141`，与正式公开版本一致。真实逐任务结果保持本机。 |
| `local/stage03_a_q1_diagnostic/delivery/` | 查到诊断摘要、覆盖证书及连铸时序。覆盖证书 SHA-256 为 `ee11e816eeef6d16bd2e31210cd4f744eba191f9f10268ca126880cb4967da6c`。上界以 C 的独立枚举和基准见证作为论文依据。 |
| `local/stage03_a_q2/delivery_parking_fix/` | 清单 SHA-256 为 `c01157f16f3873e7699d53277fee580ce4769c1643ea805693becec61ef39673`。75 项归档输出逐项复核通过，含 24 份压缩轨迹批次。汇总原字节与正式公开版本一致。 |
| `local/stage03_q2_b/delivery/` | 清单中 6 项逐项原字节校验通过。图表与正文采用公开参数与独立审查摘要，完整校准明细保持本机。 |
| `local/stage03_a_q2_metrics/delivery/` | 当前工作区可访问，清单的 25 项输出逐项通过，清单 SHA-256 为 `409c14b213fcb1263d469c87fcb26e107daacfe1fc25d885c1d973a28c0b230d`。正文指标取公开、已独立复算的后处理汇总。 |
| `local/stage03_a_q2_a2/synthetic/` | 找到正式合成结果摘要，原字节 SHA-256 为 `8ff657bcdf6009203c862090ac18c2209fbfa2add654d0f80524c0006b118f4a`。论文取冻结 A2 矩阵及 C 的补算记录。 |
| `local/stage03_q3_c_fault_rescheduling/` | 本工作区未发现 C 交付中的私有最终复算目录。F 与 R 数值取合并后的公开结果 JSON，原字节复算和受测代码版本见 [C 返修记录](../../../stages/03_implementation/C/Q3_REVISION_REPORT.md)。 |

公开提取流程使用项目 Python 运行 `python -B code/paper_stage04_evidence.py`。脚本校核 Q1 两策略的独立见证、Q2 分母和汇总对账、Q3 组数及配置哈希。该流程无需本机生产原件，也没有重新执行仿真。
