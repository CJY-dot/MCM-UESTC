"""Read-only G0 replay and a bounded parking-envelope diagnostic, separate from dispatch."""

import argparse
from collections import Counter
import copy
import gzip
import json
from pathlib import Path
import sys

from q2_metric_supplement import COUNTS, WINDOWS, verified_archive
from q2_motion import validate_motion
from q2_scheduler import Dispatch
from q2_random import forecast_map
from q2_scenario import ROOT, load_b
from run_q2 import verify_resources

ARCHIVE = ROOT / "local/stage03_a_q2/delivery_parking_fix"
PRIVATE = ROOT / "local/stage03_a_q2_a2"
REPLICATES = (0, 1, 2, 3, 4, 5, 6, 7, 31, 83, 107, 199)
CONDITIONS = tuple(COUNTS)


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


class EnvelopeProbe(Dispatch):
    """Test an expanded envelope but commit only the original G0 options by default."""

    def __init__(self, *args, use_witness=False):
        super().__init__(*args)
        self.tail_point = None
        self.use_witness = use_witness
        self.attempts = Counter()
        self.possible_additions = []

    def clearance(self, actor, x, y, origin):
        if self.tail_point is None:
            return super().clearance(actor, x, y, origin)
        # This hook changes only which neighbours must first clear the envelope.
        ends = (x, y, origin, self.tail_point)
        return super().clearance(actor, min(ends), max(ends), origin)

    def candidate(self, task, crane, source, receiver, yield_first):
        option, reason = super().candidate(task, crane, source, receiver, yield_first)
        self.attempts[f"{'yield' if yield_first else 'direct'}:{reason or 'accepted'}"] += 1
        if option or not yield_first or reason not in {"post_drop_parking_unavailable", "parking_unavailable"}:
            return option, reason
        destination = self.stations[task["destination"]]
        parking = sorted(self.profile["parking_positions_m"],
                         key=lambda point: (abs(point - destination), point))
        for point in parking:
            self.tail_point = point
            try:
                wider, _ = super().candidate(task, crane, source, receiver, True)
            finally:
                self.tail_point = None
            if wider:
                self.possible_additions.append({
                    "time_s": self.now, "task_id": task["id"], "crane": crane,
                    "original_reason": reason, "envelope_endpoint_m": point,
                    "parking_m": wider["parking_position_m"],
                })
                if self.use_witness:
                    return wider, None
                break
        return option, reason


def scan(source):
    verified_archive(ARCHIVE)
    expected = {(window, name, rep) for window in WINDOWS for name in CONDITIONS for rep in REPLICATES}
    seen = set()
    attempts, witnesses = Counter(), []
    for window in WINDOWS:
        case = read(ARCHIVE / f"{window}_case.json")
        for name in CONDITIONS:
            folder = ARCHIVE / window / name
            config = read(folder / "settings.json")
            profile, knobs = config["profile"], config["settings"]
            families = source["calibration"]["model_selection"]
            fc = forecast_map(case, source["policy_parameters"], families,
                              int(knobs["quantile"][1:]), override_lf1=knobs["override_lf1"])
            with gzip.open(folder / "replicates.jsonl.gz", "rt", encoding="utf-8") as f:
                for line in f:
                    item = json.loads(line)
                    replicate = item.get("replicate_id") if isinstance(item, dict) else None
                    if type(replicate) is not int or not 0 <= replicate < COUNTS[name]:
                        raise ValueError(f"Invalid G0 replicate ID in {window}/{name}: {replicate!r}.")
                    if replicate not in REPLICATES:
                        continue
                    key = (window, name, replicate)
                    if key not in expected or key in seen:
                        raise ValueError(f"Unexpected or duplicate parking probe key: {key}.")
                    seen.add(key)
                    probe = EnvelopeProbe(case, profile, fc, item["durations_s"], "fcfs", knobs["strict"])
                    if probe.run() != item["strategies"]["fcfs"]:
                        raise ValueError("Read-only G0 probe changed the archived execution.")
                    attempts.update(probe.attempts)
                    if probe.possible_additions:
                        witnesses.append({"window": window, "condition": name, "replicate_id": replicate,
                                          "additions": probe.possible_additions})
    if seen != expected:
        raise ValueError(f"Missing parking probe keys: {sorted(expected - seen)}.")
    return {"compared": len(seen), "replicate_selection_in_each_condition": REPLICATES,
            "attempts": dict(attempts), "new_witnesses": witnesses}


