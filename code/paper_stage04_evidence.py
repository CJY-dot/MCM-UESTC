"""Extract publication-safe Stage 04 values and tables from frozen results."""

import hashlib
import json
import math
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE = Path("stages/03_implementation")
BASELINE = "5e30f12e0156c00505ede070c532c30c5b8d45c6"
POLICIES = ("fcfs", "tight_margin", "quantile_buffer")
POLICY_LABELS = dict(zip(POLICIES, ("FCFS", "Tight Margin", "Quantile Buffer")))
SOURCES = {
    "q1": "A/results/q1_summary.json",
    "q1c": "C/Q1_REPRODUCTION_RECORD.json",
    "q2": "A/q2_results/q2_summary.json",
    "q2m": "A/Q2_METRIC_SUPPLEMENT_SUMMARY.json",
    "q2a": "A/Q2_A2_EVIDENCE_MATRIX.json",
    "q2b": "B/Q2_EVIDENCE_SUMMARY.json",
    "q2_parameters": "B/q2_parameter_pack.json",
    "q2w": "B/q2_window_manifest.json",
    "q2c": "C/Q2_CLAIM_EVIDENCE_LEDGER.json",
    "q3": "C/q3_experiment_summary.json",
    "q3r": "C/q3_revision_summary.json",
    "q3c": "C/Q3_EVIDENCE_LEDGER.json",
    "q3f_config": "C/q3_experiment_config.json",
    "q3r_config": "C/q3_revision_config.json",
}


def table(columns, rows, digits):
    return {"columns": columns, "rows": rows, "digits": digits}


def extract_q1(q1, audit, values, tables):
    base = next(row["metrics"] for row in q1["runs"]
                if row["scenario"] == "base" and row["policy"] == "fcfs")
    coverage = audit["coverage"]
    gates = coverage["gates"]
    witnesses = {}
    for row in audit["witnesses"]:
        assert row["physical_errors"] == 0 and row["replay_matches"]
        vector = tuple(row[key] for key in ("completed", "on_time", "gap", "total_seat_delay_s"))
        assert witnesses.setdefault(row["tag"], vector) == vector
    assert q1["base_policy_trace_equal"]
    assert gates["terminal_stock"]["upper"] == base["completed_ef"]
    assert coverage["independent_maximum_equals_base_witnesses"]
    values.update(
        q1_complete=base["completed_ef"],
        q1_target=base["target_ef"],
        q1_on_time=base["on_time"],
        q1_seat_targets=base["plan_targets"],
        q1_upper=gates["terminal_stock"]["upper"],
        q1_old_upper=gates["slag"]["upper"],
        q1_base_gap=witnesses["base"][2],
        q1_alt_gap=witnesses["gap_6_alternate"][2],
        q1_alt_threshold=6.0,
        q1_subsets=coverage["tested_subsets"],
        q1_max_overlap_s=q1["fixed_plan_max_overlap_s"],
        q1_plan_overlap_count=q1["fixed_plan_overlap_count"],
        q1_base_empty_s=base["empty_run_s"],
        q1_base_loaded_s=base["loaded_run_s"],
        q1_excluded=coverage["excluded_tasks"],
        q1_cons_default=witnesses["conservative"][0],
        q1_cons_strict=witnesses["conservative_expanded_strict"][0],
        q1_cons_diagnostic=witnesses["conservative_expanded_diagnostic"][0],
        q1_cons_diagnostic_delay_s=witnesses["conservative_expanded_diagnostic"][3],
    )
    labels = {
        "base": "基准",
        "gap_6": "净距阈值 6，原排序",
        "gap_6_alternate": "净距阈值 6，备选排序",
        "conservative": "保守，默认搜索",
        "conservative_expanded_strict": "保守，扩展搜索且严格座包",
        "conservative_expanded_diagnostic": "保守，扩展搜索且允许迟到",
    }
    rows = [[label, f"{witnesses[tag][0]}/{base['target_ef']}",
             f"{witnesses[tag][1]}/{base['plan_targets']}", *witnesses[tag][2:]]
            for tag, label in labels.items()]
    tables["q1_cases"] = table(
        ["情景", "完工/EF任务", "准点/座包目标", "最小净距（归一单位）", "已交总迟到（s）"],
        rows, [0, 0, 0, 1, 0],
    )


