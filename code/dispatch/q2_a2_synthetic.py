"""A2 controlled nonproduction competition tests using the unchanged G0 policies."""

from __future__ import annotations

import argparse
from collections import Counter
import gzip
import json
from math import isfinite
from pathlib import Path
from random import Random
import sys

import numpy as np

from q2_metric_supplement import casting_gaps, distribution as describe_archive, summarize_wait
from q2_motion import plan_move, validate_motion
from q2_scenario import B_PUBLIC, condition, read_json
from q2_scheduler import STRATEGIES, simulate
from q2_schema import stable_event_seed
from q2_supplement_tracks import vehicle_metrics
from q2_supplement_wait import waiting_rows
from run_q2 import digest, protected_output, verify_resources

MASTER_SEED = 20261129
PILOT_REPLICATES = 40
MAIN_REPLICATES = 500
SCENARIOS = {"S1": 6000, "S2": 3000}
DONORS = {"A:return": (60, 80, 100), "B:cast": (300, 750, 1200)}
OUTCOMES = ("completed_ef", "delivered_ef", "on_time", "late_count",
            "unserved_targets", "late_total_s", "late_max_s", "min_gap",
            "empty_run_s", "loaded_run_s")
ARCHIVE_SCALARS = OUTCOMES + (
    "target_ef", "plan_targets", "completion_rate", "on_time_rate", "unfinished_rate",
    "censored_wait_count", "empty_wait_s", "handling_s", "braking_s",
    "hot_ladle_window_exposure_s", "hard_violations",
)
RESULT_ROWS = {
    "tasks": "task_id scope source_admission required_in_ef_scope status reasons wait_censored_s "
             "plan_target_s crane_id drop_complete_s",
    "events": "event_id event_type heat_id ladle_id task_id time_s visible_at_s",
    "trajectories": "a crane_id gear ladle_id load_state mode t0_s t1_s task_id v0 v1 x0 x1",
    "occupancy": "demand end_event_id end_s ladle_id resource_id retained_at_horizon role "
                 "start_event_id start_s task_id",
    "decisions": "candidates chosen_crane_id chosen_task_id now_s strategy",
}
CANDIDATE_TIMES = ("arrival_s", "buffer_s", "drop_s", "drop_start_s", "lift_s", "parking_end_s",
                   "parking_position_m", "pickup_s", "released_s", "reserved_at_s")
DELIVERED_TIMES = {*CANDIDATE_TIMES, "delivered_s", "pickup_start_s"}
PAIRS = (("fcfs", "tight_margin"), ("fcfs", "quantile_buffer"),
         ("tight_margin", "quantile_buffer"))
CRITERIA = ("completed_ef", "on_time", "unserved_targets", "late_total_s")
POSITIVE_FAVORED = {"completed_ef", "delivered_ef", "on_time", "min_gap"}
RELEASE_BOUND = 900
TARGET_S = 2300
AUDIT_DIR = str(B_PUBLIC.parent / "C")
if AUDIT_DIR not in sys.path:
    sys.path.append(AUDIT_DIR)
from q2_event_audit import audit_events
from q2_motion_audit import audit_motion


def movement_time(profile, a, b, *, load="no_load", gear="cruise"):
    return plan_move(profile, a, b, 0., load, gear, crane_id="3#450")[-1]["t1_s"]


