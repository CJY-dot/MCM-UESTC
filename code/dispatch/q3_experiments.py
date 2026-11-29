"""Run the registered Q3 paired comparisons on verified, read-only Q2 inputs."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
import gzip
from itertools import combinations
import json
from math import isclose
from pathlib import Path
import platform
import subprocess

from q2_scenario import ROOT, condition, digest, file_hash, load_b
from q2_a2_synthetic import MASTER_SEED, SCENARIOS, case_and_profile, configuration, tape_and_forecast
from q2_metric_supplement import (
    ARCHIVE, SOURCE_DIGEST, casting_gaps, distribution, output_dir, read, save, sha, summarize_wait,
    verified_archive,
)
from q2_motion_audit import audit_motion
from q2_random import build_tape, forecast_map
from q2_supplement_tasks import task_metrics
from q2_supplement_tracks import vehicle_metrics
from q2_supplement_wait import waiting_rows
from q3_scheduler import Fault, reference_plan, run_q3
from run_q2 import verify_resources

DEFAULT_CONFIG = ROOT / "stages/03_implementation/C/q3_experiment_config.json"
CONFIG_LF_SHA = "db06430a3b88c82cfb2be3a3daf1d913221e0cd443f01a83687df3ea94b99c71"
CONFIG_COMMITS = ("03bf1b3341d58ad89abcf1a0efad83fd6f4efc56", "03f99cc5c7d43d9157be98a0f5bd6b586193a713")
OUTPUT_ROOT = ROOT / "local/stage03_q3_c_fault_rescheduling"
A2_DIR = ROOT / "local/stage03_a_q2_a2/synthetic"
A2_MANIFEST = ROOT / "stages/03_implementation/A/Q2_A2_SHA256SUMS.txt"
A2_MANIFEST_LF_SHA = "5858b2ad9361e4d001df19c72cb8c166caa9177fcc0163f585b9b8d5fe5e9abd"
POLICIES = ("A", "B", "C")
CLASSIFICATIONS = {
    "no_fault_replay", "strict_plan_feasible", "necessary_delay_with_witness",
    "physically_infeasible", "search_undetermined",
}
CORE_COUNTS = ("target_ef", "plan_targets", "completed_ef", "delivered_ef", "on_time",
               "late_count", "unserved_targets", "late_total_s", "late_max_s")
PAIR_METRICS = (
    "completed_ef", "delivered_ef", "on_time", "late_count", "unserved_targets", "late_total_s",
    "unfinished_ef", "changed_actions", "pickup_shift_s", "reference_unexecuted",
    "wait_complete_sum_s", "wait_observed_lower_sum_s", "wait_common_complete_sum_s",
    "empty_move_s", "loaded_move_s",
    "minimum_clearance_m", "recovery_elapsed_s",
)
EPS = 1e-8


@dataclass(frozen=True)
class Sample:
    source: str
    case: dict
    profile: dict
    forecasts: dict
    tape: dict
    replicate: int
    archived_fcfs: dict


def frozen_config(path):
    if file_hash(path, normalize=True) != CONFIG_LF_SHA:
        raise ValueError("The Q3 configuration differs from the preregistered LF fingerprint.")
    return read(path)


def read_replicates(path, ids, expected_inventory):
    """Reject illegal or incomplete archive keys before returning the registered slice."""
    selected = {}
    seen = set()
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        for line in stream:
            row = json.loads(line)
            rep = row["replicate_id"]
            if type(rep) is not int or rep in seen or rep not in expected_inventory:
                raise ValueError("Unexpected or duplicate replicate key in frozen input.")
            seen.add(rep)
            if rep in ids:
                selected[rep] = row
    if seen != expected_inventory or set(selected) != set(ids) or len(selected) != len(ids):
        raise ValueError("Incomplete replicate inventory or missing registered sample.")
    return selected


def historical_samples(config):
    manifest = verified_archive(ARCHIVE)
    source = load_b()
    if config["g0_manifest_sha256"] != SOURCE_DIGEST or source["hashes"] != manifest["b_inputs"]:
        raise ValueError("Q3 historical inputs do not match the approved G0 and B versions.")
    inputs = {"manifest_sha256": SOURCE_DIGEST, "verified_members": len(manifest["outputs"]),
              "sidecar_count": len(source["hashes"]["private"]), "window_conditions": {}}
    samples = []
    spec = config["historical"]
    for window in spec["windows"]:
        case = read(ARCHIVE / f"{window}_case.json")
        folder = ARCHIVE / window / spec["condition"]
        setup = read(folder / "settings.json")
        settings, profile = setup["settings"], setup["profile"]
        families = source["calibration"]["model_selection"]
        policy = source["policy_parameters"] | {"model_selection": families}
        lf1 = settings["override_lf1"]
        if lf1:
            policy["model_selection"] = {key: "empirical" if key.startswith("lf_duration/LF1") else model
                                         for key, model in families.items()}
        common = digest({"case": case, "profile": profile, "policy": policy, "settings": settings})
        expected_profile = condition(source["motion_profile"], **{key: settings[key] for key in
                                     ("scale", "layout", "motion", "clearance")})
        if (settings["strict"] or profile != expected_profile or setup["case_sha256"] != digest(case)
                or manifest["windows"][window]["case_sha256"] != setup["case_sha256"]
                or setup["common_input_sha256"] != common):
            raise ValueError("Historical case, condition or common input hash changed.")
        forecasts = forecast_map(case, policy, policy["model_selection"],
                                 int(settings["quantile"][1:]), override_lf1=lf1)
        ids = spec["replicate_ids"]
        selected = read_replicates(folder / "replicates.jsonl.gz", ids, set(range(setup["replicates"])))
        for rep in ids:
            row = selected[rep]
            tape = row["durations_s"]
            regenerated = build_tape(case, source["calibration"], setup["master_seed"], rep, lf1)
            if (row["master_seed"] != setup["master_seed"] or row["common_input_sha256"] != common
                    or row["duration_tape_sha256"] != digest(tape) or digest(tape) != digest(regenerated)):
                raise ValueError("Historical tape does not match the registered B draw.")
            samples.append(Sample(window, case, profile, forecasts, tape, rep, row["strategies"]["fcfs"]))
        inputs["window_conditions"][window] = {"condition": spec["condition"], "seed": setup["master_seed"],
                                               "replicates": ids}
    return samples, inputs


def synthetic_samples(config):
    if file_hash(A2_MANIFEST, normalize=True) != A2_MANIFEST_LF_SHA or config["seed"] != MASTER_SEED:
        raise ValueError("A2 synthetic manifest or seed changed.")
    registered = {}
    for line in A2_MANIFEST.read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            expected, relative = line.split("  ", maxsplit=1)
            if relative in registered:
                raise ValueError("Duplicate A2 manifest member.")
            registered[relative] = expected
    label = config["synthetic"]["scenario"]
    paths = (A2_DIR / "configuration.json", A2_DIR / f"{label}_main.jsonl.gz")
    for path in paths:
        if sha(path) != registered[path.relative_to(ROOT).as_posix()]:
            raise ValueError("An authorized A2 member failed its original byte fingerprint.")
    configs = {name: case_and_profile(name) for name in SCENARIOS}
    if digest(read(paths[0])) != digest(configuration(configs)):
        raise ValueError("S2 case/profile do not match the archived A2 generator.")
    ids = config["synthetic"]["replicate_ids"]
    selected = read_replicates(paths[1], ids, set(range(40, 540)))
    case, profile = configs[label]
    samples = []
    for rep in ids:
        row = selected[rep]
        tape, forecasts = tape_and_forecast(case, rep)
        if row["tape_sha256"] != digest(tape) or row["tape_sha256"] != digest(row["tape"]):
            raise ValueError("A2 tape does not match the registered synthetic draw.")
        samples.append(Sample(label, case, profile, forecasts, row["tape"], rep, row["results"]["fcfs"]))
    return samples, {"original_manifest_lf_sha256": A2_MANIFEST_LF_SHA,
                     "configuration_sha256": sha(paths[0]), "main_repeats_sha256": sha(paths[1]),
                     "seed": MASTER_SEED, "replicates": ids}


def fault_for(case, spec, label):
    target = spec["target"]
    duration = spec["duration_s"]
    if spec["kind"] == "root_delay":
        roots = {task["id"]: task["rho_s"] for task in case["tasks"]
                 if task["kind"] == "ef" and not task["blocks"] and task["predecessor"] is None
                 and task["rho_s"] is not None}
        if target == "first_available_root":
            target = min(roots, key=lambda key: (roots[key], key))
        start = max(0, roots[target])
    else:
        start = spec["start_s"]
    return Fault(fault_id=label, kind=spec["kind"], target=target, start_s=start,
                 end_s=start + duration, notice_s=start + spec["notice_lag_s"],
                 clear_s=start + duration + spec["clear_lag_s"])


def trials(config, samples):
    for scenario, experiment in config["experiments"].items():
        for sample in samples[experiment["source"]]:
            group = f"{scenario}/{sample.source}"
            if scenario == "F4":
                for duration in experiment["duration_s"]:
                    spec = experiment["fault_template"] | {"duration_s": duration}
                    faults = (fault_for(sample.case, spec, "F4-1"),) if duration else ()
                    yield f"{group}/{duration:04d}s", sample, faults
            else:
                faults = tuple(fault_for(sample.case, spec, f"{scenario}-{i}")
                               for i, spec in enumerate(experiment["faults"], 1))
                yield group, sample, faults


def trace_prefix(result, start):
    """Project accepted trajectories to the actual executed interval [0, start]."""
    rows = []
    for segment in result["trajectories"]:
        if segment["t0_s"] >= start:
            continue
        if segment["t1_s"] <= start:
            rows.append(segment)
            continue
        dt = start - segment["t0_s"]
        x = segment["x0"] + segment["v0"] * dt + segment["a"] * dt ** 2 / 2
        v = segment["v0"] + segment["a"] * dt
        rows.append(segment | {"t1_s": start, "x1": x, "v1": v})
    return rows


def pre_notice_prefix(result, time):
    events = [row for row in result["events"] if row["time_s"] < time]
    decisions = [{key: val for key, val in row.items() if key != "strategy"}
                 for row in result["decisions"] if row["now_s"] < time]
    return events, decisions, trace_prefix(result, time)


def validate_and_measure(sample, entry, faults):
    case, profile = sample.case, sample.profile
    result = entry["dispatch"]
    if entry["classification"] not in CLASSIFICATIONS:
        raise ValueError("Unregistered Q3 classification.")
    verify_resources(case, result)
    motion = audit_motion(result, {"profile": profile}, case)
    metrics = result["metrics"]
    if motion["issues"] or not motion["full_track_coverage"] or metrics["hard_violations"]:
        raise ValueError("Independent Q3 resource or motion coverage audit failed.")
    counts, task_rows = task_metrics(case, result)
    if any(not isclose(counts[key], metrics[key], abs_tol=EPS, rel_tol=0) for key in CORE_COUNTS):
        raise ValueError("Q3 reported metrics do not reconcile with the fixed task ledger.")
    waits = waiting_rows(case, result)
    gaps = casting_gaps(case, result)
    cars = vehicle_metrics(case, {"profile": profile}, result)["system"]
    if not isclose(cars["covered_s"], 5 * case["horizon_s"], abs_tol=EPS, rel_tol=0) or cars["unclassified_s"]:
        raise ValueError("Q3 time ledger does not cover five categorized paths.")
    complete = sum(row["duration_s"] for row in waits if row["status"] == "complete")
    censored = sum(row["duration_s"] for row in waits if row["status"] == "censored")
    margins = [task["plan_target_s"] - task["drop_complete_s"] for task in task_rows
               if task["plan_status"] in {"on_time", "late"}]
    recovery = entry["recovery"]
    if faults:
        initial = min(fault.start_s for fault in faults)
        if recovery["at_s"] is None:
            if (recovery["elapsed_s"] is not None or recovery["censor_lower_s"] is None
                    or not isclose(recovery["censor_lower_s"], max(0, case["horizon_s"] - initial),
                                   abs_tol=EPS, rel_tol=0)):
                raise ValueError("Q3 recovery censoring must use the frozen observation cutoff.")
        elif (not max(fault.clear_s for fault in faults) - EPS <= recovery["at_s"] <= case["horizon_s"] + EPS
              or recovery["elapsed_s"] is None
              or not isclose(recovery["elapsed_s"], recovery["at_s"] - initial, abs_tol=EPS, rel_tol=0)
              or recovery["unresolved_n"] or recovery["censor_lower_s"] is not None):
            raise ValueError("Recovery timestamp disagrees with confirmation, observation or the registered predicate.")
    metrics = {
        **{key: counts[key] for key in (*CORE_COUNTS, "unfinished_ef", "undelivered_ef",
                                      "undeclared_route_ef", "delivered_unfinished_ef")},
        "completion_rate": counts["completed_ef"] / counts["target_ef"],
        "on_time_rate": counts["on_time"] / counts["plan_targets"],
        "changed_actions": entry["changes"]["count"],
        "pickup_shift_s": entry["changes"]["abs_pickup_shift_s"],
        "reference_unexecuted": entry["changes"]["unobserved_reference_actions"],
        "wait_complete_sum_s": complete,
        "wait_observed_lower_sum_s": complete + censored,
        "empty_move_s": cars["empty_move_s"],
        "loaded_move_s": cars["loaded_move_s"],
        "yield_move_s": cars["yield_move_s"],
        "post_drop_parking_move_s": cars["post_drop_parking_move_s"],
        "system_covered_vehicle_s": cars["covered_s"],
        "minimum_clearance_m": motion["min_gap"],
        "minimum_clearance_margin_m": motion["min_margin"],
        "minimum_observed_seating_margin_s": min(margins, default=None),
        "competition_rounds": sum(len({c["task_id"] for c in d["candidates"]}) >= 2
                                  for d in result["decisions"]),
        "recovery_elapsed_s": recovery["elapsed_s"] if faults else None,
        "recovery_censor_lower_s": recovery["censor_lower_s"] if faults else None,
        "recovery_affected_tasks": recovery["affected_required_n"],
        "recovery_unresolved_tasks": recovery["unresolved_n"],
    }
    return metrics, waits, gaps


def compact_distribution(values):
    batch = [value for value in values if value is not None]
    stat = distribution(batch)
    if stat["n"] == 1 and len(values) > 1:
        # A lone observation remains a usable coverage count in a multi-run group.
        return {"n": 1, "mean": None, "p50": None, "p90": None}
    return stat


def group_statistics(entries):
    """Summarize only outcomes; task IDs, action times and sample rows stay private."""
    policies = {}
    for policy in POLICIES:
        subset = [item[policy] for item in entries]
        metrics = {key: compact_distribution([entry["metrics"][key] for entry in subset])
                   for key in subset[0]["metrics"]}
        by_stage = defaultdict(list)
        for entry in subset:
            for row in entry["waits"]:
                by_stage[row["stage"]].append(row)
        modes = Counter()
        blocked = Counter()
        certificate_shortfalls = defaultdict(list)
        for entry in subset:
            modes.update(entry["decision_modes"])
            blocked.update(entry["blocked_checks"])
            for certificate in entry["certificates"]:
                certificate_shortfalls[certificate["deadline_type"]].append(certificate["shortfall_lower_s"])
        policies[policy] = {
            "metrics": metrics,
            "classifications": dict(Counter(entry["classification"] for entry in subset)),
            "recovery_status": dict(Counter(entry["recovery_status"] for entry in subset)),
            "wait_by_stage": {key: summarize_wait(rows) for key, rows in by_stage.items()},
            "supply_gap_proxy": summarize_wait([row for entry in subset for row in entry["gaps"]]),
            "decision_modes": dict(modes),
            "blocked_checks": dict(blocked),
            "deadline_shortfall_lower_s": {key: compact_distribution(values)
                                           for key, values in certificate_shortfalls.items()},
        }
    paired = {}
    for left, right in combinations(POLICIES, 2):
        comparison = {}
        for key in PAIR_METRICS:
            pairs = [(item[left]["metrics"][key], item[right]["metrics"][key]) for item in entries]
            deltas = [None if lval is None or rval is None else rval - lval for lval, rval in pairs]
            comparison[key] = compact_distribution(deltas) | {
                "lower_n": sum(value is not None and value < -EPS for value in deltas),
                "higher_n": sum(value is not None and value > EPS for value in deltas),
                "equal_n": sum(value is not None and abs(value) <= EPS for value in deltas),
            }
        paired[f"{right}_minus_{left}"] = comparison
    return {"samples": len(entries), "policies": policies, "paired": paired}


def compare_commonly_observed_waits(measured):
    complete = {
        policy: {(row["task_id"], row["stage"]): row["duration_s"] for row in entry["waits"]
                 if row["status"] == "complete"}
        for policy, entry in measured.items()
    }
    common = sorted(set.intersection(*(set(rows) for rows in complete.values())))
    for policy, records in complete.items():
        measured[policy]["metrics"].update(
            wait_common_complete_n=len(common),
            wait_common_complete_sum_s=sum(records[key] for key in common) if common else None,
        )


def execute(config, samples, output):
    groups = defaultdict(list)
    f0 = Counter()
    no_fault_controls = Counter()
    with (output / "private_runs.jsonl.gz").open("xb") as raw:
        with gzip.GzipFile(filename="", fileobj=raw, mode="wb", mtime=0) as trace:
            for label, sample, faults in trials(config, samples):
                plan = reference_plan(sample.case, sample.profile, sample.forecasts)
                common = {"case": sample.case, "profile": sample.profile, "forecasts": sample.forecasts,
                          "tape": sample.tape, "faults": [asdict(fault) for fault in faults], "plan": plan,
                          "rolling": config["rolling"]}
                before = digest(common)
                cutoff = min((fault.notice_s for fault in faults), default=sample.case["horizon_s"])
                detail, measured, prefix = {}, {}, None
                for policy in POLICIES:
                    entry = run_q3(sample.case, sample.profile, sample.tape, sample.forecasts, faults,
                                   policy, config["rolling"], plan=plan)
                    if before != digest(common):
                        raise ValueError("A Q3 policy changed its shared comparison inputs.")
                    dispatch = entry["dispatch"]
                    if not faults:
                        if dispatch != sample.archived_fcfs:
                            changed = sorted(key for key in dispatch if dispatch[key] != sample.archived_fcfs.get(key))
                            raise ValueError(f"{label}/{policy} failed exact frozen FCFS replay: {changed}.")
                        (f0 if label.startswith("F0/") else no_fault_controls)[policy] += 1
                    current = pre_notice_prefix(dispatch, cutoff)
                    if prefix is not None and current != prefix:
                        raise ValueError("A Q3 paired policy diverged before the first announcement.")
                    prefix = current
                    metrics, waits, gaps = validate_and_measure(sample, entry, faults)
                    recovery = ("not_applicable" if not faults else
                                "observed" if entry["recovery"]["at_s"] is not None else "right_censored")
                    measured[policy] = {"classification": entry["classification"], "metrics": metrics,
                                        "waits": waits, "gaps": gaps, "recovery_status": recovery,
                                        "certificates": entry["certificates"],
                                        "decision_modes": entry["audit"]["decision_modes"],
                                        "blocked_checks": entry["audit"]["blocked_checks"]}
                    detail[policy] = entry
                compare_commonly_observed_waits(measured)
                groups[label].append(measured)
                row = {"group": label, "replicate_id": sample.replicate, "common_input_sha256": before,
                       "inputs": common, "policy_outputs": detail, "derived_metrics": measured}
                trace.write((json.dumps(row, ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n").encode("utf-8"))
    return {"f0_exact_q2_fcfs": dict(f0), "f4_zero_exact_a2_fcfs": dict(no_fault_controls),
            "total_paired_samples": sum(map(len, groups.values())),
            "total_policy_runs": sum(map(len, groups.values())) * len(POLICIES),
            "groups": {label: group_statistics(entries) for label, entries in groups.items()}}


def historical_release(value, metric=""):
    """Release small historical groups without exact singletons or quantiles."""
    if not isinstance(value, dict):
        return value
    if {"n", "mean", "p50", "p90"} <= value.keys():
        n, mean = value["n"], value["mean"]
        if n < 2 or mean is None:
            released = None
        elif "rate" in metric or "fraction" in metric:
            released = round(mean, 3)
        elif metric.endswith("_m") or not metric.endswith("_s") and metric in CORE_COUNTS:
            released = round(mean, 2)
        else:
            released = round(mean, 0)
        return {"n": n, "mean": released,
                **{key: val for key, val in value.items() if key in {"lower_n", "higher_n", "equal_n"}}}
    return {key: historical_release(child, metric if key in {"complete_case", "observed_lower_bound"}
                                   else key) for key, child in value.items()}


def public_summary(summary, config):
    history = set(config["historical"]["windows"])
    groups = {key: historical_release(value) if key.split("/")[1] in history else value
              for key, value in summary["groups"].items()}
    return summary | {
        "groups": groups,
        "release_rule": "Historical cells publish counts and rounded means only (minimum two observed values); "
                        "full precision and quantiles stay local. Controlled synthetic cells retain quantiles.",
    }


def run(args):
    config = frozen_config(args.config)
    destination = args.output.resolve()
    if OUTPUT_ROOT.resolve() not in destination.parents:
        raise ValueError("Expected a new ignored directory below local/stage03_q3_c_fault_rescheduling/.")
    if destination.exists():
        raise ValueError("Q3 output directory already exists.")
    historical, historical_input = historical_samples(config)
    synthetic, synthetic_input = synthetic_samples(config)
    output = output_dir(destination)
    samples = {"historical": historical, "synthetic": synthetic}
    comparisons = execute(config, samples, output)
    from q3_crane import controlled_witnesses

    summary = {
        "schema": "mcm-uestc.q3-experiment-summary/1",
        "baseline_sha": config["baseline_sha"],
        "config_lf_sha256": CONFIG_LF_SHA,
        "config_registration_commits": CONFIG_COMMITS,
        "fault_label": config["fault_label"],
        "config_seed": config["seed"],
        "python": platform.python_version(),
        "implementation_lf_sha256": {name: file_hash(ROOT / "code/dispatch" / name, normalize=True)
                                      for name in ("q3_scheduler.py", "q3_audit.py", "q3_crane.py", "q3_experiments.py")},
        "sources": {"historical": historical_input, "synthetic": synthetic_input},
        "sampling": "Same tape, approved physical state, fault and announcements for all policies in a pair.",
        "statistics": "Within-group empirical summaries and paired descriptive differences (right minus left).",
        "waiting_basis": "Report each strategy's observation coverage and the task-stage intersection complete under all three.",
        "site_fault_rates": None,
        "site_casting_interruptions": None,
        "crane_extension": controlled_witnesses(),
        **comparisons,
    }
    save(output / "summary.json", summary)
    save(output / "public_summary.json", public_summary(summary, config))
    save(output / "private_manifest.json", {
        "git_head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        "files": {name: sha(output / name) for name in
                  ("private_runs.jsonl.gz", "summary.json", "public_summary.json")},
    })
    print(f"Verified {summary['total_paired_samples']} Q3 pairs and {summary['total_policy_runs']} policy runs.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default=DEFAULT_CONFIG, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    run(parser.parse_args())


if __name__ == "__main__":
    main()
