# Q3 · 实施与复现

## 基线与范围

GitHub #19 先合入 A2，合并对象 `95871499df7a18d855cc30633ea57726510a36a0`；#17 将其带入 `main` 的 `17fa1b9ddd0389e1d8cbe7309d2e939e71739bf5`。C 先从干净的旧 Q2 分支拉取引用，核验合并祖先，快进本地 `main` 后创建 `stage03-q3-c-fault-rescheduling`。Q2 历史分支保持可查。运行前冻结 F0–F4，初检后另冻结覆盖诊断 F3B。 [PR #17](https://github.com/CJY-dot/MCM-UESTC/pull/17) · [PR #19](https://github.com/CJY-dot/MCM-UESTC/pull/19) · [模型与假设](Q3_MODEL_SPEC.md) · [矩阵](q3_experiment_config.json)

## 模块、接口和算法

| 文件 | 接口及职责 |
| --- | --- |
| [q3_scheduler.py](../../../code/dispatch/q3_scheduler.py) | `Fault` 验证物理及公告时间。`reference_plan()` 使用公共预测均值构造参考。`run_q3()` 从 Q2 实例、轨道、共同历时、公共预测、故障及 A/B/C 规则开始，返回可审计的 Q2 格式结果、故障批次快照、影响、改动、恢复和证书。 |
| [q3_audit.py](../../../code/dispatch/q3_audit.py) | 从故障、事件和完整轨迹独立重算开门时间、已锁轨迹快照、持有、容量、阶段历时和关键结果。C 原检查器回放实际承诺，Q3 自有策略的候选排序由控制实现及对照审查。单独给出观察恢复谓词、改动计数及保守下界证书。 |
| [q3_crane.py](../../../code/dispatch/q3_crane.py) | `controlled_witnesses()` 提供三项 Stage 02 受控反例。带载分支从实际位置和速度制动，保留原持有，经授权续行、交付和登记停车后才开放新任务。若联合制动模板与邻车冲突，输出无安全见证。 |
| [q3_experiments.py](../../../code/dispatch/q3_experiments.py) | 核登记清单、条件、样本唯一键与共用历时带，运行 F0–F4 与 F3B，检查公告前共同前缀和固定分母。公开汇总与授权私有逐次轨迹使用独立文件。 |

两条时钟分别推进实际状态与策略可见状态。上游门延后物理释放，原持有持续；工序门拒绝新开工，在制按原规则完工。物理门开后由事件规则重试。控制器接收公告的类别、目标和已知状态，计划外的门开与服务完工真值留在仿真侧。原轨迹、持有及已发预约在工序故障分支原样继承。每个故障批次存位置、速度、加速度、档位、持有、工位、任务和已承诺动作。为每次派车登记各车新增轨迹长度，以承诺时刻、主车停车端点及邻车空载让行复核归属，再与快照的完整前缀逐段比对。

C 先保留合法的闭包外参考动作。若局部无候选或近期到期任务在局部候选不能按时覆盖，则扩至可见全候选和较长滚动窗。候选上限 4，后续最多 5 次预测承诺，局部/扩窗为 1,800/3,600 s。预测副本复制已承诺几何和已兑现前缀。重新构造进行中/将启动工序的均值结点，传入已公告的关闭状态。预测不得以私有完成或恢复时刻重启任务。评估字典序先看预测窗内未交目标、迟到数和秒、工序完工和交付，再看改动、位移、等待和运动。只提交本轮的可行候选，然后回到实际事件队列。

## 回归和运行方法

使用项目环境 Python 3.13.18。实验入口从仓库根运行。

~~~powershell
$py = 'D:\new\envs\mcm-modeling\python.exe'
$wb = '.agents/skills/mathodology-workbench/scripts/mtd.py'
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss-fff'
& $py -B -m unittest discover -s code/dispatch/tests -p 'test_q3*.py' -v
& $py -B $wb run --name stage03_q3_c_fault_rescheduling --seed 20261129 -- $py -B code/dispatch/q3_experiments.py --output "local/stage03_q3_c_fault_rescheduling/run-$stamp"
& $py -B $wb check --no-sync
~~~

验证工序门控的非抢占、重叠门并集、提前获知反例、冻结在途动作、到期与硬界区别及确定性。轨道最小距离采用分段加减速共同区间的端点与内部驻点。正式生产输入只读 G0/B/A2 授权目录。逐炉次、完整快照、轨迹及完整精度的历史统计仅落在上述忽略目录。公开汇总另从 `public_summary.json` 生成，历史小组只保留舍入后的组均值和计数，抑制单观察值及分位。各次运行、独立审查及修订按冻结 SHA 登记。 [实验](Q3_EXPERIMENT_REPORT.md) · [独立审查](Q3_INDEPENDENT_REVIEW.md)

## 实施边界

工程闭环以 EF 获准的资源容量和 Q2 条件参数为限。工序门模拟“禁止新开工且在制允许完成”，占用持续。行车停机分支是五车轨迹和同车续交的授权模板，作为受控扩展单列。若别车的锁定后续需要接走同一钢包，该模板拒绝发布见证并标记需联合修复。正式对照保留 Q2 的其他资源和工艺约束。有限滚动预算限定见证搜索。现场应急、工序中断细则、外部能力、实际恢复率、实际断浇和全厂计划完成待另行取证。

## PR #22 补充入口

| 模块 | 接口与责任 |
| --- | --- |
| [q3_revision.py](../../../code/dispatch/q3_revision.py) | `RevisedDispatch` 复用原 Q3 事件循环和 Q2 动作。接收位用实际 `drop_start` 拦截，空驶和带载停机撤回未执行阶段。原 A/B/C 调度规则和独立候选入口继续使用。 |
| [q3_revision_audit.py](../../../code/dispatch/q3_revision_audit.py) | 原 Q2 事件账复算占用、资格和前序。另独立复建停车、冻结前缀、接收位半开门和恢复许可，核失效阶段与重新承诺。继续用 C 的共同区间连续最小净距。故障停车的站位例外只作用于独立核过的轨迹段。 |
| [q3_handoff.py](../../../code/dispatch/q3_handoff.py) | 检查生产外部侧车的待确认边界，另用接口级合成事件验证可见就绪、接收时持有转移和后继可见性。 |
| [q3_revision_experiments.py](../../../code/dispatch/q3_revision_experiments.py) | 读取补充登记配置和 A2 的已验签合成带。按固定分母运行 A/B/C，保留恢复的观察数和右截尾。输出公开合成汇总和本机私有逐条轨迹。 |

旧入口和四个 Q3 模块保留原 Git 对象，原实验文件、源工作簿及外部侧车保持只读。补充代码用于声明工序门、接收位或一台受控运输车的定向验证。当保留邻车锁定轨迹无法同时实现停车净距，返回 `search_undetermined` 且不输出不可执行轨迹。 [返修报告](Q3_REVISION_REPORT.md)