def case_and_profile(scenario):
    """Two synthetic L0 chains with synchronized, independently held competing legs."""
    reference = read_json(B_PUBLIC / "q2_parameter_pack.json")["motion_profile"]
    profile = condition(reference)
    coordinates = profile["station_positions_m"] | profile["interface_positions_m"]
    caster, furnace, lf = (coordinates[x] for x in ("CC3", "BOF_B", "LF1"))
    # Under the declared chain geometry the first cast parks to its west at 300 m.
    # Its return release should match the second LF leg's release. Cancelling the
    # common prep lag yields the first cast duration directly from rest-to-rest travel.
    west_parking = max(x for x in profile["parking_positions_m"] if x < caster)
    b1_service = 100
    caster_preparation = 120
    first_cast_s = (movement_time(profile, caster, west_parking, gear="creep")
                    + movement_time(profile, west_parking, furnace)
                    + movement_time(profile, furnace, lf, load="loaded")
                    + b1_service - caster_preparation)
    def task(key, heat, origin, dest, kind, duration, pred=None, *, rho=None,
             target=None, previous_cast=None, previous_bof=None):
        return {
            "id": key, "heat": heat, "ladle": heat, "kind": "ef", "route": "L0",
            "campaign": "synthetic_campaign", "order": 1 if heat == "A" else 2,
            "scope": "ef_crane", "scope_status": "confirmed", "required_in_ef_scope": True,
            "source_admission": "B", "blocks": [], "origin": origin, "destination": dest,
            "eligible": ["3#450"], "load_state": "empty_ladle" if kind == "slag" else "loaded",
            "mass_upper_t": 150 if kind == "slag" else 450,
            "rho_s": rho, "predecessor": pred, "previous_bof": previous_bof,
            "previous_cast": previous_cast, "plan_target_s": target,
            "service": {"kind": kind, "duration_s": duration, "not_before_s": 0.},
            **{key: {"hard_earliest_s": None, "hard_latest_s": None}
               for key in ("pickup_window", "delivery_window")},
        }
    tasks = [
        task("A:refine", "A", "BOF_B", "LF1", "refine", 100, rho=120),
        task("A:cast", "A", "LF1", "CC3", "cast", first_cast_s, "A:refine", target=1300),
        task("A:return", "A", "CC3", "SLAG:2#", "slag", 80, "A:cast"),
        task("B:refine", "B", "BOF_B", "LF1", "refine", b1_service, rho=650, previous_bof="A:refine"),
        task("B:cast", "B", "LF1", "CC3", "cast", 750, "B:refine",
             target=TARGET_S, previous_cast="A:cast"),
    ]
    case = {
        "case_id": f"Q2_A2_{scenario}_SYNTHETIC", "horizon_s": SCENARIOS[scenario], "tasks": tasks,
        "params": {"prep_s": 120, "max_pick_wait_s": RELEASE_BOUND},
        "capacity": dict.fromkeys(("bof/BOF_B", "refine/LF1", "seat/CC3", "supply/CC3",
                                   "return/CC3", "slag/SLAG:2#"), 1),
        "caster_preparation_s": caster_preparation, "pickup_operation_s": 0, "drop_operation_s": 0,
        "transfer_operation_s": 0,
    }
    return case, profile


def tape_and_forecast(case, replicate):
    """A private positive donor draw for each declared random synthetic stage."""
    tape, forecast = {}, {}
    for task in case["tasks"]:
        key, stage = task["id"], task["service"]["kind"]
        values = DONORS.get(key, (task["service"]["duration_s"],))
        seed = stable_event_seed(MASTER_SEED, replicate, task["heat"], stage, key, task["destination"])
        tape[key] = float(Random(seed).choice(values))
        mean = sum(values) / len(values)
        forecast[key] = (mean, max(values) - mean)
    return tape, forecast


def verify(case, settings, result, tape):
    """Guard each emitted witness using A physics and C's independent checks."""
    verify_resources(case, result)
    profile = settings["profile"]
    positions = {c["crane_id"]: c["position_m"]
                 for c in profile["initial_state_layouts"][profile["initial_layout"]]}
    paths = {cid: [seg for seg in result["trajectories"] if seg["crane_id"] == cid]
             for cid in positions}
    clearance = validate_motion(profile, paths, initial_positions=positions, horizon_s=case["horizon_s"])
    issues = audit_motion(result, settings, case)["issues"] + audit_events(result, settings, case, tape)["issues"]
    if issues:
        raise ValueError(f"Synthetic run violates hard checks: {issues[:4]}")
    return clearance


def executed(result):
    return tuple((x["chosen_task_id"], x["chosen_crane_id"]) for x in result["decisions"])


def outcomes(case, result, common):
    values = {name: result["metrics"][name] for name in OUTCOMES}
    rows = waiting_rows(case, result)
    for key in ("complete", "censored", "missing", "not_applicable"):
        values[f"wait_{key}_n"] = sum(row["status"] == key for row in rows)
    values["wait_complete_sum_s"] = sum(row["duration_s"] for row in rows if row["status"] == "complete")
    values["wait_common_complete_sum_s"] = sum(row["duration_s"] for row in rows
                                               if row["status"] == "complete" and row["task_id"] in common)
    values["wait_censored_lower_sum_s"] = sum(row["duration_s"] for row in rows
                                             if row["status"] == "censored")
    return values