def synthetic_tail(source):
    """One controlled geometry counterexample, not a production schedule."""
    profile = copy.deepcopy(source["motion_profile"]["scenarios"]["base"])
    initial = profile["initial_state_layouts"][profile["initial_layout"]]
    # Synthetic source and initial state isolate the geometry between two
    # registered parking positions. B's catalogue and official profiles are untouched.
    profile["interface_positions_m"]["BOF_B"] = 232.0
    for row in initial:
        if row["crane_id"] in {"4#450", "5#450"}:
            row["position_m"] = {"4#450": 200.0, "5#450": 264.0}[row["crane_id"]]
    task = {
        "id": "SYN-TAIL-T1", "heat": "SYN-TAIL-H1", "ladle": "SYN-TAIL-L1",
        "origin": "BOF_B", "destination": "LF1", "scope": "ef_crane",
        "scope_status": "confirmed", "kind": "ef", "source_admission": "B",
        "required_in_ef_scope": True, "required_in_process": True,
        "rho_s": 0., "predecessor": None, "previous_bof": None, "previous_cast": None,
        "load_state": "loaded", "eligible": ["3#450"], "mass_upper_t": 450,
        "service": {"kind": "refine", "duration_s": 100., "not_before_s": 0.},
        "plan_target_s": None, "blocks": [],
        "pickup_window": {"hard_earliest_s": None, "hard_latest_s": None},
        "delivery_window": {"hard_earliest_s": None, "hard_latest_s": None},
    }
    case = {"horizon_s": 3600., "tasks": [task],
            "params": {"prep_s": 120., "max_pick_wait_s": 900.},
            "capacity": {"bof/BOF_B": 1, "refine/LF1": 1},
            "caster_preparation_s": 120., "pickup_operation_s": 0., "drop_operation_s": 0.,
            "transfer_operation_s": 0.}
    tape = {task["id"]: 100.}
    g0 = EnvelopeProbe(case, profile, {}, tape, "fcfs", False)
    witness = EnvelopeProbe(case, profile, {}, tape, "fcfs", False, use_witness=True)
    old, new = g0.run(), witness.run()
    if old["metrics"]["completed_ef"] != 0 or new["metrics"]["completed_ef"] != 1:
        raise ValueError("Controlled tail envelope counterexample failed.")
    sys.path.append(str(ROOT / "stages/03_implementation/C"))
    from q2_event_audit import audit_events
    from q2_motion_audit import audit_motion
    cfg = {"profile": profile, "settings": {"strict": False}}
    for result in (old, new):
        verify_resources(case, result)
        start = {c["crane_id"]: c["position_m"] for c in initial}
        tracks = {c: [step for step in result["trajectories"] if step["crane_id"] == c] for c in start}
        validate_motion(profile, tracks, initial_positions=start, horizon_s=case["horizon_s"])
        event_issues = audit_events(result, cfg, case, tape)["issues"]
        motion_issues = audit_motion(result, cfg, case)["issues"]
        if event_issues or motion_issues:
            raise ValueError(f"Controlled plan fails independent checks: {event_issues + motion_issues}")
    return {"scope": "synthetic_tail_geometry_only", "case": case, "profile": profile, "duration_s": tape,
            "g0": old, "wider_envelope_witness": new, "checking": "A and unchanged C checks pass"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    target = args.output.resolve()
    if PRIVATE.resolve() not in target.parents:
        raise ValueError("Place output under local/stage03_a_q2_a2/.")
    source = load_b()
    result = {"archive_probe": scan(source), "synthetic_counterexample": synthetic_tail(source)}
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(result, stream, ensure_ascii=False, allow_nan=False, sort_keys=True, indent=2)
        stream.write("\n")
    print(f"Read-only G0 replays: {result['archive_probe']['compared']}; "
          f"newly generated alternatives: {len(result['archive_probe']['new_witnesses'])}; "
          "synthetic counterexample reproduced.")


if __name__ == "__main__":
    main()
