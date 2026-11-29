# Stage 04 图件清单

证据基线为 PR #22 合并后的 `5e30f12e0156c00505ede070c532c30c5b8d45c6`。正文使用 [矢量 PDF](../../../figures) 并附同版 360 dpi PNG。下表名称是两种制品共用的文件主名。

| 图件主名 | 取值来源 | 图中使用的口径 |
| --- | --- | --- |
| `stage04_system` | [研究范围](../../02_modeling/model_scope_revision.md) · [统一模型](../../02_modeling/model_spec.md) | 方式示意，图中箭头概括可选工艺路线及三问继承关系。 |
| `stage04_q1_gantt` | W06 本机授权结果 `local/stage03_a_q1/delivery/base/fcfs/q1_dispatch_result.json`、同配置的 `base/q1_planning_scenario.json` | 基准 FCFS 条件见证。按起吊顺序给 9 项完工任务匿名编号，显示重空包类别与行车编号。时间为相对窗进度，等起吊起点为条件释放。续占虚线仅列三类所选资源。 |
| `stage04_q1_tracks` | 同一 W06 结果的 `trajectories` 和 `gap`，对照 [C 独立复算](../../03_implementation/C/Q1_REPRODUCTION_RECORD.json) | 绘制五台车在全窗内的连续分段线性轨迹。时间为相对窗进度，位置为归一化坐标。标注 3#450 与 5#450 的最小模型净距 4。 |
| `stage04_q2_calibration` | [A2 证据矩阵](../../03_implementation/A/Q2_A2_EVIDENCE_MATRIX.json) 中 `windows.*.active_random_strata` · [B 证据汇总](../../03_implementation/B/Q2_EVIDENCE_SUMMARY.json) 中 `samples` | 只画已启用的层和回退方法。左侧为各层分区计数，右侧为冻结模型的回顾留出 CDF 最大差。3 号翻渣采用两种方法时共用一组样本。 |
| `stage04_q2_pairs` | [历史主条件汇总](../../03_implementation/A/q2_results/q2_summary.json) 中 `experiments` 的 `main` · [A2 证据矩阵](../../03_implementation/A/Q2_A2_EVIDENCE_MATRIX.json) 中 `synthetic.formal` | 每个窗口或合成情景 500 对重复。各点为策略配对均值差，横线为相应汇总中的配对均值 95% 区间。两个分项分别为绑定工序完工数差与准点座包数差。 |
| `stage04_q3_logic` | [Q3 数学模型](../../03_implementation/C/Q3_MODEL_SPEC.md) · [Q3 追加实验](../../03_implementation/C/Q3_REVISION_REPORT.md) | 四个时钟的典型顺序和局部修复、滚动重优化与可行性验证流程。 |
| `stage04_q3_revision` | [PR #22 结果](../../03_implementation/C/q3_revision_summary.json) 中 `groups.R1_*–R4_*` | 每个合成情景 2 对重复。固定参考、局部、滚动各画 2 次仿真的分组均值。EF 完工和到期座包目标的单运行分母分别为 5、2。公开汇总仅支持该描述性粒度。 |

## 复现和核对

在仓库根目录使用项目 Python 运行 [绘图脚本](../../../code/paper_stage04_figures.py)。

```powershell
python -B code/paper_stage04_figures.py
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
| `Q2_EVIDENCE_SUMMARY.json` | `4afb601ef4211deba80286b0942e598acc99834e5cd2a1c0376bbafa2e86646e` |
| `q2_summary.json` | `86988211b310047c5b9e985efba9b9383057f8b8d4fc15ea667f5aacdc062f7a` |
| `q3_revision_summary.json` | `35ec92d6344c8dfa7558d625ed009066dff47ffff594f63e3f92184daa3bfe4f` |

## 输出校验

- Workbench 成功追溯 14 个 PDF 和 PNG 制品。
- Nature Figure 对 7 幅矢量 PDF 检查文字和路径碰撞，全部通过。独立文字扫描最低为 7 pt。
- 3 幅双面板图的等宽与对齐检查均通过，容差为 1.5 pt。PDF 可提取中文文本。
- 以公开输入独立重绘另外 5 幅图，两个格式的 10 个制品均逐字节一致。下表登记两种格式的 SHA-256。
- 用预览逐图核对名称、刻度单位、标签、分母以及模型参数和证据的限定。Q2 配对图区分条件历史窗口和合成竞争。Q3 的展示粒度为分组均值。

### 制品 SHA-256

| 制品 | SHA-256 |
| --- | --- |
| `stage04_system.pdf` | `91a979f10d46c9b7e6cc1b8f19d22b9633931132f2a96ef5074fb7faddc5f6cf` |
| `stage04_q1_gantt.pdf` | `a767d2448e9ccc843199c6978df3fa66a87589569fe0d6cdaf5ee2b191617368` |
| `stage04_q1_tracks.pdf` | `c087546966afe79683c18c667a5566205c6ae6068d0c6fa05ab53ab99dfdc232` |
| `stage04_q2_calibration.pdf` | `092dbf003e0a7c6bfca154ed53a7cec2be7f8ddcd5a95be8d9480655fd114537` |
| `stage04_q2_pairs.pdf` | `ee7933d724ae7c7ef2b73f2bfb09a71ebaba30250346d4f070df6bb153e89fee` |
| `stage04_q3_logic.pdf` | `5a95a66afd2445bb8dda62992f6c2ae1bb7b8c1f78b03872594d734e67aed360` |
| `stage04_q3_revision.pdf` | `a7f3e6ff4fac9ca7abc4019a1bba0d2631ab63b1787cfe92efb92eb3e4e8b5e2` |
| `stage04_system.png` | `1b334221314c3f02f8d6e52e2133cda5418f8b1eb040f7c0a50827397786929b` |
| `stage04_q1_gantt.png` | `933ed74703e3bc49d5c29ead45d7209d658ddddd283d0c0939c8a9fbb3b9ae86` |
| `stage04_q1_tracks.png` | `56ef9791736b8aac1805cc569f36a99d315772c01e093941fc45517c1fafc992` |
| `stage04_q2_calibration.png` | `c8bf5f43fa2862790ea2e0e6119b123de1ebd39b41fb2e28116af17f28d95aea` |
| `stage04_q2_pairs.png` | `9ae747290c61615f1ae00ae6d450aab66c4b7f014e0283a92073afd040071dbf` |
| `stage04_q3_logic.png` | `52a402e041e6973f8ba5d56c710ff703c68478b9511b9b1fb96e30740dc3e926` |
| `stage04_q3_revision.png` | `82553c6a72094e7fcd59fca4f14ccf074d6a564a03bbb27b5aa5a03f65b5c621` |
