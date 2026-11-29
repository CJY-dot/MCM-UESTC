# Q2-A2 · 最终交接

基线 `dbebeb2a6303280d9230366c116603d4b8364a2f` 已包含 PR #16。G0/baseline-v1 及冻结 Q2 历史档案保留。新增代码实现计划里程碑后处理、六个检查点复播、停车遗漏诊断和合成竞争实验。停车扩展保持诊断模式。没有重新拟合 B 参数或发布运行用 G1。

## 验收与论文入口

- [缺口闭合报告](Q2_A2_GAP_CLOSURE_REPORT.md) 给出到期端点分母、留出统计、待核外部证据和九项缺口。
- [三策略比较](Q2_A2_STRATEGY_COMPARISON.md) 包含六点归因、合成实验机制、完成、准点、等待及运行权衡。
- [证据矩阵](Q2_A2_EVIDENCE_MATRIX.json) 记录冻结参照、全条件范围、公开合成配置、各组三策略和两两配对统计。
- [SHA-256 清单](Q2_A2_SHA256SUMS.txt) 覆盖本次发布的 LF 文本，以及授权本机结果的原字节摘要。

论文可报告原两窗条件下工序随机传播、共轨连续校验、完成率、座包准点、等待与截尾，以及为什么三策略在现有候选里没有发生分化。合成组可说明共享行车与临近座包目标竞争时，余量规则改善准点，短窗完工亦有条件收益，并可能牺牲共同完工等待。全生产计划、实际断浇、可抽样的现场竞争、现场策略优势和工况安全认证均保持未验证。连铸里程碑和空包位供钢间隔只在其各自分母内解释。

## 复现

基于项目环境，从仓库根运行以下命令。使用独立新输出路径，原实验和先前复算目录保持不变。

```powershell
python -B code/dispatch/q2_a2_evidence.py --output local/stage03_a_q2_a2/repro_evidence.json
python -B code/dispatch/q2_a2_checkpoints.py --output local/stage03_a_q2_a2/repro_checkpoints
python -B code/dispatch/q2_a2_parking_probe.py --output local/stage03_a_q2_a2/repro_parking_probe.json
python -B code/dispatch/q2_a2_synthetic.py --output local/stage03_a_q2_a2/repro_synthetic
python -B code/dispatch/q2_a2_synthetic.py --sensitivity-only --output local/stage03_a_q2_a2/repro_sensitivity
python -B code/dispatch/q2_a2_synthetic.py --detail-from local/stage03_a_q2_a2/synthetic --output local/stage03_a_q2_a2/repro_synthetic_detail
```

证据复算需要已有授权工作簿、批准版 Stage 02 源、B 的本机侧车和 A 的返修归档。检查点程序调用未改 C 的公开筛查和运动检查，读取 A 归档，不依赖 C 的本机输出。停车和合成程序使用 B 冻结运动配置。证据矩阵的窗口统计取自 `evidence_final.json`，六点取自 `checkpoints/summary.json`，停车证书取自 `parking_probe_nearest.json`，S1/S2 统计取自 `synthetic/` 和 `synthetic_detail_final/`，布局/净距对照取自 `synthetic_sensitivity/`。公开合成示例不含生产身份。

## 工程结果

Q2 测试 52 项通过，含原指标补充 20 项及本轮定向测试。未改 C 的 Q2 测试 19 项、Q1 调度 19 项、Smoke 和 Workbench 静态检查通过。C 原区间内部净距反例仍检出 8 m 低于 9 m。A 用未改 C 检查器核对新增合成轨迹及反例，硬约束违规为零。PR #16 的正式独立验收仍适用于原冻结交付。新增实验由负责人审查其合成用途。本轮只交付 Q2。
