"""Locate and replay the observable G0 checkpoints with two screened tasks."""

from __future__ import annotations

import argparse
from collections import Counter
import copy
import gzip
from heapq import heappop
import inspect
import json
from math import inf
from pathlib import Path
import sys

from q2_motion import state_at
from q2_random import forecast_map
from q2_scheduler import EPS, Dispatch, choose_candidate
from q2_scenario import DELIVERY, ROOT, digest, file_hash, load_b
from q2_metric_supplement import ARCHIVE, COUNTS, WINDOWS, output_dir, verified_archive

sys.path.append(str(ROOT / "stages/03_implementation/C"))
from q2_event_audit import audit_candidates, inspect_event_ledger
from q2_motion_audit import audit_motion


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def save(path, value):
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, ensure_ascii=False, allow_nan=False, indent=2, sort_keys=True)
        stream.write("\n")


def snapshots_of_c_screen(*args):
    """Trace C's unchanged function only for traces with a multi-task width."""
    source, line = inspect.getsourcelines(audit_candidates)
    markers = {}
    for field, needle in (
        ("clear", "eligible_tasks = 0"), ("task", "eligible_tasks += 1"),
        ("snapshot", 'hist["observable_candidate_count"][eligible_tasks] += 1'),
    ):
        matches = [line + i for i, item in enumerate(source) if item.strip() == needle]
        if len(matches) != 1:
            raise ValueError("C audit layout changed; validate the observation markers.")
        markers[matches[0]] = field
    eligible, points = [], []
    code = audit_candidates.__code__

    def tracer(frame, event, ignored):
        if frame.f_code != code:
            return None
        if event == "line":
            field = markers.get(frame.f_lineno)
            if field == "clear":
                eligible.clear()
            elif field == "task":
                eligible.append(frame.f_locals["tid"])
            elif field == "snapshot" and len(eligible) > 1:
                state = frame.f_locals
                if state["eligible_tasks"] != len(eligible):
                    raise ValueError("C width and captured task list differ.")
                points.append({
                    "time_s": state["at"],
                    "necessary_screen_tasks": sorted(eligible),
                    "observable_resource_holders": {
                        resource: sorted(values) for resource, values in state["state"].items()
                    },
                })
        return tracer

    previous = sys.gettrace()
    try:
        sys.settrace(tracer)
        audit_candidates(*args)
    finally:
        sys.settrace(previous)
    return points


def locate(archive):
    for window in WINDOWS:
        case = read(archive / f"{window}_case.json")
        tasks = {t["id"]: t for t in case["tasks"]}
        for condition in COUNTS:
            d = archive / window / condition
            settings = read(d / "settings.json")
            observed = 0
            with gzip.open(d / "replicates.jsonl.gz", "rt", encoding="utf-8") as stream:
                for line in stream:
                    row = json.loads(line)
                    result = row["strategies"]["fcfs"]
                    failures = []

                    def fail(code, **details):
                        failures.append(code)

                    by_task, holdings = inspect_event_ledger(result, tasks, case["horizon_s"], fail)
                    args = (result, tasks, case, settings["profile"], settings["settings"],
                            by_task, holdings, fail)
                    screen, _ = audit_candidates(*args)
                    multi = sum(n for width, n in screen["observable_candidate_count"].items() if width > 1)
                    if multi:
                        found = snapshots_of_c_screen(*args)
                        if len(found) != multi:
                            raise ValueError("Captured checkpoint count differs from C width histogram.")
                        observed += multi
                        yield window, condition, case, settings, row, found
                    if failures:
                        raise ValueError(f"C necessary screening or event ledger raised {sorted(set(failures))}")
            print(f"{window}/{condition}: {observed} necessary-screen multi-task points", flush=True)