def extract_q2(data, values, tables):
    report, metrics, a2, b, windows = (data[key] for key in ("q2", "q2m", "q2a", "q2b", "q2w"))
    samples = b["samples"]
    counts, fitted = samples["partitions"], samples["included_in_model"]
    assert sum(counts.values()) == samples["total"]
    benchmark = a2["archived_priority_benchmark"]
    assert sum(row["replicates"] for row in report["experiments"]) == benchmark["replicates"]
    assert len(report["experiments"]) == benchmark["conditions"]
    assert benchmark["strategy_runs"] == len(POLICIES) * benchmark["replicates"]
    assert benchmark["paired_policy_outputs_identical"]
    compare = a2["synthetic"]["formal"]["S2"]["detail"]["paired"]
    delta = compare["tight_margin_minus_fcfs"]["metrics"]["completed_ef"]
    assert compare["quantile_buffer_minus_fcfs"]["metrics"]["completed_ef"] == delta
    values.update(
        q2_samples=samples["total"], q2_train=counts["train"],
        q2_validation=counts["validation"], q2_holdout=counts["final_holdout"],
        q2_excluded=counts["excluded"], q2_fit_train=fitted["train"],
        q2_fit_validation=fitted["validation"], q2_fit_holdout=fitted["final_holdout"],
        q2_pairs=benchmark["replicates"], q2_runs=benchmark["strategy_runs"],
        q2_groups=benchmark["conditions"], q2_decisions=benchmark["successful_decisions"],
        q2_options=benchmark["task_vehicle_options"],
        q2_s2_delta=delta["mean"], q2_s2_ci_low=delta["ci95"][0],
        q2_s2_ci_high=delta["ci95"][1],
        q2_s2_win=delta["win_tie_loss"][0], q2_s2_tie=delta["win_tie_loss"][1],
        q2_event_count=windows["historical_event_visibility"]["q1_full_actual_events"],
        q2_visible_events=windows["historical_event_visibility"]["with_visible_at"],
        q2_confirmed_competition=len(windows["verified_independent_competition_windows"]),
        q2_undeclared_paths=sum(b["service_paths"][w]["undeclared"] for w in ("Q1W01", "Q1W07")),
        q2_fit_layers=samples["training_strata_matching_public_policy"],
        q2_double_checkpoints=benchmark["remaining_after_necessary_screen"][2],
    )
    strata = {
        row["stratum"]: row["held_out_metrics"]["cdf_distance"]
        for window in a2["windows"].values() for row in window["active_random_strata"]
    }
    for layer, name in (("cast_duration/CC3/L0", "cc3"), ("lf_duration/LF1/L0", "lf1")):
        values[f"q2_{name}_cdf_gap"] = {"value": strata[layer], "digits": 3}
    rows = []
    for row in metrics["experiments"]:
        if row["condition"] != "main":
            continue
        fields = row["strategies"]["fcfs"]
        tasks = fields["tasks"]
        vehicles = fields["vehicle_seconds"]["system"]
        raw = next(r for r in report["experiments"]
                   if r["window"] == row["window"] and r["condition"] == "main")
        for policy in POLICIES:
            assert row["strategies"][policy]["tasks"] == tasks
            for name in ("completed_ef", "on_time"):
                assert math.isclose(raw["statistics"][policy][name]["mean"], tasks[name]["mean"])
        window = row["window"].removeprefix("Q1").lower()
        release = fields["waiting"]["release_to_source_entry/all"]["counts"]
        values[f"q2_{window}_source_censored"] = release["censored"]
        values[f"q2_{window}_source_started"] = release["complete"] + release["censored"]
        values[f"q2_{window}_wait90_s"] = fields["waiting"]["source_ready_to_pickup/all"]["complete_case"]["p90"]
        proxy_gap_p90 = fields["supply_gap_proxy"]["complete_case"]["p90"]
        assert values.setdefault("q2_supply_gap_obs_p90_s", proxy_gap_p90) == proxy_gap_p90
        rows.append([
            row["window"].removeprefix("Q1"), row["replicates"],
            f"{tasks['delivered_ef']['mean']:.3f}/{raw['target_ef']}",
            f"{tasks['completed_ef']['mean']:.3f}/{raw['target_ef']}",
            f"{tasks['on_time']['mean']:.3f}/{raw['plan_targets']}",
            vehicles["empty_move_s"]["mean"], vehicles["loaded_move_s"]["mean"],
        ])
    tables["q2_main"] = table(
        ["窗口", "配对重复", "运输/EF", "完工/EF", "准点/目标", "空载移动（车秒）", "有载移动（车秒）"],
        rows, [0, 0, 0, 0, 0, 2, 2],
    )
    rows = []
    for label, group in a2["synthetic"]["formal"].items():
        assert group["hard_violations"] == 0
        case, _ = a2["synthetic"]["configuration"]["scenarios"][label]
        eligible = sum(task["required_in_ef_scope"] for task in case["tasks"])
        targets = sum(task["plan_target_s"] is not None for task in case["tasks"])
        values[f"q2_{label.lower()}_pairs"] = group["formal_replicates"]
        for policy in POLICIES:
            m = group["detail"]["scalar_policy"][policy]
            assert math.isclose(sum(m[k]["mean"] for k in ("on_time", "late_count", "unserved_targets")), targets)
            rows.append([
                label, POLICY_LABELS[policy],
                f"{m['completed_ef']['mean']:.3f}/{eligible}",
                f"{m['on_time']['mean']:.3f}/{targets}",
                m["empty_run_s"]["mean"], m["wait_common_complete_sum_s"]["mean"],
            ])
    tables["q2_synthetic"] = table(
        ["情景", "策略", "完工/EF", "准点/目标", "空载移动（车秒）", "共同完工任务等待和（s）"],
        rows, [0, 0, 0, 0, 2, 2],
    )


