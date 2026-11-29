# Q2-C（A2）独立复现日志

2026-11-29 · Windows PowerShell · Conda `mcm-modeling`，Python 3.13.18。使用项目的 SciPy、openpyxl 和 python-calamine。命令从仓库根执行。本地明细及试验脚本位于 Git 忽略目录 `local/stage03_c_q2_independent_acceptance/`。

## 1. 版本、输入和哈希

`git status --short --branch` 起点为干净 `main`。通过已有系统代理运行 `git fetch origin --prune`，确认 `main`、`origin/main` 同为 `dbebeb2a6303280d9230366c116603d4b8364a2f`。连接器核对如下。

| PR | 核对状态 | head | 已合并提交 |
| --- | --- | --- | --- |
| #12 | 已合并 | `7f55dbf5af083c986d90470b8836706fab79d3c4` | `788c2676d6adb86bd241f267cb32417305dffbdb` |
| #14 | 已合并 | `98a4844221c42acfdc60a83c4b06778e93f267bd` | `79823e3a448740192d5a96a16675a57bb48ac0a1` |
| #15 | 已合并 | `0572860f8a6711ed9cb3fbc95a86e97ca4e185a6` | `b8e68089251808c682836fcbf7e33442d5bbcfc3` |
| #16 | 已合并 | `2c63037ae9b6faae241e49fba50e9fa9ccae5a9a` | `dbebeb2a6303280d9230366c116603d4b8364a2f` |
| #17 | 开放，可合并 | `56eff53f327f5b40d97b0d0cc360b0d9b9c0ee5f` | 待负责人决定 |

读 `git diff --name-status origin/main...origin/stage03-q2-a2-final-closure`，12 个文件均为新增。从核对过的 `origin/main` 创建 `stage03-q2-c-independent-acceptance`，在该工作树临时 `git switch --detach 56eff53f327f5b40d97b0d0cc360b0d9b9c0ee5f` 执行审查。完成后切回 C 分支，提交基点与主线一致。

- **A2 公开**。清单登记的 11 个文件用 `git show <head>:<path>` 的 LF 对象字节核对，再与工作树的 LF 规范化字节比较。公开 `Q2_A2_EVIDENCE_MATRIX.json` 的 LF SHA-256 为 `228468e69a4e5e435bfd916349393b86ed2bcac9853620b4eec1e0d11aaac858`。
- **A2 私有**。`local/stage03_a_q2_a2/` 内 15 个登记成员按原字节核验，另核所引用的 G0 清单及全部 75 项成员。G0 清单的已公开 SHA-256 为 `c01157f16f3873e7699d53277fee580ce4769c1643ea805693becec61ef39673`。审查输入为 `delivery_parking_fix/`，修复前 `delivery/` 无需重新消费。
- **B 与原题**。B 公开清单 12 项、冻结侧车 6 项、B 授权证据 6 项、批准包清单 10 项及批准源表独立冻结哈希 4 项。12 份工作簿原字节与授权指纹相符。直接从题面 DOCX 提取场景二的计划均值、加减速、不同档位及特殊位置降速/换位要求。#16 报告及其本机 `archive/input_checks.json`、`archive_audit.json` 核对到同一 G0 清单和覆盖。

## 2. 静态与合成检查

以下在固定 A2 head 运行。先查源码、题面、统一模型和实现契约，再做定向测试。

~~~powershell
$modelingPython = 'D:\new\envs\mcm-modeling\python.exe'
$workbenchScript = '.agents/skills/mathodology-workbench/scripts/mtd.py'
& $modelingPython -B -m unittest discover -s code/dispatch/tests -p 'test_q2_a2*.py' -v
& $modelingPython -B -m unittest discover -s stages/03_implementation/C -p 'test_q2*.py' -v
& $modelingPython -B $workbenchScript check --no-sync
~~~

三项退出码均为 0。A2 的 5 项覆盖截止、未映射、停车遗漏合成证书和同随机带的两任务竞争。C 的 19 项覆盖冻结随机键、历时兑现、前缀反事实、连续内部净距、事件持有和候选排序。Workbench 为 0 错误、0 警告，提示 #16 时源站点别名未归一的旧失败，后来已正确重跑。

停车护栏合成夹具执行 `parking_c/verify_probe.py --guards <新目录的结果 JSON>`。合法对照及四个破坏输入均符合预期，退出码 0，结果为 `parking_c/guard_regressions.json`。最小验证副本的补丁 `parking_c/minimal_archive_and_unique_key_guard.diff` 通过 `git apply --check -- <该补丁路径>`，未应用到跟踪源。源级修复范围仅为导入归档完整性校验、积累唯一三元键和结束集合断言。

合成明细入口另用 `check_detail_guard.py <新目录>` 执行，只生成两个合成重复。原辅助函数返回了重复 ID 并跳过缺组的夹具。C 的独立守卫在同样夹具上拒绝两种缺陷。Workbench ID 为 `20261129-123613-stage03_q2_c_a2_detail_guard`，退出 0。正式 S1/S2 文件随后按全部 ID 验证。

