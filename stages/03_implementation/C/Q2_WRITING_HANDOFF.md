# Q2 · 论文写作交接

## 1. 答题主线

从 Q1 的炉次计划、合法 EF 运输和行车状态出发。把可辨认的工序历时变成条件随机量，由事件推进物理就绪、来源位接收、起吊、座包、开浇、终浇和空包回程。用含加减速、档位和局部降速的五车轨迹约束每个派车候选，再用相同冻结扰动对照 FCFS、Tight Margin 和 Quantile Buffer。两窗 G0 给条件历史表现，S1/S2 给共享行车时的机制证据。 [题问 Q2](../../../problem/questions.json) · [题意拆解](../../../problem/problem_decomposition.md#4-场景-2--随机工序时间与行车动力学) · [统一模型](../../02_modeling/model_spec.md#5-q2--随机事件传播与带动力学的派车) · [实现契约](../../02_modeling/implementation_contract.md)

## 2. 模型、单位和代码

| 部分 | 论文表达与参数来源 | 实现 |
| --- | --- | --- |
| 计划均值与经验秒数 | 若工序 $u$ 的正实际历时 $d_u$ 与正计划历时 $\mu_u$ 来自同义端点，设 $R=d_u/\mu_u$，按训练有效权重得 $\bar R_w=\sum_i w_iR_i/\sum_iw_i$，以 $D_u=\mu_u R/\bar R_w$ 构造均值为 $\mu_u$ 的秒数。冻结 CC3/L0 用算术均值归一的对数正态比例。LF1/L0 用历史处理秒数和相邻炉序块，无法成块时经验回退。2#/3# 翻渣用正服务秒数。转炉及准备按条件计划和事件推进。 | [B 校准](../B/Q2_CALIBRATION_REPORT.md) · [分层、共用随机带和预报](../../../code/dispatch/q2_random.py) |
| 时间分割 | 8,870 条账面记录按整浇次和时间分为训练 4,765、选模验证 1,148、最终回顾留出 1,647，剔除 1,310。实际入模 2,258/556/774。保留分层回退及块位置。CC3/L0 的训练/验证/留出为 106/43/44，留出 P90 比率误差 0.03723，经验 CDF 最大差 0.20299。LF1/L0 为 150/43/53，邻对块 P90 误差 192 s、CDF 差 0.08653。经验对照 187 s、0.08755。 | [B 校准入口](../../../code/data/q2_calibration.py) · [A2 实际消费层](../A/Q2_A2_GAP_CLOSURE_REPORT.md#实际启用的历时模型) · [C 留出复算](Q2_POSTFIX_EVIDENCE_REVIEW.md#3-c-q2-02-样本来源分区和随机模型) |
| 事件传播 | 同工序开始 $B_u$、结束 $C_u=B_u+D_u$，后序释放服从工艺弧 $r_j\ge C_u+\tau_{uj}$，$\tau_{uj}$ 为配置的传递或准备时间（s）。入源位 $E_j\ge r_j$ 另受资源与持有约束，起吊 $P_j\ge E_j$。源位、车、接收方按事件交接保持唯一持有。容量用半开区间 $[s_i,e_i)$ 上的 $\sum_i q_i\mathbf{1}_{[s_i,e_i)}(t)\le C_{\rm res}$。先排空同刻事件再提交候选。 | [事件和资源状态](../../../code/dispatch/q2_scheduler.py) · [独立检查](q2_event_audit.py) |
| 信息与配对 | 以主种子、重复号、炉次、工序、事件、设备生成稳定事件键。邻对按计划绑定位置并在每块选一次。模拟器持有实现值，策略使用已知计划、训练预测和已公告事件。冻结模拟取公告时刻等于事件发生时刻。原历史源位到达和公告待核，模型内等待从已声明事件起算。 | [随机键](../../../code/data/q2_schema.py) · [策略/模拟边界](../../../code/dispatch/q2_random.py) · [B 数据交接](../B/Q2_DATA_HANDOFF.md) |
| 候选和三策略 | 对任务 $j$ 先选最早可行交付车 $k_j=\arg\min_k(\hat d_{jk},k)$，交付时刻为 $\hat d_j$，起吊前须满足可吊、总吊重、站对和资格。无合法后续停车的候选不提交。FCFS 按释放时点和稳定键。Tight Margin 按 $m_j=d_j^{\rm target}-\hat d_j-\hat L_j$ 从小到大。Quantile Buffer 按 $m_j-\sum_{u\in{\rm path}(j)}[Q_{u,q}-\widehat\mu_u]_+$，缓冲沿有目标的前向工序累积。$d_j^{\rm target}$、下游预计时间 $\hat L_j$ 和预测均以秒计。无计划目标的排序余量为 $+\infty$。$q$ 主设 0.90，另做 0.75/0.95，累积量是边际正缓冲之和。 | [候选、停车及排序](../../../code/dispatch/q2_scheduler.py) · [训练期预测分位](../../../code/dispatch/q2_random.py) |
| 运动与五车净距 | 每段 $x_k(t_0+u)=x_0+v_0u+\tfrac12 au^2$，$v_k(t_0+u)=v_0+au$。单位 m、s、m/s、m/s²。各段边界拼接位置与速度，受当前载荷、档位和空间限速约束。相邻 $g(u)=x_{k+1}-x_k$ 的最小值在共同区间端点及落在段内的相对速度零点检查，要求 $g\ge D_{k,k+1}$。两台 150 t 保留占轨，三台 450 t 执行获准派车。B 名义基准净距为 16 m，敏感性 12/24 m。示例重载巡航/接近/爬行速度上限 0.40/0.30/0.20 m/s、加速/减速幅值 0.016/0.020 m/s²，均为获准条件参数。 | [B 参数包](../B/q2_parameter_pack.json) · [分段运动与连续净距](../../../code/dispatch/q2_motion.py) · [独立五车复核](q2_motion_audit.py) |
| 指标 | EF 运输交付、绑定工序完工、计划座包、开浇和终浇写出各自分母。累计等待用阶段事件差，窗 $H$ 中起算 $a$ 但无终点记下界 $H-a$，缺起点单列。五车轨迹按互斥段分类，总车秒 $5H$，制动是运动子项。前炉 ${\rm supply\_end}$ 至后炉 ${\rm supply\_start}$ 的时间差用作供钢风险代理。 | [指标和截尾](../../../code/dispatch/q2_metric_supplement.py) · [里程碑](../../../code/dispatch/q2_a2_evidence.py) · [C 复算](Q2_POSTFIX_EVIDENCE_REVIEW.md#5-pr-15-归档指标独立复算) |

## 3. 实验设计、表格和释义

硬约束先于策略排序。合成实验按每次完成数、准点数、未交座包数、已交迟到秒数的预设字典序比较。用同覆盖的等待和运行时间解释代价，发生率以各自责任分母为准。三种在线策略给出可行构造和对照结果，全局最优性待独立证明。 [统一模型目标](../../02_modeling/model_spec.md#3-分层目标与指标) · [A2 字典序对照](../A/Q2_A2_STRATEGY_COMPARISON.md#4-配对结果与解释)

**历史 G0。** W01/W07 各 12 条件，主/严格组各 500，其余各 200。每个窗—条件内以同一重复为配对单位，三种实现共享随机带、候选机制和信息。配对差为后列策略减前列策略的逐重复差。展示均值、P10/P50/P90（标明可用版本）、样本量、方向与配对均值区间。窗间不合并作现场样本，严格座包和允许迟到的诊断分别显示。主条件表见闭合报告，每窗的每个策略都用同一个固定分母。 [A 指标](../A/Q2_METRIC_SUPPLEMENT.md) · [C 归档验收](Q2_POSTFIX_EVIDENCE_REVIEW.md)

**合成 S1/S2。** 人工 L0 两炉共享同一台具起吊资格的 3#450，五条确认 EF 腿、两个座包目标。S1 为 6,000 s，S2 仅截为 3,000 s。每组独立读取 40 先导与 500 正式重复，种子 20261129，分别用 0–39 和 40–539，布局/净距单因素对照各 40。正式两组同一重复的历时带配对。量化两策略相对 FCFS，也明确列两余量策略互比。正文同时给准点、EF 完工和共同完工等待，注明共同集合与全名册口径。 [A 实验设计与表格](../A/Q2_A2_STRATEGY_COMPARISON.md) · [C 补算账本](Q2_CLAIM_EVIDENCE_LEDGER.json)

**论断顺序。** 先给过程可复现性，再写 G0 25,407 次成功承诺只含单任务、观察必要筛查的六点被严格续排证书解释，最后给受控竞争的收益和等待权衡。用 G0 子集的 288 次停车诊断支持有限搜寻结论。把 S1/S2 的零缓冲与两种余量规则完全相同放在同一段，明确分位缓冲的独立效用仍待识别。 [A2 检查点与停车](../A/Q2_A2_STRATEGY_COMPARISON.md#2-六个时点与停车尾段) · [C 结论](Q2_FINAL_CLOSURE_REPORT.md)

### 英文正文表述

> Under the frozen EF model, all three dispatch rules made the same commitments in both historical windows. In the controlled shared-crane experiments, the two margin rules increased the number of on-time ladle seatings from one to two per replicate. In the shorter window, they raised mean EF completions from 4.000 to 4.338 of five, while increasing observed waiting among commonly completed tasks by 224.25 s. Both competing tasks received zero quantile buffer. The incremental effect of quantile buffering remains unidentified in this design.

## 4. 形成稿件前的责任交接

- A 将固定分母、连铸里程碑、供钢风险代理和 S1/S2 配对表分别接入正式文稿，按 Workbench 的结果引用流程同步获准数值，并核对图表计划。不用独立补算覆盖已有冻结原件。 [图表计划](Q2_FIGURE_TABLE_PLAN.md)
- B 和现场联络人补齐同义计划工序端点、八条确认 EF 任务的授权路线、来源位实到及公告、外部资源和实际供钢判据。实测几何与运动参数需现场确认。 [B 待证边界](../B/Q2_EVIDENCE_AUDIT.md)
- C 保留冻结归档和复算证据。组长决定模型范围和正文采纳，依团队阶段门另行决定后续工作。 [A2 修复复审](Q2_C_A2_FIX_REVIEW.md)
