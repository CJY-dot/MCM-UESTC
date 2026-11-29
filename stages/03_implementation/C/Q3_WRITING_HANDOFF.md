# Q3 · 论文写作交接

## 答题结构

1. 用题面 10:30→10:35 构造 300 s 上游延迟。把可吊延后、行车共轨、工序和接收位约束接到 Q2 事件图。区分历史输入、模型条件量和人工注入。 [题问](../../../problem/questions.json) · [模型](Q3_MODEL_SPEC.md)
2. 画出实际发生、消息到达、状态冻结、局部修复、升级扩窗及检查并承诺动作的过程。保持炉次链及同浇次顺序，列出已继承和待调整的动作。 [实现](Q3_IMPLEMENTATION_REPORT.md)
3. 用 F0 核对 Q2 行为。F1/F2 展示各自工序门的效果，F3/F3B 给共享轨道和竞争机制，F4 报告准点、绑定完成、截止短缺、晚到见证及未判定。 [实验](Q3_EXPERIMENT_REPORT.md)

## 数学记号与核心式

设 $t_f,t_o,t_r,t_c$ 分别是物理发生、发生公告、物理恢复、恢复确认，单位 s。物理开工限制使用半开区间。策略信息为 $\mathcal I(t)=\sigma(\text{计划},\text{冻结预测},\text{截至 }t\text{ 已兑现事件及公告})$。上游根从标称就绪 $r_j^0$ 进入第一个门开时刻，实际取得来源位后才起吊。处理开始 $B_u$、完成 $C_u=B_u+D_u$。$D_u$ 是同配对共用的历时实现，单位 s。后继释放 $r_j\ge C_u+\tau_{uj}$，Q2 工序弧提供准备及交接时间。工位占用按实际交接开关。

对 EF 相邻车，在每个共同段检查 $g(u)=g_0+\Delta v\,u+\Delta a\,u^2/2\ge D_{kk'}$，端点及段内 $\Delta v+\Delta a\,u=0$ 参加评价。位置 m、速度 m/s、加速度 m/s²。带载受控停机的时间和位置是 $t_s=t_f+\delta+|v_f|/b$ 与 $x_s=x_f+v_f\delta+\operatorname{sgn}(v_f)v_f^2/(2b)$。$\delta$ 单位 s，制动幅值 $b$ 单位 m/s²。停驻继续占轨，原持有延续到合法卸载。 [B 条件参数](../B/q2_parameter_pack.json) · [运动与停机](../../../code/dispatch/q3_crane.py)

以最高允许速度和最大加减速幅值构造必要起停时长的乐观界，再计最早释放及不可绕过的前序。下界跨过硬界时，可给模型条件下的物理不可行证书。跨过软目标时报告必要延误与晚交见证。候选耗尽且没有证书保留未定。 [证书与恢复](../../../code/dispatch/q3_audit.py)

## 伪代码

~~~text
用共用计划与预测均值建立参考预约
对同一案例、历时带与注入日历运行 A、B、C
  在当前时刻执行门控，结算同刻物理事件
  更新已公告故障集，记录持有、工位及五车状态
  从资格、持有、容量、轨迹及停车生成候选
  A 只提交仍可兑现的参考动作
  B 保留闭包外参考动作，在闭包内按固定规则修复
  C 比较局部候选，需要时扩窗，用公共预测评估后续
  只提交通过物理校验的第一项动作
  推进到下一事件或参考预约时点
用完整事件与连续轨迹复算，报告右截尾和证书范围
~~~

首次故障公告前三种策略都用 Q2 FCFS。A 的严格参考时刻是故障后固定对照设置，B/C 依已观察状态调整。正文给出 A 的错过条件及三方案共有约束。 [策略与队列](../../../code/dispatch/q3_scheduler.py)

## 图表交接

| 图表 | 来源与表达 | 范围 |
| --- | --- | --- |
| 故障信息与冻结前缀流程图 | 在共同流程中标物理门、消息和 A/B/C 决策 | 真实身份和逐事件历史记录留本机 |
| F3B 合成五车时空图与时间轴 | 用 S2 轨迹标门控、现有让行、座包与供钢恢复，显示连续净距 | 合成注入，取同一重复的 B/C |
| F0–F3B 固定分母比较表 | 每窗 EF 完工、座包准点、未交、观察恢复数/右截尾和车秒来自公开汇总 | 开工和回程仍遵循条件容量及窗口 |
| F4 敏感性表和双指标图 | 故障延时为横轴，分别画准点和 EF 完工，标右截尾和必要时间下界 | 六个固定强度，段间精确阈值待核 |
| 停机反例（附录） | 用 `controlled_witnesses(include_paths=True)` 画制动、停驻、恢复和内部净距极值 | 单故障受控模板，冲突时报告无安全见证 |

现有证据支持冻结 EF 条件下的工序门控、调度恢复和受控争用中的准点变化。F4 用于展示不同指标的权衡与搜索未定边界。相邻供钢间隔和未交座包作为风险代理。历史实际故障、外部能力、供钢消耗阈值、现场断浇和全厂可靠性待核。组长审阅后由 A 同步获准数值。 [证据账本](Q3_EVIDENCE_LEDGER.json) · [独立审查](Q3_INDEPENDENT_REVIEW.md)

### 英文正文表述

> In the controlled overlapping-gate experiment, the fixed plan, local repair, and rolling policy seated zero, one, and two ladles on time per replicate. The rolling policy reached the observed recovery criterion in 2,180.5 s in all three replicates. The other two policies remained right-censored at 2,580 s. These observations describe the injected scenario under the frozen EF model.

## PR #22 续交

正文可补三类证据。接收位关闭对新座包生效，供钢开工门继续独立。图中标出在途钢包保留原车、恢复后仍占用的座包位、实际卸载和所有权转移。空驶与带载单车例标出故障触发、反应、制动、停驻、恢复许可、续行和合法停车。共同轨道上的固定停位越界用作独立负例。在主实验表之外注明外部合成接口的发生、公告及接收确认先后，生产外部接收和返程保持 `blocked_by_input`。 [补充实验与报告](Q3_REVISION_REPORT.md)