## 3. 授权归档与合成逐条复算

本节脚本路径以 `local/stage03_c_q2_independent_acceptance/` 为前缀。所有登记原件只读。

| 命令与结果位置 | 退出码与实际覆盖 |
| --- | --- |
| `verify_manifests.py <新输出 JSON>`，本次 `input_checks.json` | 0。Workbench `20261129-123340-stage03_q2_c_a2_hashes`。核 Git 对象、75 个 G0 文件、A2 公开/授权文件、B 侧车/批准表/工作簿及 #16 输入和覆盖。 |
| `checkpoints_c/verify_checkpoints.py`，自动生成 `checkpoints_c/run-20261129-123528-579575/` | 0。独立索引 24 组的 6,000 条 FCFS 记录，只重新运行选出的 6 条。冻结随机带、完整输出、同刻轮次和 C 运动/事件/占用均核对，重建快照与 A2 登记输出原字节相同。首版包装器比较 Python 元组与 JSON 数组退出 1，经 JSON 规范化重跑后相同。 |
| `checkpoints_c/checkpoint_time_bounds.py <该运行目录的 checkpoint_states.json>` | 0。18 个重包车级时间界，按六个点分别复验。结果 `checkpoints_c/time_bounds-20261129-123648-476290.json`。 |
| `parking_c/verify_probe.py --archive-output local/stage03_a_q2_a2/c-parking-<新时标>.json --trace <新 trace JSON>` | 0。外层先校验 G0 及键全集再调用原探针。实际 `local/stage03_a_q2_a2/c-parking-20261129-123410-886.json` 与签名证据原字节一致。跟踪 `parking_c/frozen_probe_trace.json` 记录实际执行 288 个不同键、17,699 次原候选尝试。 |
| `strategy_c/recheck.py`，输出脚本同目录 `summary.json` | 0。按独立公式核 S1/S2 各 40+500，两个敏感性各 40。1,160 个配对、3,480 条策略结果、230,160 段，逐重复 ID、随机实现、候选、五车、事件/持有/资源、时间账和配对。再次运行时可将脚本复制到新的忽略子目录以保留汇总。 |
| `check_milestones.py <新输出 JSON>`，本次 `milestone_checks.json` | 0。Workbench `20261129-123533-stage03_q2_c_a2_milestones`。按原计划表核 1,266 个炉次及 42 个端点/锚点单元格，逐窗主条件全部 500 组三策略。独立复算分母、窗末端点和两套实用的训练层分配。 |

Workbench 运行的统一形式如下，自定义输出使用尚不存在的文件或目录。

~~~powershell
& $modelingPython -B $workbenchScript run --name <本机检查名> --seed 20261129 -- $modelingPython -B "local/stage03_c_q2_independent_acceptance/<脚本>.py" <参数>
~~~

A2 自带 `q2_a2_synthetic.py`、`q2_a2_checkpoints.py`、停车与证据 CLI 的输出受 `local/stage03_a_q2_a2/` 约束。采用 C 目录的复算脚本，或按 A 交接使用该允许目录中的全新输出。全量正式 S1/S2 仿真、两个先导敏感性和 G0 的 18,000 条历史轨迹在本轮未重新生成。#16 的原始分区和留出拟合由有据的 C 结果继承，当前重核了源哈希及 A2 增量。A2 报告中的其他早期全套测试属于 **A/B_REPORTED**，本轮实际覆盖为上述 5/19 项及指定检查。

## 4. 保留的证据缺口

| 缺件或未执行项 | 影响与最小补证 |
| --- | --- |
| `local/stage03_a_q2_metrics/delivery/` | A 原指标逐条输出与清单字节未核，**NOT VERIFIED**。公开 PR #15 数据仍由 #16 的独立 G0 复算支持。若需原样对照，取得 A 的完整授权指标目录。 |
| `problem/data/processed/stage03_q1_visibility_verification/final1/` 的 `q1_instance.json`、`q1_policy_view.json`、`q1_simulator_truth.json` | 原 Q1 冻结包的字节一致性为 **NOT VERIFIED**。如审查要求历史同源链，需以 B 冻结已登记哈希核对补件。 |
| 四项路径、源位实到和历史公告、真实竞争及外部资源能力 | 仍有 **GAP** 或 **NOT VERIFIED**。当前论文结论沿用条件 EF 范围。合成竞争、供钢间隔和严格窗排程证书各有独立适用范围。 |

本轮最终交付范围是 C 的验收报告、发现 JSON 及本日志。由负责人审阅后决定 A2 合并和下一阶段放行。 [验收报告](Q2_C_INDEPENDENT_ACCEPTANCE.md) · [发现清单](Q2_C_FINDINGS.json)
