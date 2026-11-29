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
