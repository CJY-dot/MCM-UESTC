# Stage 04 图件清单

证据基线为 PR #22 合并后的 `5e30f12e0156c00505ede070c532c30c5b8d45c6`。正文使用 [矢量 PDF](../../../figures) 并附同版 360 dpi PNG。下表名称是两种制品共用的文件主名。

| 图件主名 | 取值来源 | 图中使用的口径 |
| --- | --- | --- |
| `stage04_system` | [研究范围](../../02_modeling/model_scope_revision.md) · [统一模型](../../02_modeling/model_spec.md) | 方式示意，图中箭头概括可选工艺路线及三问继承关系。 |
| `stage04_q1_gantt` | W06 本机授权结果 `local/stage03_a_q1/delivery/base/fcfs/q1_dispatch_result.json`、同配置的 `base/q1_planning_scenario.json` | 基准 FCFS 条件见证。按起吊顺序给 9 项完工任务匿名编号，显示重空包类别与行车编号。时间为相对窗进度，等起吊起点为条件释放。续占虚线仅列三类所选资源。 |
| `stage04_q1_tracks` | 同一 W06 结果的 `trajectories` 和 `gap`，对照 [C 独立复算](../../03_implementation/C/Q1_REPRODUCTION_RECORD.json) | 绘制五台车在全窗内的连续分段线性轨迹。时间为相对窗进度，位置为归一化坐标。标注 3#450 与 5#450 的最小模型净距 4。 |
| `stage04_q2_calibration` | [A2 证据矩阵](../../03_implementation/A/Q2_A2_EVIDENCE_MATRIX.json) 中 `windows.*.active_random_strata` | 只画已启用的层和回退方法。左侧为各层分区计数，右侧为冻结模型的回顾留出 CDF 最大差。3 号翻渣采用两种方法时共用一组样本。 |
| `stage04_q2_pairs` | [历史主条件汇总](../../03_implementation/A/q2_results/q2_summary.json) 中 `experiments` 的 `main` · [A2 证据矩阵](../../03_implementation/A/Q2_A2_EVIDENCE_MATRIX.json) 中 `synthetic.formal` | 每个窗口或合成情景 500 对重复。各点为策略配对均值差，横线为相应汇总中的配对均值 95% 区间。两个分项分别为绑定工序完工数差与准点座包数差。 |
| `stage04_q3_logic` | [Q3 数学模型](../../03_implementation/C/Q3_MODEL_SPEC.md) · [Q3 追加实验](../../03_implementation/C/Q3_REVISION_REPORT.md) | 四个时钟的典型顺序和局部修复、滚动重优化与可行性验证流程。 |
| `stage04_q3_revision` | [PR #22 结果](../../03_implementation/C/q3_revision_summary.json) 中 `groups.R1_*–R4_*` | 每个合成情景 2 对重复。固定参考、局部、滚动的座包准点均值与恢复耗时。固定参考均右截尾，以箭头标观察下界。准点目标分母为 2，已观察恢复按每组两次取均值。 |

## 复现和核对

在仓库根目录使用项目 Python 运行 [绘图脚本](../../../code/paper_stage04_figures.py)。

```powershell
python -B code/paper_stage04_figures.py --q1-delivery <授权的Q1交付目录>
```

运行需要 Matplotlib、NumPy 和 Microsoft YaHei、Noto Sans CJK SC、SimHei 三者之一。Q1 两幅图需要上表中的授权本机文件和交付根目录的 `q1_run_record.json`。脚本校验所用 W06 调度结果的规范 JSON 摘要，完整值为 `2ecf4fd52a55fce80e6bce967b2dd9f85cae761f17f480eb25858319edd308e9`。图件以匿名任务标签、相对时间和归一化位置发布，同一见证的输入文件留在授权目录。无 Q1 授权材料时，使用 `--public-only` 重绘其他五幅图。Q2 和 Q3 的制图数据来自公开汇总及冻结配置。

指定 `--svg-preview` 可在本机忽略目录 `local/stage04_a_figure_qa/` 同时输出可编辑文字的 SVG。有 Nature Figure 脚本时，同一目录保存双面板布局检查 JSON。

## 输入指纹

以下是用于本次绘制的 JSON 文件字节 SHA-256，区别于上述 Q1 规范 JSON 摘要。

| 文件 | SHA-256 |
| --- | --- |
| W06 基准 FCFS 结果 | `ab6b41650850085bc24f54506b272fed145a980ae655d4bfaad41b3eb40e6817` |
| W06 基准规划情景 | `1e6f9cb91e0318c6b8ef65468c4216db1bf02929d8eeb29d23b41e129fe5f392` |
| `Q2_A2_EVIDENCE_MATRIX.json` | `7f857cb47f00b444ef39e9853495cca2c03139bda8cb36f8faa18f80c7d788d9` |
| `q2_summary.json` | `86988211b310047c5b9e985efba9b9383057f8b8d4fc15ea667f5aacdc062f7a` |
| `q3_revision_summary.json` | `35ec92d6344c8dfa7558d625ed009066dff47ffff594f63e3f92184daa3bfe4f` |

## 修订稿图件 SHA-256

| 制品 | SHA-256 |
| --- | --- |
| `stage04_q1_gantt.pdf` | `850a348d41a9a98b12ae307b0cec8ae5b02387d51a16058ad5df6cabded49d55` |
| `stage04_q1_gantt.png` | `83e239c5554579646004c76233a8a31a9ff46f7a82253c7c350dda6079923007` |
| `stage04_q1_tracks.pdf` | `fa5007692fa5ada2adc14a2cbf53cf1dee6437d8ccd6fe140bd2cce7a925665b` |
| `stage04_q1_tracks.png` | `6579218ae96bcb173415f6dd67e44f9605c2aa6f746b96857d254a239d2f7d8b` |
| `stage04_q2_calibration.pdf` | `fb4c1747f0ceb2a7cae4a2cec22096f69f7a72e1891e69ead5a1e385b3f79d53` |
| `stage04_q2_calibration.png` | `af50bd7fc29d2787fd8ea556c307bd617a128a3a0dc3182a83f09dfb9f81bb5c` |
| `stage04_q2_pairs.pdf` | `a6bc273bdaacb5ffce25e7a7487478bb8c3fb330491d0153a291c724bfb66c0c` |
| `stage04_q2_pairs.png` | `f371ca99f544c33149c67f36289e3ce8a5fb39f016d55359c1c29fd30f033452` |
| `stage04_q3_logic.pdf` | `78c585bc7e92f415a1210d3febf660330f02af35a3e7ac30d66b7cf84ccceb7e` |
| `stage04_q3_logic.png` | `6e35d02295e8b34cfe45120b915d9ef8ff67c8ce373475aac84475ed5554d4d3` |
| `stage04_q3_revision.pdf` | `be1938a9f42f7089956c27b068588c0d1801156358609eacb6ebe651682cc208` |
| `stage04_q3_revision.png` | `6accdc59582c75f5bc1c566a6665a3b65a6f98ff6f4b820faebdd0053597cfe9` |
| `stage04_system.pdf` | `3ee0dc5d19fe3656fa72f4ab91e0d134fef3f1bc40a7c1d3f6e1dae845fce27b` |
| `stage04_system.png` | `dee3d56dcdc2271030af45802b3f8b917716a5247596b912f64626ac1e9880e0` |