def distribution(values, *, paired=False):
    return describe_archive(values, paired=paired) | {
        "p10": float(np.quantile(values, .10)) if len(values) else None,
    }


def summarize(samples):
    by_policy = {p: {k: distribution([row[p][k] for row in samples]) for k in samples[0][p]}
                 for p in STRATEGIES}
    paired = {}
    for a, b in PAIRS:
        deltas = {}
        for key in samples[0][a]:
            data = [row[b][key] - row[a][key] for row in samples]
            stat = distribution(data, paired=True)
            if key in OUTCOMES:
                favor = 1 if key in POSITIVE_FAVORED else -1
                win = sum(favor * value > 1e-8 for value in data)
                loss = sum(favor * value < -1e-8 for value in data)
                stat["win_tie_loss"] = [win, len(data) - win - loss, loss]
            deltas[key] = stat
        ranks = [tuple(row[b][k] - row[a][k] if k in POSITIVE_FAVORED else row[a][k] - row[b][k]
                       for k in CRITERIA) for row in samples]
        wins = sum(v > (0,) * len(CRITERIA) for v in ranks)
        losses = sum(v < (0,) * len(CRITERIA) for v in ranks)
        paired[f"{b}_minus_{a}"] = {"metrics": deltas,
                                    "lexicographic_win_tie_loss": [wins, len(samples) - wins - losses, losses]}
    return by_policy, paired


def experiment(case, profile, count, output, *, start=0):
    samples, differing, widths = [], 0, Counter()
    stage_rows = {policy: {} for policy in STRATEGIES}
    example = None
    settings = {"profile": profile, "settings": {"strict": False}}
    with output.open("xb") as raw, gzip.GzipFile(filename="", mode="wb", fileobj=raw,
                                               mtime=0, compresslevel=3) as sink:
        for rep in range(start, start + count):
            tape, forecast = tape_and_forecast(case, rep)
            tape_sha256 = digest(tape)
            runs = {}
            for policy in STRATEGIES:
                run = simulate(case, profile, {}, tape, policy, forecasts=forecast)
                verify(case, settings, run, tape)
                if digest(tape) != tape_sha256:
                    raise RuntimeError("Frozen tape mutated across policies.")
                runs[policy] = run
            choices = {p: executed(r) for p, r in runs.items()}
            same = len(set(choices.values())) == 1
            differing += not same
            for decision in runs["fcfs"]["decisions"]:
                widths[len({c["task_id"] for c in decision["candidates"]})] += 1
            common = set.intersection(*({t["task_id"] for t in r["tasks"] if t["status"] == "completed"}
                                        for r in runs.values()))
            metrics = {p: outcomes(case, r, common) for p, r in runs.items()}
            samples.append(metrics)
            for policy, run in runs.items():
                for row in waiting_rows(case, run):
                    if row["status"] == "complete":
                        stage_rows[policy].setdefault(row["stage"], []).append(row["duration_s"])
            if example is None and not same:
                point = next((d for d in runs["fcfs"]["decisions"]
                              if len({p["task_id"] for p in d["candidates"]}) > 1), None)
                example = {"replicate_id": rep, "first_competitive_fcfs": point,
                           "paths": {p: [t[0] for t in c] for p, c in choices.items()},
                           "metrics": metrics}
            record = {"replicate_id": rep, "tape_sha256": tape_sha256, "tape": tape, "results": runs}
            sink.write((json.dumps(record, sort_keys=True, allow_nan=False) + "\n").encode("utf-8"))
    by_policy, paired = summarize(samples)
    return {
        "replicates": count, "start_replicate": start, "differing_decisions": differing,
        "fcfs_logged_candidate_task_widths": dict(widths), "example": example,
        "policy": by_policy, "paired": paired, "hard_violations": 0,
        "wait_complete_case": {p: {k: distribution(v) for k, v in m.items()} for p, m in stage_rows.items()},
    }


def write(path, value):
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, indent=2, sort_keys=True, ensure_ascii=False, allow_nan=False)
        stream.write("\n")