def compatible_at_point(dispatch, options, ids):
    """Try both orders of simultaneously open tasks using G0's commitments."""
    for first in options:
        alternative = copy.deepcopy(dispatch)
        alternative.attempt_log = None
        alternative.commit(first)
        while alternative.queue and alternative.queue[0][0] <= alternative.now + EPS:
            _, _, kind, tid = heappop(alternative.queue)
            if kind != "crane_idle":
                alternative.process(kind, tid)
        alternative.release_visible()
        second = Dispatch.candidates(alternative)
        if any(x["task_id"] in ids - {first["task_id"]} for x in second):
            return True
    return False


def classify(options, possible_tasks, dispatch):
    valid = [o for o in options if o["task_id"] in possible_tasks]
    ids = {o["task_id"] for o in valid}
    if len(ids) == 0:
        return "no_g0_valid_candidate"
    if len(ids) == 1:
        return "one_g0_valid_task"
    if compatible_at_point(dispatch, valid, ids):
        return "two_g0_valid_tasks_compatible"
    return "two_g0_valid_tasks_competing_within_generated_options"


class CheckpointDispatch(Dispatch):
    def __init__(self, *args, points):
        super().__init__(*args)
        self.targets = {point["time_s"]: point for point in points}
        self.rounds = {point["time_s"]: [] for point in points}
        self.attempt_log = None

    def candidate(self, task, crane, source, receiver, yield_first):
        option, reason = super().candidate(task, crane, source, receiver, yield_first)
        if self.attempt_log is not None:
            self.attempt_log.append({
                "task_id": task["id"], "crane_id": crane,
                "yield_first": yield_first, "outcome": reason or "accepted",
            })
        return option, reason

    def task_state(self, tid):
        task = self.tasks[tid]
        source = self.holders.get(task["ladle"])
        receiver = ("seat" if task["service"]["kind"] == "cast"
                    else task["service"]["kind"]) + "/" + task["destination"]
        return {
            "task_id": tid, "origin": task["origin"], "destination": task["destination"],
            "required_predecessor": task["predecessor"],
            "predecessor_completed": task["predecessor"] is None or task["predecessor"] in self.completed,
            "earlier_cast_transported": task["previous_cast"] is None or task["previous_cast"] in self.unloaded,
            "release_s": self.released.get(tid), "source_holder": source,
            "source_gate": bool(source and source.rsplit("/", 1)[-1] == task["origin"]),
            "receiver": receiver,
            "receiver_open": (len(self.book.get(receiver, ())) + self.claims.get(receiver, 0)
                              < self.case["capacity"][receiver]),
            "already_committed": tid in self.active, "blocked": task["blocks"],
            "qualified_cranes": [
                cid for cid in task["eligible"] if cid in self.movable
                and self.catalog[cid]["capacity_t"] >= task["mass_upper_t"]
            ],
            "idle_cranes": [cid for cid in task["eligible"] if self.idle(cid)],
        }

    def candidates(self):
        point = self.targets.get(self.now)
        if point is None:
            return super().candidates()
        self.attempt_log = []
        options = super().candidates()
        attempts = self.attempt_log
        self.attempt_log = None
        targets = set(point["necessary_screen_tasks"])
        decision = choose_candidate(self.strategy, options) if options else None
        snapshot = {
            "time_s": self.now,
            "visible_prefix": self.log,
            "prior_decisions": self.decisions,
            "ladle_holders": self.holders,
            "resource_book": dict(self.book),
            "resource_claims": dict(self.claims),
            "cranes": {
                cid: {
                    "state_x_v_a": state_at(self.paths[cid], self.positions[cid], self.now),
                    "known_reservations": self.paths[cid],
                    "idle": self.idle(cid),
                    "stationary_tail_m": self.paths[cid][-1]["x1"] if self.paths[cid] else self.positions[cid],
                } for cid in self.ids
            },
            "tasks": [self.task_state(tid) for tid in sorted(targets)],
            "attempts": attempts,
            "options_checked_for_continuous_safety": [
                {k: (None if value == inf else value) for k, value in option.items()}
                for option in options
            ],
            "chosen": [decision["task_id"], decision["crane_id"]] if decision else None,
            "classification": classify(options, targets, self),
        }
        self.rounds[self.now].append(copy.deepcopy(snapshot))
        return options


