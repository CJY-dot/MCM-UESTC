"""Run the registered supplemental A/B/C interlock experiments."""

import argparse
from collections import Counter, defaultdict
from dataclasses import asdict
import gzip
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
import platform
import subprocess
import numpy
import scipy

from q2_scenario import ROOT, digest, load_b
from q2_supplement_wait import waiting_rows
from q3_experiments import (DEFAULT_CONFIG, OUTPUT_ROOT, POLICIES, compact_distribution, frozen_config,
                            output_dir, pre_notice_prefix, read, save, sha, synthetic_samples)
from q3_handoff import controlled_handoff, external_evidence_boundary
from q3_revision import InterlockFault, run_revision
from q3_scheduler import Fault, reference_plan


CONFIG = DEFAULT_CONFIG.with_name("q3_revision_config.json")
MODULES = (
    "q3_revision.py", "q3_revision_audit.py", "q3_handoff.py", "q3_revision_experiments.py",
    "q3_scheduler.py", "q3_audit.py", "q3_crane.py", "q3_experiments.py",
)


def measure(case, result):
    dispatch = result["dispatch"]
    metrics = dispatch["metrics"]
    changes, recovery = result["changes"], result["recovery"]
    waits = waiting_rows(case, dispatch)
    return {key: metrics[key] for key in (
        "target_ef", "plan_targets", "completed_ef", "completion_rate", "delivered_ef",
        "on_time", "on_time_rate", "late_count", "late_total_s", "late_max_s", "unserved_targets",
    )} | {
        "unfinished_ef": metrics["target_ef"] - metrics["completed_ef"],
        "affected_n": len(result["affected_keys"]),
        "recovery_elapsed_s": recovery["elapsed_s"], "recovery_censor_lower_s": recovery["censor_lower_s"],
        "unresolved_tasks": recovery["unresolved_n"], "changed_n": changes["count"],
        "reassigned_n": changes["reassignment_count"],
        "pickup_shift_s": changes["abs_pickup_shift_s"], "drop_shift_s": changes["abs_drop_shift_s"],
        "crane_wait_s": sum(seg["t1_s"] - seg["t0_s"] for seg in dispatch["trajectories"]
                            if seg["mode"] in {"wait_empty", "wait_drop", "fault_hold"}),
        "ladle_wait_complete_s": sum(row["duration_s"] for row in waits if row["status"] == "complete"),
        "ladle_wait_censored_lower_s": sum(row["duration_s"] for row in waits if row["status"] == "censored"),
        "first_observed_recovery_risk_s": result["first_observed_recovery_risk_s"],
        "first_observed_target_miss_s": result["first_observed_target_miss_s"],
        "min_gap_m": result["audit"]["min_gap_m"], "safety_violations": result["audit"]["violations"],
    }


def summarize(rows):
    keys = rows[0]["A"]["metrics"].keys()
    policies = {}
    for arm in POLICIES:
        subset = [row[arm] for row in rows]
        policies[arm] = {
            "metrics": {key: compact_distribution([item["metrics"][key] for item in subset]) for key in keys},
            "classification": dict(Counter(item["classification"] for item in subset)),
            "recovery": dict(Counter("right_censored" if item["metrics"]["recovery_elapsed_s"] is None
                                     else "observed" for item in subset)),
            "interruption_counts": dict(Counter(i["kind"] for item in subset for i in item["interlocks"])),
            "interlock_times": [
                {"kind": i["kind"], "load": i["load"], "cut_s": i["at_s"], "stop_s": i["stop_s"],
                 "stop_x_m": i["stop_x_m"], "resume_s": i["resume_s"],
                 "ready_for_new_task_s": i.get("ready_for_new_task_s")}
                for i in subset[0]["interlocks"]
            ],
            "continued_seat_occupancy": sum(item["seat_retained_over_clear"] for item in subset),
        }
    paired = {}
    for a, b in combinations(POLICIES, 2):
        paired[f"{b}_minus_{a}"] = {
            key: compact_distribution([row[b]["metrics"][key] - row[a]["metrics"][key]
                               if row[a]["metrics"][key] is not None and row[b]["metrics"][key] is not None else None
                               for row in rows]) for key in keys
        }
    return {"paired_n": len(rows), "policies": policies, "paired": paired}