def extract_q3(family, revision, values, tables):
    values.update(
        q3_pairs=family["total_paired_samples"], q3_runs=family["total_policy_runs"],
        q3_revision_pairs=revision["paired_n"], q3_revision_runs=revision["policy_runs"],
    )
    assert sum(g["samples"] for g in family["groups"].values()) == values["q3_pairs"]
    assert sum(g["paired_n"] for g in revision["groups"].values()) == values["q3_revision_pairs"]
    assert 3 * values["q3_pairs"] == values["q3_runs"]
    assert 3 * values["q3_revision_pairs"] == values["q3_revision_runs"]
    f3b = family["groups"]["F3B/S2"]["policies"]
    values["q3_f3b_c_recovery_s"] = f3b["C"]["metrics"]["recovery_elapsed_s"]["mean"]
    values["q3_f3b_c_recovery_n"] = f3b["C"]["recovery_status"]["observed"]
    values["q3_f3b_a_censor_s"] = f3b["A"]["metrics"]["recovery_censor_lower_s"]["mean"]
    values["q3_revision_reps"] = next(iter(revision["groups"].values()))["paired_n"]
    assert all(g["paired_n"] == values["q3_revision_reps"] for g in revision["groups"].values())
    groups = [entry for _, entry in sorted(revision["groups"].items())]
    for g in groups:
        assert g["policies"]["A"]["recovery"].get("right_censored") == g["paired_n"]
        assert all(g["policies"][p]["recovery"].get("observed") == g["paired_n"] for p in ("B", "C"))
        assert min(g["policies"][p]["metrics"]["min_gap_m"]["mean"] for p in ("A", "B", "C")) == 16.0
    values["q3_r_equal_recovery_s"] = groups[1]["policies"]["C"]["metrics"]["recovery_elapsed_s"]["mean"]
    for i, payload in ((2, "no_load"), (3, "loaded")):
        stop = next(event for event in groups[i]["policies"]["C"]["interlock_times"]
                    if event["kind"] == "crane_outage" and event["load"] == payload)
        values[f"q3_r{i+1}_stop_x_m"] = {"value": stop["stop_x_m"], "digits": 2, "unit": "m"}
    recovery_differences = [
        g["policies"]["B"]["metrics"]["recovery_elapsed_s"]["mean"]
        - g["policies"]["C"]["metrics"]["recovery_elapsed_s"]["mean"]
        for g in groups
    ]
    assert recovery_differences[1] == 0 and all(
        math.isclose(recovery_differences[i], recovery_differences[0]) for i in (2, 3)
    )
    values["q3_r_rolling_recovery_gain_s"] = {
        "value": recovery_differences[0], "digits": 1, "unit": "s",
    }
    for data, table_name, replicates in [(family, "q3_cases", "samples"),
                                        (revision, "q3_revision", "paired_n")]:
        rows = []
        extra = ["EF/座包分母"] if data is family else ["恢复已观测 A/B/C"]
        for name, g in data["groups"].items():
            abc = [g["policies"][label] for label in ("A", "B", "C")]
            metric_text = [" / ".join(f"{row['metrics'][metric]['mean']:.2f}".rstrip("0").rstrip(".")
                                      for row in abc) for metric in ("completed_ef", "on_time")]
            m = abc[0]["metrics"]
            if data is family:
                den = f"{m['target_ef']['mean']:g}/{m['plan_targets']['mean']:g}"
                rows.append([name, g[replicates], den, *metric_text])
            else:
                observed = " / ".join(str(row["recovery"].get("observed", 0)) for row in abc)
                rows.append([name.split("_", 1)[0], g[replicates], *metric_text, observed])
                assert all(row["metrics"]["safety_violations"]["mean"] == 0 for row in abc)
        columns = ["配置", "配对数", "完工 A/B/C", "准点 A/B/C"]
        columns[2:2] = extra if data is family else []
        columns.extend(extra if data is revision else [])
        tables[table_name] = table(columns, rows, [0] * len(columns))


