"""Audit plan, timing and calibration evidence without reconstructing Q2 experiments."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
from xml.etree import ElementTree
from zipfile import ZipFile

from q2_random import _allocation


ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "problem/data/processed"
ARCHIVE = ROOT / "local/stage03_a_q2/delivery_parking_fix"
APPROVED = BASE / "stage02_b_ladle_identity_approved"
SIDECARS = ROOT / "local/stage03_q2_b/delivery"
OUTPUT = ROOT / "local/stage03_a_q2_a2/evidence.json"
SOURCE_SHA = "c01157f16f3873e7699d53277fee580ce4769c1643ea805693becec61ef39673"
WINDOWS = ("Q1W01", "Q1W07")
CAST_ENDPOINTS = {"plan_cast_start": "supply_start", "plan_cast_end": "supply_end"}
PAIR_STATUS = ("ontime", "observed_late", "no_event_by_cutoff", "unmapped", "not_due",
               "pre_window", "no_unique_plan_time")


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def csv_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def frozen_files(archive, sidecars, approved):
    """Verify the specific input files consumed by this audit."""
    source = archive / "manifest.json"
    if sha(source) != SOURCE_SHA:
        raise ValueError("Unexpected reference archive")
    a = read(source)
    required = ["summary.json"]
    for window in WINDOWS:
        required.extend((f"{window}_case.json", f"{window}/main/replicates.jsonl.gz"))
    if any(sha(archive / file) != a["outputs"][file] for file in required):
        raise ValueError("Archive input changed")
    expected = a["b_inputs"]["private"]
    if any(sha(sidecars / file) != digest for file, digest in expected.items()):
        raise ValueError("B input changed")
    approved_hashes = read(sidecars / "q2_audit.json")["provenance"]["approved_stage02_sha256"]
    if any(sha(approved / file) != digest for file, digest in approved_hashes.items()):
        raise ValueError("Approved derived data changed")
    return a


def source_schema(raw_dir, statement, audit):
    """Check approved workbook bytes and inspect field names without exporting rows."""
    import pandas as pd

    keywords = ("断浇", "停浇", "终浇", "重引锭", "更换中包", "缓冲", "间隔",
                "续浇", "来源位", "吊罐位", "可吊", "公告", "可见")
    found = []
    for book in audit["workbooks"]:
        file = raw_dir / book["file"]
        if sha(file) != book["sha256"]:
            raise ValueError("Unapproved source workbook")
        with pd.ExcelFile(file, engine=book["engine"]) as work:
            for sheet in work.sheet_names:
                columns = pd.read_excel(work, sheet, nrows=0).columns
                found.extend((file.name, str(column)) for column in columns
                             if any(word in str(column) for word in keywords))
    with ZipFile(statement) as source:
        xml = ElementTree.fromstring(source.read("word/document.xml"))
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    body = ["".join(t.text or "" for t in node.findall(".//w:t", ns))
            for node in xml.findall(".//w:p", ns)]
    return {
        "verified_workbooks": len(audit["workbooks"]),
        "statement_sha256": sha(statement),
        "matching_headers": [{"workbook": f, "header": h} for f, h in sorted(set(found))],
        "statement_paragraph_mentions": {k: sum(k in s for s in body) for k in keywords},
    }


def plan_ledger(events, case):
    """Build stable endpoint keys in memory; no identities or absolute times are exported."""
    heats = {task["heat"] for task in case["tasks"]}
    plan = defaultdict(set)
    for row in events:
        if (row["heat_id"] in heats and row["record_type"] == "plan"
                and row["event_status"] == "canonical" and row["time_s"]):
            plan[row["heat_id"], row["campaign"], row["event"]].add(int(row["time_s"]))
    campaigns = defaultdict(set)
    for heat, campaign, _ in plan:
        campaigns[heat].add(campaign)
    if set(campaigns) != heats or any(len(s) != 1 or not next(iter(s)) for s in campaigns.values()):
        raise ValueError("Frozen roster lacks unique planned campaign membership")
    known = {(h, c, role): next(iter(times)) for (h, c, role), times in plan.items() if len(times) == 1}
    origin = min(t for (_, _, role), t in known.items() if role == "plan_bof_end")
    rows = []
    casting = [t for t in case["tasks"] if (t.get("service") or {}).get("kind") == "cast"]
    cast = {t["heat"]: t for t in casting}
    if len(cast) != len(casting):
        raise ValueError("More than one bound casting task per heat")
    for heat, campaign, role in sorted(known):
        if role not in CAST_ENDPOINTS or heat not in cast:
            continue
        target = known[heat, campaign, role] - origin
        t = cast[heat]
        model_target = t["service"]["not_before_s"]
        if role == "plan_cast_end":
            model_target += t["service"]["duration_s"]
        if target != model_target:
            raise ValueError("Aligned plan endpoint changed against frozen case")
    for heat, keys in sorted(campaigns.items()):
        campaign = next(iter(keys))
        for role, endpoint in CAST_ENDPOINTS.items():
            due = known.get((heat, campaign, role))
            # (heat, campaign, process, target event, relative deadline) is the stable key.
            key = (heat, campaign, "casting", endpoint, due - origin if due is not None else None)
            rows.append((key, cast[heat]["id"] if heat in cast else None))
    return known, rows


def deadline_outcome(due, mapped, observed, horizon):
    if due is None:
        return "no_unique_plan_time"
    if due < 0:
        return "pre_window"
    if due > horizon:
        return "not_due"
    if not mapped:
        return "unmapped"
    if observed is None or observed > horizon:
        return "no_event_by_cutoff"
    return "ontime" if observed <= due + 1e-8 else "observed_late"


def endpoint_results(source, case, ledger):
    """Compare only same-semantic casting milestones against planned timestamps."""
    total = defaultdict(Counter)
    joint = defaultdict(Counter)
    seen = set()
    same = 0
    with gzip.open(source, "rt", encoding="utf-8") as stream:
        for line in stream:
            row = json.loads(line)
            rep = row["replicate_id"]
            if rep in seen or set(row["strategies"]) != {"fcfs", "tight_margin", "quantile_buffer"}:
                raise ValueError("Incomplete endpoint comparison replicate")
            seen.add(rep)
            series = {}
            for policy, result in row["strategies"].items():
                events = {(e["task_id"], e["event_type"]): e["time_s"] for e in result["events"]
                          if e["event_type"] in CAST_ENDPOINTS.values()}
                outcomes = {}
                heat_statuses = defaultdict(list)
                for key, task in ledger:
                    endpoint, due = key[-2:]
                    state = deadline_outcome(due, task is not None, events.get((task, endpoint)),
                                             case["horizon_s"])
                    outcomes[key] = state
                    total[policy, endpoint][state] += 1
                    heat_statuses[key[0], key[1]].append(state)
                for statuses in heat_statuses.values():
                    if "unmapped" in statuses:
                        label = "unmapped"
                    elif any(s in statuses for s in ("pre_window", "not_due", "no_unique_plan_time")):
                        label = "not_jointly_due_or_unknown"
                    elif "no_event_by_cutoff" in statuses:
                        label = "at_least_one_event_absent_by_cutoff"
                    elif any(s == "observed_late" for s in statuses):
                        label = "both_observed_at_least_one_late"
                    else:
                        label = "both_ontime"
                    joint[policy][label] += 1
                series[policy] = outcomes
            same += all(x == series["fcfs"] for x in series.values())
    if seen != set(range(500)):
        raise ValueError("Expected 500 frozen main replicates per window")
    results = defaultdict(dict)
    for (strategy, endpoint), values in sorted(total.items()):
        known_due = sum(values[k] for k in PAIR_STATUS[:4])
        mapped_due = known_due - values["unmapped"]
        bounds = ([values["ontime"] / known_due,
                   (values["ontime"] + values["unmapped"]) / known_due] if known_due else None)
        results[strategy][endpoint] = {
            "counts": {k: values[k] for k in PAIR_STATUS},
            "known_due": known_due,
            "mapped_due": mapped_due,
            "on_time_share_mapped_due": values["ontime"] / mapped_due if mapped_due else None,
            "due_milestone_on_time_interval_given_unmapped": bounds,
        }
    return {
        "paired_repeats": len(seen), "identical_outcome_repeats": same, "by_strategy": dict(results),
        "casting_stage_both_milestones_by_strategy": {p: dict(x) for p, x in sorted(joint.items())},
    }


def duration_profile(case, calibration, statistics, override=None):
    """Inventory consumed model families without drawing any new realization."""
    tasks, models, pairs = _allocation(case, calibration, calibration["model_selection"], override)
    coverage = Counter(models[tid] for tid in tasks if not tasks[tid]["blocks"])
    pair_counts = Counter(models[left["id"]][0] for left, right in pairs
                          if not left["blocks"] and not right["blocks"])
    output = []
    for (stratum, family), count in sorted(coverage.items(), key=str):
        fit = statistics["strata"].get(stratum, {})
        output.append({
            "stratum": stratum, "family": family, "eligible_task_slots": count,
            "plan_mean_anchored": fit.get("basis") == "paired_plan_ratio",
            "sample_counts": fit.get("n"),
            "held_out_metrics": fit.get("final_holdout", {}).get(family),
            "metric_unit": "ratio" if fit.get("basis") == "paired_plan_ratio" else "s",
            "pairs_with_both_slots_eligible": pair_counts[stratum] if family == "block_pair" else 0,
        })
    return output


def audit(archive, sidecars, approved, raw_dir, statement):
    frozen_files(archive, sidecars, approved)
    original = read(approved / "audit.json")
    events = csv_rows(approved / "events.csv")
    actual = [e for e in events if e["record_type"] == "actual"]
    visible = sum(bool(e.get("visible_at_s") or e.get("visible_at")) for e in actual)
    cal = read(sidecars / "q2_calibration.json")
    stats = read(sidecars / "q2_audit.json")["statistics"]
    windows = read(sidecars / "q2_window_manifest.json")
    pub = read(ROOT / "stages/03_implementation/A/Q2_METRIC_SUPPLEMENT_SUMMARY.json")
    if pub["frozen_manifest_sha256"] != SOURCE_SHA:
        raise ValueError("Metric supplement comes from another archive")
    cases = {}
    for window in WINDOWS:
        case = read(archive / f"{window}_case.json")
        known, ledger = plan_ledger(events, case)
        metrics = next(x for x in pub["experiments"] if x["window"] == window and x["condition"] == "main")
        cases[window] = {
            "frozen_roster_heats": len({t["heat"] for t in case["tasks"]}),
            "frozen_roster_legs": len(case["tasks"]),
            "frozen_confirmed_ef_legs": sum(t["required_in_ef_scope"] is True for t in case["tasks"]),
            "frozen_seat_denominator": sum(t["plan_target_s"] is not None for t in case["tasks"]),
            "unique_planned_endpoints": dict(sorted(Counter(role for _, _, role in known).items())),
            "casting_milestones_only": endpoint_results(
                archive / window / "main/replicates.jsonl.gz", case, ledger),
            "model_supply_gap_proxy": metrics["strategies"]["fcfs"]["supply_gap_proxy"],
            "active_random_strata": duration_profile(case, cal, stats),
            "lf1_empirical_sensitivity_strata": duration_profile(case, cal, stats, "empirical"),
        }
    return {
        "schema": "mcm-uestc.q2-a2-evidence/1",
        "frozen_archive_manifest_sha256": SOURCE_SHA,
        "source_schema_checks": source_schema(raw_dir, statement, original),
        "source_active_heats": sum(original["plan_valid_unique_heats_by_route"].values()),
        "source_timing_evidence": {
            "actual_event_observations": len(actual), "actual_observations_with_visibility": visible,
            "has_visibility_field": bool(actual and {"visible_at", "visible_at_s"} & actual[0].keys()),
            "cart_arrival_proxy_check": original["cart_to_lift_time_check"],
            "verified_root_source_admission_delay": None,
            "verified_independent_competition_windows": windows["verified_independent_competition_windows"],
        },
        "production_plan_completion_rate": None,
        "full_due_process_on_time_rate": None,
        "actual_casting_interruptions": None,
        "reason": {
            "full_plan": "BOF plan end is an upstream anchor and refining slots are not confirmed same-semantic "
                         "deadlines. Plan seat, slag, transfer, repair and return targets are insufficient.",
            "casting": "Master stop and equipment end records are used as ordinary casting end endpoints. "
                       "There is no approved field identifying disruption or allowable buffer in the input.",
            "root": "Historical lift minus prior endpoint mixes preparation, vehicle movement and queueing.",
        },
        "windows": cases,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, default=ARCHIVE)
    parser.add_argument("--approved", type=Path, default=APPROVED)
    parser.add_argument("--sidecars", type=Path, default=SIDECARS)
    parser.add_argument("--raw-dir", type=Path)
    parser.add_argument("--statement", type=Path)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    raw_dir, statement = args.raw_dir, args.statement
    if raw_dir is None or statement is None:
        source = next((ROOT / "docs/校赛题目").glob("B*"))
        raw_dir = raw_dir or source / "附数据文件"
        statement = statement or next(source.glob("*.docx"))
    output = args.output.resolve()
    allowed = (ROOT / "local/stage03_a_q2_a2").resolve()
    if allowed not in output.parents or output.exists():
        raise ValueError("Choose a new output under local/stage03_a_q2_a2")
    relative = output.relative_to(ROOT.resolve()).as_posix()
    if (subprocess.run(["git", "check-ignore", "-q", "--", relative], cwd=ROOT).returncode
            or subprocess.check_output(["git", "ls-files", "--", relative], cwd=ROOT)):
        raise ValueError("Output must remain local")
    result = audit(args.archive, args.sidecars, args.approved, raw_dir, statement)
    output.parent.mkdir(exist_ok=True, parents=True)
    with output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(result, stream, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)
        stream.write("\n")
    print("Verified frozen evidence and 1,000 archived main-condition repetitions.")


if __name__ == "__main__":
    main()
