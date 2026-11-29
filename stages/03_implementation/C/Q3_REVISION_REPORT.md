# Q3 · PR #22 定向返修

审查起点为 PR head `d339b3cb8cc52525085fccc80cc0b772ce6e4065`，远端 `main` 为 `999577a6007f4a388c726a8624f99a3849929246`。左/右差为 6/8，主线新增是论文模板与相关忽略规则，Q3 的已验收调度和数据依赖相同。本机以项目 Python 的原入口独立重跑 32 项测试，退出 0。

## 原交付的返修矩阵

| 故障类型 | 当前实现及主调度覆盖 | 独立验证与返修决定 |
| --- | --- | --- |
| 上游就绪延迟 | `q3_scheduler.FaultDispatch.process/release_visible` 延后根释放。F1、F3/F3B 和 F4 进入三策略。 | `test_overlapping_root_gates_propagate_and_require_clear` 与原归档验证半开门、前序和公告。沿用。 |
| LF/RH 工位停机 | `service_gate` 阻断指定已准入工位的新开工，继续在制处理。F2/F3B 实测 LF1，原运行没有经授权的 RH 故障案例。 | `test_in_progress_service_is_nonpreemptive` 和 `q3_audit.replay_case` 覆盖非抢占开工门。保持原语义，RH 现场覆盖待证。 |
| 连铸接收位 | 原 `service_gate` 只影响供钢开工，`Dispatch.process` 的座包 `drop_start` 照常占用接收位。 | 原审计验证普通占用和持有，但不存在接收位故障时间表。实现独立接收门及保留已有预约、占用和带载。 |
| 外部交接及转运 | 实现契约有接口字段。B 授权侧车的渡车接收/释放和热修/回程为 `pending`，硬释放及容量均为空。主调度未授权接入。 | 生产保持 `blocked_by_input`。补接口级合成交接正负例及字段清单。 |
| 行车停机 | `q3_crane.loaded_outage` 与 `controlled_witnesses` 仅用于独立五车反例。原 `Fault` 不接受行车故障，未进入 A/B/C。 | 原受控证据保留。限定主流程新增单车切断空驶/有载段、五车联合核验和许可后续行。 |
| 组合故障 | F3 根门与共轨让行，LF1 未命中。F3B 根门和 LF1 开工门均命中。 | 保留两组。新增同时发生及重叠的接收位组合，记录每门独立时钟及实际占用。 |

原检查器可复算普通交接、资源释放和占用，也可发现未发生实际调度承诺便提前锁定轨迹。原工序故障默认保留所有锁定轨迹，接收位和行车故障缺少可作废后缀及重验接口，因此原检查结果不覆盖这些新故障。

## 外部证据缺口

核对 B 侧车 `q2_external_boundary.json` 与批准规范事件和校准来源指纹。渡车到 EF、落车、返修及回程观测不能确定单设备硬释放、独立受权持有者或后继可见时点。需 B 或负责人确认 `handoff_id`、授权 `ef_station_id`、`readiness_event_id` 和发生/可见时刻、`receipt_or_release_event_id`、`holder_id`、`source_status`、槽位/资源身份及接收容量和原持有释放依据。生产 `blocked_by_input`，保留原链条。

## 实施与失败边界

- **接收与供钢分门。** `RevisedDispatch.process/pause` 在实际 `drop_start` 前校验物理和已公告的接收约束。拦截后的接收容量预约以及原车持有持续，先前已经开始的动作和已占用资源由原事件规则推进。卸放后缀由 `try_resume` 使用当前轨迹、剩余硬窗和停车重新核验。 [实现](../../../code/dispatch/q3_revision.py)
- **停机接入 A/B/C 主事件循环。** 从已执行空驶或载运量读取位置和速度，计算有界反应制动并保持连续占轨。空载时原钢包仍在来源位，带载时仍由原车持有。撤销故障关联的尚未执行阶段，恢复确认后从停位续原任务。其他车辆保留已锁轨迹，复用五车连续净距。无安全共同后缀时返回 `search_undetermined`，不输出违法见证。涉及一般耦合停机或不能安全续行的锁定动作还需联合修复。 [实现](../../../code/dispatch/q3_revision.py) · [独立审计](../../../code/dispatch/q3_revision_audit.py)
- **外部接口。** 合成记录 80 s 物理就绪、100 s 就绪可见，30/85 s 两次接收尝试被拒，105 s 才真实接收并释放旧占用，120 s 后继才有可见依据。外部生产接口明确标为 `blocked_by_input`。 [接口与独立回放](../../../code/dispatch/q3_handoff.py)

## 新旧实验及结果

原 F0–F4/F3B 的 36 对、108 条输出及三个受控反例留用原版本。R1–R4 共追加 8 对、24 次策略回放。

| 情景 | 平均 EF 完工 A/B/C | 准点座包 A/B/C | 主要见证 |
| --- | ---: | ---: | --- |
| R1：在途关闭 | 2 / 4 / 4 | 1 / 1 / 2 | 1,007.25 s 到达后原车仍带载，1130 s 确认才开始卸放。 |
| R2：已占用及组合 | 2 / 4 / 4 | 1 / 2 / 2 | 原座包位从 1,007.25 s 保持到 1250 s，实际恢复 1100 s、确认 1110 s 时仍占用。根门在同刻双门发生时尚未解除。 |
| R3：空驶故障 | 1 / 4 / 4 | 0 / 1 / 2 | 180 s 触发，205 s 停于 184.75 m，280 s 获准续行。 |
| R4：带载故障 | 1 / 4 / 4 | 0 / 1 / 2 | 300 s 触发，325 s 停于 200.8 m，420 s 获准续行，持有始终与原车关联至真实卸载。 |