def replay(case, settings, row, points, b):
    cfg = settings["settings"]
    families = dict(b["calibration"]["model_selection"])
    if cfg["override_lf1"] == "empirical":
        families = {key: ("empirical" if key.startswith("lf_duration/LF1") else family)
                    for key, family in families.items()}
    quantile = int(cfg["quantile"][1:])
    forecasts = forecast_map(case, b["policy_parameters"], families, quantile,
                             override_lf1=cfg["override_lf1"])
    tape = row["durations_s"]
    original = digest(tape)
    if original != row["duration_tape_sha256"]:
        raise ValueError("Frozen duration tape hash differs from its index.")
    dispatch = CheckpointDispatch(case, settings["profile"], forecasts, tape,
                                  "fcfs", cfg["strict"], points=points)
    replayed = dispatch.run()
    if replayed != row["strategies"]["fcfs"] or digest(tape) != original:
        raise ValueError("Targeted G0 replay changed archived outputs or the duration tape.")
    if audit_motion(replayed, settings, case)["issues"]:
        raise ValueError("Targeted replay failed the unchanged C motion checker.")
    return [
        point | {"rounds": dispatch.rounds[point["time_s"]]}
        for point in points
    ]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--archive", default=ARCHIVE, type=Path)
    p.add_argument("--b-delivery", default=DELIVERY, type=Path)
    p.add_argument("--output", required=True, type=Path)
    args = p.parse_args()
    prefix = (ROOT / "local/stage03_a_q2_a2").resolve()
    target = args.output.resolve()
    if prefix not in target.parents or target.exists():
        p.error("Use a new Git-ignored output directory below local/stage03_a_q2_a2/.")
    verified_archive(args.archive)
    b = load_b(args.b_delivery)
    private, public = [], []
    for w, c, case, settings, row, points in locate(args.archive):
        for item in replay(case, settings, row, points, b):
            label = f"CP{len(private) + 1:02d}"
            private.append({
                "checkpoint": label, "window": w, "condition": c,
                "replicate": row["replicate_id"], "duration_tape_sha256": row["duration_tape_sha256"],
                **item,
            })
            public.append({
                "checkpoint": label, "window": w, "condition": c,
                "necessary_screen_count": len(item["necessary_screen_tasks"]),
                "rounds": [r["classification"] for r in item["rounds"]],
                "options_per_round": [len(r["options_checked_for_continuous_safety"])
                                      for r in item["rounds"]],
                "different_tasks_committed_serially_at_same_time": len({
                    r["chosen"][0] for r in item["rounds"] if r["chosen"] is not None
                }) > 1,
            })
    if len(private) != 6:
        raise ValueError("The frozen archive must reproduce six multi-task necessary screens.")
    output_dir(target)
    save(target / "checkpoint_states.json", private)
    windows = b["window_manifest"]
    save(target / "summary.json", {
        "schema": "mcm-uestc.q2-a2-checkpoints/1",
        "source_manifest_sha256": file_hash(args.archive / "manifest.json"),
        "g0_scheduler_sha256": file_hash(Path(__file__).with_name("q2_scheduler.py"), normalize=True),
        "private_reconstructed_states_sha256": file_hash(target / "checkpoint_states.json"),
        "checkpoints": public, "targeted_replays": len({
            (e["window"], e["condition"], e["replicate"]) for e in private
        }),
        "verified_independent_competition_windows": windows["verified_independent_competition_windows"],
        "historical_event_visibility": windows["historical_event_visibility"],
        "online_comparison_enabled": windows["enabled_for_online_comparison"],
        "field_evidence_note": "The approved window search and C evidence review do not establish "
                               "simultaneous actual source admission, verified qualification, and visibility.",
    })


if __name__ == "__main__":
    main()