def configuration(configs):
    return {"scope": "synthetic nonproduction mechanism test",
            "master_seed": MASTER_SEED, "synthetic_donors_s": DONORS,
            "scenarios": configs, "lexicographic_metrics": CRITERIA}


def unique_json_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate synthetic archive JSON key: {key!r}.")
        result[key] = value
    return result


def finite_number(value):
    return type(value) in (int, float) and isfinite(value)


def finite_json_float(value):
    number = float(value)
    if not isfinite(number):
        raise ValueError(f"Non-finite synthetic archive number: {value}.")
    return number


def read_archive_json(payload):
    return json.loads(payload, object_pairs_hook=unique_json_keys,
                      parse_float=finite_json_float, parse_constant=finite_json_float)


def detail_from_archive(archive, configs):
    """Require both frozen formal groups when accepting an existing archive."""
    if set(configs) != SCENARIOS.keys():
        raise ValueError("Formal synthetic verification requires both S1 and S2.")
    saved = read_archive_json((archive / "configuration.json").read_text(encoding="utf-8-sig"))
    if digest(saved) != digest(configuration(configs)):
        raise ValueError("Existing synthetic archive was generated under another configuration.")
    return summarize_details(archive, configs, SCENARIOS)


def summarize_details(archive, configs, started):
    """Use emitted trajectories from the formal groups known to have started."""
    expected_files = {f"{scenario}_main.jsonl.gz" for scenario in started}
    actual_files = {path.name for path in archive.glob("*_main.jsonl.gz") if path.is_file()}
    if actual_files != expected_files:
        raise ValueError(f"Wrong formal synthetic files: missing {sorted(expected_files - actual_files)}, "
                         f"extra {sorted(actual_files - expected_files)}.")
    expected_ids = set(range(PILOT_REPLICATES, PILOT_REPLICATES + MAIN_REPLICATES))
    report = {}
    for scenario, (case, profile) in configs.items():
        if scenario not in started:
            continue
        source = archive / f"{scenario}_main.jsonl.gz"
        settings = {"profile": profile, "settings": {"strict": False}}
        seen = set()
        car = {p: {} for p in STRATEGIES}
        wait = {p: {} for p in STRATEGIES}
        gaps = {p: [] for p in STRATEGIES}
        samples = []
        with gzip.open(source, "rt", encoding="utf-8") as stream:
            for line_no, line in enumerate(stream, 1):
                try:
                    row = read_archive_json(line)
                    if not isinstance(row, dict) or set(row) != {"replicate_id", "tape", "tape_sha256", "results"}:
                        raise ValueError("Incomplete or unexpected synthetic record fields.")
                    replicate = row["replicate_id"]
                    if type(replicate) is not int or replicate not in expected_ids or replicate in seen:
                        raise ValueError(f"Invalid or duplicate formal replicate ID: {replicate!r}.")
                    seen.add(replicate)
                    expected, _ = tape_and_forecast(case, replicate)
                    expected_sha = digest(expected)
                    if digest(row["tape"]) != expected_sha or row["tape_sha256"] != expected_sha:
                        raise ValueError("The synthetic donor tape no longer matches this configuration.")
                    runs = row["results"]
                    if not isinstance(runs, dict) or set(runs) != set(STRATEGIES):
                        raise ValueError("Synthetic results must contain exactly the three frozen strategies.")
                    for policy, result in runs.items():
                        check_detail_result(policy, result, case, settings, expected)
                    check_shared_candidates(runs)
                except (KeyError, TypeError, ValueError, AttributeError) as exc:
                    raise ValueError(f"{source.name} line {line_no}: {exc}") from exc
                common = set.intersection(*({t["task_id"] for t in r["tasks"] if t["status"] == "completed"}
                                            for r in runs.values()))
                sample = {}
                for policy in STRATEGIES:
                    r = runs[policy]
                    record = outcomes(case, r, common)
                    ledger = vehicle_metrics(case, settings, r)
                    for group, cells in ledger.items():
                        for key, value in cells.items():
                            label = f"{group}/{key}"
                            car[policy].setdefault(label, []).append(value)
                            if group == "system":
                                record[f"vehicle/{label}"] = value
                    for w in waiting_rows(case, r):
                        wait[policy].setdefault(w["stage"], []).append(w)
                    gaps[policy].extend(casting_gaps(case, r))
                    sample[policy] = record
                samples.append(sample)
        if seen != expected_ids:
            raise ValueError(f"{source.name} is missing formal replicate IDs: {sorted(expected_ids - seen)}.")
        scalar_policy, paired = summarize(samples)
        report[scenario] = {"replicates": len(samples), "scalar_policy": scalar_policy, "policy": {
            p: {"vehicle_seconds": {k: distribution(v) for k, v in car[p].items()},
                "waiting": {k: summarize_wait(v) for k, v in wait[p].items()},
                "supply_gap_proxy": summarize_wait(gaps[p])} for p in STRATEGIES
        }, "paired": paired, "actual_interruptions": None}
    return report