def main():
    data, provenance = {}, {}
    for name, relative in SOURCES.items():
        path = SOURCE / relative
        payload = (ROOT / path).read_bytes()
        data[name] = json.loads(payload)
        provenance[path.as_posix()] = hashlib.sha256(payload.replace(b"\r\n", b"\n")).hexdigest()
    for name in ("q3f", "q3r"):
        summary = data["q3" if name == "q3f" else "q3r"]
        assert provenance[(SOURCE / SOURCES[f"{name}_config"]).as_posix()] == summary["config_lf_sha256"]
    values, tables = {}, {}
    extract_q1(data["q1"], data["q1c"], values, tables)
    extract_q2(data, values, tables)
    sensitivity_labels = {
        "main": "名义条件",
        "scale_low": "尺度 3 m/归一单位",
        "scale_high": "尺度 5 m/归一单位",
        "layout_crowded": "拥挤初态",
        "motion_slow": "速度与加减速乘 0.8",
        "motion_fast": "速度与加减速乘 1.2",
        "clearance_low": "净距 12 m",
        "clearance_high": "净距 24 m",
        "quantile_p75": "缓冲分位 P75",
        "quantile_p95": "缓冲分位 P95",
        "lf1_empirical": "LF1 独立经验抽样",
    }
    experiments = {(item["condition"], item["window"]): item for item in data["q2"]["experiments"]}
    sensitivity_rows = []
    for condition, label in sensitivity_labels.items():
        pair = [experiments[condition, window] for window in ("Q1W01", "Q1W07")]
        assert pair[0]["replicates"] == pair[1]["replicates"]
        stats = [item["statistics"]["quantile_buffer"] for item in pair]
        sensitivity_rows.append([label, pair[0]["replicates"], *(
            stat[metric]["mean"] for stat in stats for metric in ("completed_ef", "on_time")
        )])
    tables["q2_sensitivity"] = table(
        ["条件", "重复/窗", "W01 完工", "W01 准点", "W07 完工", "W07 准点"],
        sensitivity_rows, [0, 0, 3, 3, 3, 3],
    )
    nominal = data["q2_parameters"]["motion_profile"]["kinematic_sensitivities"]["nominal"]
    motion_rows = []
    for state, label in (("no_load", "无吊载"), ("empty_ladle", "空钢包"), ("loaded", "重包")):
        profile = nominal[state]
        assert profile["source_status"] == "assumed"
        speeds = [profile["gear_speed_caps_m_s"][gear] for gear in ("creep", "approach", "cruise")]
        motion_rows.append([label, *speeds, profile["acceleration_m_s2"], profile["deceleration_m_s2"]])
    tables["q2_motion"] = table(
        ["状态", "慢行（m/s）", "接近（m/s）", "巡航（m/s）", "加速（m/s²）", "减速（m/s²）"],
        motion_rows, [0, 3, 4, 2, 3, 4],
    )
    extract_q3(data["q3"], data["q3r"], values, tables)
    report = {
        "schema": "mathodology.results/1",
        "provenance": {"baseline": BASELINE, "source_sha256_lf": provenance},
        "values": values,
        "tables": tables,
    }
    (ROOT / "results/stage04.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8", newline="\n",
    )


if __name__ == "__main__":
    main()