目标为每次 5 条确认 EF 腿、2 个座包。新汇总记录每次完工率、已观察迟到、未交、影响、调整与改派、时间偏差、等待、连续净距和首次风险时钟。观察到 10 条严格见证、14 条未定，无硬违规。风险时钟定义为旧承诺首次撤回或已到期目标首次错过的时点，无法从这些时钟直接证明故障必然不可恢复。A 在四组的完整恢复均右截尾，B/C 各观察到所有 8 次恢复。配对恢复时间只对两臂均观察到的项计算。 [新增实验报告](Q3_EXPERIMENT_REPORT.md) · [公开合成汇总](q3_revision_summary.json)

## 固定版本、执行和原字节复现

- 登记提交 `4a780e72f11778fda973401f08b71782e498883d`，配置 Git LF SHA-256 `637aed58adca605c91fe52302b373c8f5333d79edac5bfffcc93077bc54e05ca`。受测返修代码 `dd454f0f9c28ed5d15ae2b752fc945fc2805d78a`。
- Python 3.13.18、NumPy 2.5.5、SciPy 1.18.1。使用 A2 S2 重复 40、41，种子 20261129。S2 正式压缩档原字节 SHA-256 `3272feeab6dcd9fb4e79c8b90cb77a024068e3e7025762e2880eb6ef586b6641`，合成配置 `650ec45b190443e32bf85b49a98bea378f575fe02f10faf64e46433ba57650f6`，A2 原清单 LF `5858b2ad9361e4d001df19c72cb8c166caa9177fcc0163f585b9b8d5fe5e9abd`。
- 外部边界只读 SHA-256 `217bd0cc62431c42dab4903948f3e82ff436d5e679ac70aa8a1a530cba8ed8aa`。批准 `events.csv` 为 `617cff628b275a17ac182b8020ce7d44d1751c5c2e613c543fb627e7e6f35fe0`，批准 `calibration.csv` 为 `f95f02095b1dfb6343fadcffb4f7babf8edd8fed151cbfb23db00d731c4e4733`。这两个源文件提供版本核对。新增中断使用已登记的合成时钟。

~~~powershell
$py = 'D:\new\envs\mcm-modeling\python.exe'
$wb = '.agents/skills/mathodology-workbench/scripts/mtd.py'
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss-fff'
& $py -B -m unittest discover -s code/dispatch/tests -p 'test_q3_revision*.py' -v
& $py -B -m unittest discover -s code/dispatch/tests -p 'test_q3*.py' -v
& $py -B $wb check --no-sync
& $py -B code/dispatch/q3_experiments.py --output "local/stage03_q3_c_fault_rescheduling/pr22-original-$stamp"
& $py -B $wb run --name q3_pr22_targeted_revision --seed 20261129 -- $py -B code/dispatch/q3_revision_experiments.py --output "local/stage03_q3_c_fault_rescheduling/pr22-supplement-$stamp"
& $py -B code/dispatch/q3_revision_experiments.py --output "local/stage03_q3_c_fault_rescheduling/pr22-supplement-repeat-$stamp"
~~~

| 顺序 | 实际验收 | 退出码 |
| --- | --- | ---: |
| 1、2 | 新增 12 项及完整 Q3 44 项（含原 32 项） | 0 |
| 3 | Q1 调度/数据 19/47 项，Q2 调度/数据/C 审计 69/7/19 项 | 0 |
| 4 | 临时 TinyTeX PATH 的 Smoke，Workbench 静态无错误、无警告 | 0 |
| 5 | 原两份交付目录清单及四文件仍逐字节相同。原入口从返修提交复跑的三份内容文件同字节，重新生成的清单仅记录当次 Git head。 | 0 |
| 6 | Workbench `20261129-161852-q3_pr22_targeted_revision_final` 与直接 CLI 复跑，补充三文件同字节。 | 0 |
| 7 | 从私有归档 JSON 再核唯一键、同扰动、公告前事件、独立轨迹及占用、固定分母和未恢复截尾。 | 0 |

本机日志在 `local/stage03_q3_c_fault_rescheduling/pr22-final-accept-20261129-161829-391/`，末步 `verify_delivery.py` 从该目录读取列名正式产物。第一次障碍负例误选了左邻车作为右邻车，按轨道相邻顺序修正后通过。补充公开汇总、私有逐次 gzip、本机清单 SHA-256 分别为：

- `5b9f420e8c5ca98e547a7b744f0d3c28e834a1ee391a04201c2a1b1be4d99872`
- `5682c53133ae5b6f00f550d01341f0131ea459beb56f2437f9b845f8b3f430da`
- `1346d3c3fa5025afbc7a8d1e08ae7f699053e025f0c4b5a3ba538a86a2c2534b`

## 验收范围与待办

**定向返修通过。** 接收位门与工序门区分，受控单车空载/带载停机已在 A/B/C 主事件循环中复验。调度证据支持冻结条件下的持有、预约修复与五车实际连续安全。新增闭环为合成注入，对真实故障分布、现场断浇、全厂计划完成以及一般耦合停机不作外推。**全范围验收仍有外部生产边界缺件。** B 或负责人需确认授权接点、外部容量、实到与公告及实际持有关系，普适多车应急调度另行取证。是否合并由负责人独立审查。 [独立复核](Q3_INDEPENDENT_REVIEW.md) · [写作交接](Q3_WRITING_HANDOFF.md)