def check_detail_result(policy, result, case, settings, tape):
    fields = {"schema", "strategy", "witness_mode", "unit", "horizon_s", "gap", "metrics", *RESULT_ROWS}
    if (not isinstance(result, dict) or set(result) != fields
            or result["schema"] != "mcm-uestc.q2-dispatch-result/1" or result["strategy"] != policy
            or not isinstance(result["gap"], dict)):
        raise ValueError(f"Malformed synthetic strategy result: {policy}.")
    for table, columns in RESULT_ROWS.items():
        rows = result[table]
        required = set(columns.split())
        if not isinstance(rows, list) or any(not isinstance(row, dict) or not required <= row.keys()
                                             for row in rows):
            raise ValueError(f"Incomplete or malformed synthetic {table}: {policy}.")
    check_task_rows(result["tasks"], policy)
    if any(not finite_number(row[key]) for row in result["events"] for key in ("time_s", "visible_at_s")):
        raise ValueError(f"Malformed synthetic event time: {policy}.")
    if any(type(row["demand"]) is not int or row["demand"] != 1
           or type(row["retained_at_horizon"]) is not bool or not finite_number(row["start_s"])
           or (row["end_s"] is not None and not finite_number(row["end_s"])) for row in result["occupancy"]):
        raise ValueError(f"Malformed synthetic occupancy record: {policy}.")
    for decision in result["decisions"]:
        candidates = decision["candidates"]
        required = {"task_id", "crane_id", "margin_s", *CANDIDATE_TIMES}
        if not finite_number(decision["now_s"]) or not isinstance(candidates, list) or any(
            not isinstance(option, dict) or set(option) != required
            or any(not finite_number(option[key]) for key in CANDIDATE_TIMES)
            or (option["margin_s"] is not None and not finite_number(option["margin_s"]))
            for option in candidates
        ):
            raise ValueError(f"Incomplete or malformed synthetic candidates: {policy}.")
    metrics = result["metrics"]
    if not isinstance(metrics, dict) or set(metrics) != {*ARCHIVE_SCALARS, "waiting_s"}:
        raise ValueError(f"Incomplete or invalid synthetic outcome metrics: {policy}.")
    waiting = metrics["waiting_s"]
    if (not isinstance(waiting, dict) or set(waiting) != {"pickup", "path", "drop", "seat"}
            or any(not finite_number(value) for value in (*[metrics[key] for key in ARCHIVE_SCALARS],
                                                          *waiting.values()))
            or metrics["hard_violations"] != 0):
        raise ValueError(f"Incomplete or invalid synthetic outcome metrics: {policy}.")
    clearance = verify(case, settings, result, tape)
    gap = result["gap"]
    if (gap != clearance or gap["ok"] is not True
            or any(not finite_number(gap[key]) for key in ("min_gap", "time_s", "threshold", "margin"))
            or metrics["min_gap"] != clearance["min_gap"]):
        raise ValueError(f"Invalid synthetic clearance result: {policy}.")