def retained_seat(result, faults):
    return sum(any(hold["resource_id"] == fault.target and hold["start_s"] < fault.start_s
                   and (hold["end_s"] is None or hold["end_s"] > fault.clear_s)
                   for hold in result["dispatch"]["occupancy"]) for fault in faults if fault.kind == "seat_gate")


def run(config_file, output):
    config = read(config_file)
    frozen = frozen_config(DEFAULT_CONFIG)
    source = load_b()
    used_hash = source["hashes"]["private"]["q2_external_boundary.json"]
    if used_hash != config["external_boundary_sha256"]:
        raise ValueError("Unregistered external evidence version.")
    bound = external_evidence_boundary(source["external_boundary"])
    synthetic, provenance = synthetic_samples(frozen | {
        "synthetic": frozen["synthetic"] | {"replicate_ids": config["replicate_ids"]}
    })
    destination = output.resolve()
    if OUTPUT_ROOT.resolve() not in destination.parents:
        raise ValueError("Supplement output must use a new ignored Q3 output directory.")
    out = output_dir(destination)
    groups = defaultdict(list)
    with (out / "private_runs.jsonl.gz").open("xb") as raw, gzip.GzipFile(
        filename="", mode="wb", fileobj=raw, mtime=0
    ) as stream:
        for name, specs in config["groups"].items():
            faults = tuple((InterlockFault if spec["kind"] in {"seat_gate", "crane_outage"} else Fault)(**spec)
                           for spec in specs)
            for sample in synthetic:
                plan = reference_plan(sample.case, sample.profile, sample.forecasts)
                inputs = {"case": sample.case, "profile": sample.profile, "tape": sample.tape,
                          "forecasts": sample.forecasts, "faults": [asdict(f) for f in faults],
                          "plan": plan, "rolling": frozen["rolling"]}
                before = digest(inputs)
                results, prefix, measured = {}, None, {}
                for policy in POLICIES:
                    result = run_revision(sample.case, sample.profile, sample.tape, sample.forecasts,
                                          faults, policy, frozen["rolling"], plan=plan)
                    if result["dispatch"] is None or digest(inputs) != before:
                        raise ValueError(f"The preregistered {name}/{policy} did not have a verified replay.")
                    current = pre_notice_prefix(result["dispatch"], min(f.notice_s for f in faults))
                    if prefix is not None and prefix != current:
                        raise ValueError("Paired strategies diverged before the first notice.")
                    prefix = current
                    results[policy] = result
                    measured[policy] = {"metrics": measure(sample.case, result),
                                        "classification": result["classification"],
                                        "interlocks": result["interruptions"],
                                        "seat_retained_over_clear": retained_seat(result, faults)}
                if len({(arm["metrics"]["target_ef"], arm["metrics"]["plan_targets"])
                        for arm in measured.values()}) != 1:
                    raise ValueError("An arm changed the fixed task denominator.")
                groups[name].append(measured)
                record = {"group": name, "replicate_id": sample.replicate, "input_sha256": before,
                          "inputs": inputs, "results": results}
                stream.write((json.dumps(record, ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n").encode())
    summary = {
        "schema": "mcm-uestc.q3-pr22-supplement/1", "label": config["label"],
        "config_lf_sha256": sha256(config_file.read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
        "registered_input": provenance, "external_evidence_sha256": used_hash,
        "external_production": bound, "synthetic_interface": controlled_handoff(),
        "execution": {"python": platform.python_version(), "numpy": numpy.__version__, "scipy": scipy.__version__},
        "source_lf_sha256": {name: sha256((Path(__file__).parent / name).read_bytes().replace(
            b"\r\n", b"\n")).hexdigest() for name in MODULES},
        "seed": frozen["seed"], "observation_window_s": 3000,
        "paired_n": sum(map(len, groups.values())),
        "policy_runs": 3 * sum(map(len, groups.values())),
        "groups": {name: summarize(rows) for name, rows in groups.items()},
        "earliest_risk_rule": "First observed loss of a previously accepted suffix or a missed target clock. "
                              "This diagnostic is not a physical infeasibility proof.",
    }
    save(out / "summary.json", summary)
    save(out / "private_manifest.json", {"git_head": subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        "files": {name: sha(out / name) for name in ("summary.json", "private_runs.jsonl.gz")}})
    print(f"Verified {summary['paired_n']} supplemental pairs and {summary['policy_runs']} policy replays.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=CONFIG)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    run(args.config, args.output)