def check_task_rows(tasks, policy):
    base = set(RESULT_ROWS["tasks"].split())
    for task in tasks:
        reasons = task["reasons"]
        if not isinstance(reasons, list) or any(not isinstance(reason, str) for reason in reasons):
            raise ValueError(f"Malformed synthetic task reasons: {policy}.")
        if type(task["required_in_ef_scope"]) is not bool:
            raise ValueError(f"Malformed synthetic task scope flag: {policy}.")
        if any(task[key] is not None and not finite_number(task[key])
               for key in ("plan_target_s", "drop_complete_s", "wait_censored_s")):
            raise ValueError(f"Malformed synthetic task time: {policy}.")
        if task["drop_complete_s"] is None:
            if set(task) != base or task["crane_id"] is not None:
                raise ValueError(f"Malformed synthetic undelivered task: {policy}.")
            continue
        required = base | DELIVERED_TIMES | {"source", "receiver", "margin_s"}
        service = task.keys() & {"service_start_s", "service_end_s"}
        if (set(task) != required | service
                or any(not isinstance(task[key], str) for key in ("source", "receiver", "crane_id"))
                or any(not finite_number(task[key]) for key in DELIVERED_TIMES | service)
                or (task["margin_s"] is not None and not finite_number(task["margin_s"]))
                or task["delivered_s"] != task["drop_complete_s"]):
            raise ValueError(f"Incomplete or malformed synthetic delivered task: {policy}.")


def check_shared_candidates(runs):
    # A common tape and dispatch prefix imply the same feasible option inventory
    # before another policy-dependent choice can change the state.
    snapshots = {}
    for run in runs.values():
        prefix = ()
        for decision in run["decisions"]:
            options = {(item["task_id"], item["crane_id"]): item for item in decision["candidates"]}
            snapshot = (decision["now_s"], options)
            if snapshots.setdefault(prefix, snapshot) != snapshot:
                raise ValueError("Synthetic strategies disagree on candidates at a shared dispatch prefix.")
            prefix += ((decision["chosen_task_id"], decision["chosen_crane_id"]),)
        if snapshots.setdefault(prefix, None) is not None:
            raise ValueError("Synthetic strategies disagree on termination at a shared dispatch prefix.")


def run(args):
    configs = {s: case_and_profile(s) for s in SCENARIOS}
    out = protected_output(args.output)
    private_root = (Path(__file__).resolve().parents[2] / "local/stage03_a_q2_a2").resolve()
    if private_root not in out.parents:
        raise ValueError("Choose an output below local/stage03_a_q2_a2/.")
    if args.detail_from:
        detail = detail_from_archive(args.detail_from, configs)
        out.mkdir(parents=True, exist_ok=False)
        write(out / "detail.json", detail)
        return
    out.mkdir(parents=True, exist_ok=False)
    if args.sensitivity_only:
        case, _ = configs["S1"]
        motion = read_json(B_PUBLIC / "q2_parameter_pack.json")["motion_profile"]
        sensitivity = {"crowded": condition(motion, layout="crowded"),
                       "clearance_high": condition(motion, clearance="high")}
        write(out / "configuration.json", {"frozen_case": case, "profiles": sensitivity,
                                            "source_scenario": "S1", "master_seed": MASTER_SEED,
                                            "criteria": CRITERIA})
        summary = {}
        for level, profile in sensitivity.items():
            experiment_result = experiment(case, profile, PILOT_REPLICATES, out / f"{level}.jsonl.gz")
            summary[level] = experiment_result
            print(f"{level}: different choices {experiment_result['differing_decisions']}/{PILOT_REPLICATES}")
        write(out / "summary.json", summary)
        return
    write(out / "configuration.json", configuration(configs))
    summaries = {}
    for scenario, (case, profile) in configs.items():
        pilot = experiment(case, profile, PILOT_REPLICATES, out / f"{scenario}_pilot.jsonl.gz")
        main = None
        if not args.pilot_only and pilot["differing_decisions"]:
            main = experiment(case, profile, MAIN_REPLICATES, out / f"{scenario}_main.jsonl.gz",
                              start=PILOT_REPLICATES)
        summaries[scenario] = {"pilot": pilot, "main": main}
        print(f"{scenario}: pilot different choices {pilot['differing_decisions']}/{pilot['replicates']}"
              + (f", main {main['differing_decisions']}/{main['replicates']}" if main else ""))
    write(out / "summary.json", summaries)
    if not args.pilot_only:
        started = {scenario for scenario, values in summaries.items() if values["main"] is not None}
        write(out / "detail.json", summarize_details(out, configs, started))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--pilot-only", action="store_true")
    modes.add_argument("--sensitivity-only", action="store_true", help="Run only the bounded S1 profile controls.")
    modes.add_argument("--detail-from", type=Path, help="Derive timing and continuity tables without simulation.")
    run(parser.parse_args())


if __name__ == "__main__":
    main()
