"""Post-hoc checks and recovery measures for Q3 process-fault replays."""

from collections import Counter, defaultdict
from functools import lru_cache
from itertools import groupby
from math import isclose, isfinite, sqrt
from pathlib import Path
import sys

from run_q2 import verify_resources

AUDIT_DIR = str(Path(__file__).resolve().parents[2] / "stages/03_implementation/C")
if AUDIT_DIR not in sys.path:
    sys.path.append(AUDIT_DIR)
from q2_event_audit import SERVICES, audit_events
from q2_motion_audit import audit_motion, state_at

EPS = 1e-8
FAULT_PHASES = {
    "physical_end": "end_s", "physical_begin": "start_s",
    "notice": "notice_s", "clear": "clear_s",
}


def gate_intervals(faults):
    intervals = defaultdict(list)
    for fault in faults:
        intervals[fault.kind, fault.target].append((fault.start_s, fault.end_s))
    return {key: sorted(values) for key, values in intervals.items()}


def next_open(at, intervals):
    """Return the earliest available time at or after at, on half-open intervals."""
    for start, end in intervals:
        if start <= at < end:
            at = end
    return at


def check_fault_timeline(faults, log, horizon):
    """Validate physical and disclosure clocks separately, within the observed window."""
    expected = {
        (fault.fault_id, phase): (getattr(fault, field), fault.kind, fault.target)
        for fault in faults for phase, field in FAULT_PHASES.items()
        if getattr(fault, field) <= horizon
    }
    priority = {phase: rank for rank, phase in enumerate(FAULT_PHASES)}
    order = sorted(expected, key=lambda key: (expected[key][0], priority[key[1]], key[0]))
    seen = []
    previous = -1.0
    for entry in log:
        key = (entry["fault_id"], entry["phase"])
        at = entry["at_s"]
        record = expected.get(key)
        if (record is None or not isfinite(at) or at < previous - EPS
                or not isclose(at, record[0], rel_tol=0, abs_tol=EPS)
                or (entry["kind"], entry["target"]) != record[1:]):
            raise ValueError(f"Invalid Q3 fault timeline entry: {key!r}")
        seen.append(key)
        previous = at
    if seen != order:
        raise ValueError("Q3 fault timeline has missing, duplicate or out-of-order phases.")


def replay_snapshot(snapshot, at, case, result, tracks, known, announced, after_boundary, locks):
    if (not isclose(snapshot["now_s"], at, rel_tol=0, abs_tol=EPS)
            or {key: tuple(value) for key, value in snapshot["known_open"].items()} != known
            or snapshot["known_fault_history"] is not announced):
        raise ValueError("Q3 snapshot exposes an incorrect fault information set.")
    events = result["events"]
    decisions = result["decisions"]
    event_count, commitment_count = snapshot["event_count"], snapshot["commitment_count"]
    if (type(event_count) is not int or type(commitment_count) is not int
            or not 0 <= event_count <= len(events) or not 0 <= commitment_count <= len(decisions)):
        raise ValueError("Q3 snapshot contains an invalid prefix length.")
    if (any(row["time_s"] > at + EPS for row in events[:event_count])
            or any(row["time_s"] < at - EPS for row in events[event_count:])
            or any(row["now_s"] > at + EPS for row in decisions[:commitment_count])
            or any(row["now_s"] < at - EPS for row in decisions[commitment_count:])):
        raise ValueError("Q3 snapshot is not a chronological prefix.")
    event_prefix = events[:event_count]
    holders = {event["ladle_id"]: event["holder_after"] for event in event_prefix if event.get("holder_after")}
    by_type = defaultdict(set)
    for event in event_prefix:
        by_type[event["event_type"]].add(event["task_id"])
    completed = set().union(*(by_type[ends] for _, ends in SERVICES.values()))
    committed = {row["chosen_task_id"] for row in decisions[:commitment_count]}
    tasks = {task["id"]: task for task in case["tasks"]}
    actual = {task["task_id"]: task for task in result["tasks"]}
    active = committed - by_type["drop_complete"]
    if (holders != snapshot["holders"] or completed != set(snapshot["completed"])
            or by_type["physical_release"] != set(snapshot["released"])
            or active != set(snapshot["active"])):
        raise ValueError("Q3 snapshot differs from the handoff, service, or commitment prefix.")
    expected_operations = {tid: {key: actual[tid][key] for key in
                                ("crane_id", "source", "receiver", "lift_s", "drop_s", "parking_end_s")}
                           for tid in active}
    claims = Counter(actual[tid]["receiver"] for tid in committed - by_type["drop_start"])
    claims.update(f"return/{tasks[tid]['destination']}" for tid in by_type["supply_start"] - by_type["supply_end"])
    visible_claims = snapshot["claims"]
    if (snapshot.get("locked_operations") != expected_operations
            or any(type(n) is not int or n < 0 for n in visible_claims.values())
            or {key: n for key, n in visible_claims.items() if n} != claims):
        raise ValueError("Q3 snapshot invents or removes a committed operation or occupancy claim.")
    started = {event["task_id"]: event["time_s"] for event in event_prefix
               if event["event_type"] in {pair[0] for pair in SERVICES.values()}
               and event["task_id"] not in completed}
    progress = dict.fromkeys(started, "running")
    for tid in by_type["prepare_complete"] - by_type["supply_start"]:
        if after_boundary or tasks[tid]["service"]["not_before_s"] < at - EPS:
            if tasks[tid]["service"]["not_before_s"] <= at + EPS:
                progress[tid] = "cast_wait"
    if snapshot["service_started_s"] != started or snapshot["stage_progress"] != progress:
        raise ValueError("Q3 snapshot misstates service progress.")
    event_ids = {row["event_id"] for row in event_prefix}
    occupied = [row | {"end_s": None, "end_event_id": None, "retained_at_horizon": True}
                for row in result["occupancy"] if row["start_event_id"] in event_ids
                and row["end_event_id"] not in event_ids]
    if sorted(occupied, key=lambda row: row["start_event_id"]) != sorted(
            snapshot["occupancy"], key=lambda row: row["start_event_id"]):
        raise ValueError("Q3 snapshot loses or invents physical resource occupancy.")
    locked = snapshot.get("locked_tracks")
    if not isinstance(locked, dict) or set(snapshot["cranes"]) != tracks.keys() or set(locked) != tracks.keys():
        raise ValueError("Q3 snapshot omits an occupied crane.")
    expected_lengths = locks[commitment_count - 1] if commitment_count else dict.fromkeys(tracks, 0)
    if {cid: len(rows) for cid, rows in locked.items()} != expected_lengths:
        raise ValueError("Q3 snapshot locks paths outside its commitment prefix.")
    for cid, record in snapshot["cranes"].items():
        track = tracks[cid]
        segment = next((row for row in track if row["t0_s"] <= at < row["t1_s"]), track[-1])
        x, v = state_at(segment, at)
        held = next((ladle for ladle, owner in holders.items() if owner == cid), None)
        past = locked[cid]
        stop = past[-1]["t1_s"] if past else None
        current = next((row for row in past if row["t0_s"] <= at < row["t1_s"]), {})
        if (not isclose(record["x"], x, rel_tol=0, abs_tol=1e-7)
                or not isclose(record["v"], v, rel_tol=0, abs_tol=1e-7)
                or record["held_ladle_id"] != held or record["track_presence"] is not True):
            raise ValueError(f"Q3 snapshot invents motion or loses the held ladle: {cid!r}")
        if (past != track[:len(past)] or snapshot["locked_until_s"][cid] != stop
                or not isclose(record["a"], current.get("a", 0.), rel_tol=0, abs_tol=EPS)
                or record["gear"] != current.get("gear") or record["phase"] != current.get("mode")
                or record["task_id"] != current.get("task_id")
                or record["load_state"] != current.get("load_state", "no_load")):
            raise ValueError(f"Q3 snapshot misstates the locked path or crane phase: {cid!r}")
    for operation in expected_operations.values():
        if (snapshot["locked_until_s"][operation["crane_id"]] or 0) < operation["parking_end_s"] - EPS:
            raise ValueError("Q3 snapshot omits a committed crane's parking suffix.")


def check_committed_paths(result, tracks, locks):
    """Tie each locked segment to an accepted commitment rather than a future path."""
    decisions = result["decisions"]
    if len(locks) != len(decisions):
        raise ValueError("Q3 trajectory lock records do not match the commitments.")
    previous = dict.fromkeys(tracks, 0)
    for decision, lengths in zip(decisions, locks, strict=True):
        at, actor = decision["now_s"], decision["chosen_crane_id"]
        chosen = next(row for row in decision["candidates"]
                      if (row["task_id"], row["crane_id"]) == (decision["chosen_task_id"], actor))
        if (set(lengths) != tracks.keys()
                or any(type(n) is not int or not previous[cid] <= n <= len(tracks[cid])
                       for cid, n in lengths.items())):
            raise ValueError("Invalid Q3 lock lengths for a commitment.")
        for cid, track in tracks.items():
            added = track[previous[cid]:lengths[cid]]
            if not added:
                if cid == actor and abs(chosen["parking_end_s"] - at) > EPS:
                    raise ValueError("Q3 commitment is missing the actor's parking segment.")
                continue
            # Q2 may materialize a stationary connector from the previous
            # reservation to this commitment's first newly scheduled move.
            start = added[0]
            if start["mode"] == "idle" and start["t0_s"] < at - EPS:
                if start["t1_s"] < at - EPS or len(added) == 1:
                    raise ValueError("Q3 commitment has a misplaced idle connector.")
                added = added[1:]
            if (added[0]["t0_s"] < at - EPS
                    or (cid == actor and abs(added[-1]["t1_s"] - chosen["parking_end_s"]) > EPS)
                    or (cid != actor and (added[-1]["t1_s"] > chosen["pickup_s"] + EPS
                          or any(seg["mode"] != "yield" or seg["load_state"] != "no_load" for seg in added)))):
                raise ValueError("Q3 locked path is inconsistent with its accepted commitment.")
        previous = lengths
    for cid, track in tracks.items():
        tail = track[previous[cid]:]
        if len(tail) > 1 or any(seg["mode"] not in {"idle", "parked"} for seg in tail):
            raise ValueError("Q3 trajectory contains unassigned motion after its last commitment.")


def check_snapshots(case, result, log, locks):
    """Independently replay the prefix and forbid process faults from editing locked moves."""
    tracks = defaultdict(list)
    for segment in result["trajectories"]:
        tracks[segment["crane_id"]].append(segment)
    check_committed_paths(result, tracks, locks)
    known = {}
    announced = False
    batches = 0
    for at, simultaneous in groupby(log, key=lambda row: row["at_s"]):
        entries = list(simultaneous)
        first = entries[0]
        before, after = first["before"], first["after"]
        if (any(entry["before"] != before or entry["after"] != after for entry in entries)
                or before["commitment_count"] != after["commitment_count"]
                or before["locked_until_s"] != after["locked_until_s"]
                or before["locked_tracks"] != after["locked_tracks"]
                or before["event_count"] > after["event_count"]):
            raise ValueError("Q3 fault batch changes an already locked motion or physical prefix.")
        replay_snapshot(before, at, case, result, tracks, known, announced, False, locks)
        for entry in entries:
            if entry["phase"] == "notice":
                known[entry["fault_id"]] = entry["kind"], entry["target"]
                announced = True
            elif entry["phase"] == "clear":
                known.pop(entry["fault_id"], None)
        replay_snapshot(after, at, case, result, tracks, known, announced, True, locks)
        batches += 1
    return batches


def replay_case(case, result, intervals):
    """Expose only independently reconstructed opening bounds to the Q2 event auditor."""
    by_task = defaultdict(dict)
    for event in result["events"]:
        by_task[event["task_id"]][event["event_type"]] = event["time_s"]
    adjusted = []
    for task in case["tasks"]:
        tid = task["id"]
        if task["predecessor"] is None and task["rho_s"] is not None:
            task = task | {"rho_s": next_open(max(0., task["rho_s"]),
                                              intervals.get(("root_delay", tid), ()))}
        service = task["service"]
        if service:
            gates = intervals.get(("service_gate", task["destination"]), ())
            start_name = SERVICES[service["kind"]][0]
            start = by_task[tid].get(start_name)
            if start is not None and next_open(start, gates) != start:
                raise ValueError(f"Q3 service started inside a physical gate: {tid!r}")
            drop = by_task[tid].get("drop_complete")
            if drop is not None and gates and service["kind"] != "cast":
                earliest_start = next_open(max(drop, service["not_before_s"]), gates)
                task = task | {"service": service | {"not_before_s": earliest_start}}
        adjusted.append(task)
    return case | {"tasks": adjusted}


def chosen_decision_view(result):
    """Pass all chosen commitments to the C audit without substituting Q2's FCFS ranking."""
    selected = []
    for decision in result["decisions"]:
        at = decision["now_s"]
        chosen = decision["chosen_task_id"], decision["chosen_crane_id"]
        options = decision["candidates"]
        keys = [(option["task_id"], option["crane_id"]) for option in options]
        if len(set(keys)) != len(keys) or chosen not in keys:
            raise ValueError(f"Q3 decision has duplicate options or an unlisted commitment: {at}")
        selected.append(decision | {"candidates": [options[keys.index(chosen)]]})
    return result | {"decisions": selected}


def plan_changes(plan, result):
    committed = {row["chosen_task_id"]: row for row in result["decisions"]}
    rows = {row["task_id"]: row for row in result["tasks"]}
    common = plan.keys() & committed.keys()
    shifted = []
    for tid in sorted(common):
        reference, decision, realized = plan[tid], committed[tid], rows[tid]
        pickup_shift = realized["pickup_start_s"] - reference["pickup_s"]
        drop_shift = realized["drop_complete_s"] - reference["drop_s"]
        commitment_shift = decision["now_s"] - reference["time_s"]
        reassigned = decision["chosen_crane_id"] != reference["crane_id"]
        if reassigned or any(abs(value) > EPS for value in (pickup_shift, drop_shift, commitment_shift)):
            shifted.append({"task_id": tid, "reassigned": reassigned,
                            "pickup_shift_s": pickup_shift, "drop_shift_s": drop_shift,
                            "commitment_shift_s": commitment_shift})
    missed = sorted(plan.keys() - committed.keys())
    added = sorted(committed.keys() - plan.keys())
    earlier = {tid: index for index, tid in enumerate(committed)}
    original_order = sorted(common, key=lambda tid: (plan[tid]["time_s"], tid))
    reversals = sum(plan[left]["time_s"] < plan[right]["time_s"] - EPS and earlier[left] > earlier[right]
                    for index, left in enumerate(original_order) for right in original_order[index + 1:])
    return {
        "count": len(shifted) + len(missed) + len(added),
        "abs_pickup_shift_s": sum(abs(row["pickup_shift_s"]) for row in shifted),
        "abs_drop_shift_s": sum(abs(row["drop_shift_s"]) for row in shifted),
        "unobserved_reference_actions": len(missed),
        "added_actions": len(added),
        "reassignment_count": sum(row["reassigned"] for row in shifted),
        "reference_order_inversions": reversals,
        "shifted": shifted, "missed_task_ids": missed, "added_task_ids": added,
    }


def admitted_tasks(case, profile):
    paths = {tuple(path) for path in profile["authorized_ef_legs"]}
    catalog = {row["crane_id"]: row["capacity_t"] for row in profile["crane_catalog"]}
    movable = {row["crane_id"] for row in profile["initial_state_layouts"][profile["initial_layout"]]
               if row["dispatch_allowed"]}
    return {task["id"]: task for task in case["tasks"]
            if task["kind"] == "ef" and task["required_in_ef_scope"] is True and not task["blocks"]
            and (task["origin"], task["destination"]) in paths and task["mass_upper_t"] is not None
            and any(cid in movable and task["mass_upper_t"] <= catalog[cid] for cid in task["eligible"])}


def recovery_measure(result, faults, log, affected, admitted):
    """Measure the first observed time satisfying the preregistered sufficient predicate."""
    horizon = result["horizon_s"]
    if not faults:
        return {"at_s": None, "elapsed_s": None, "censor_lower_s": None,
                "affected_required_n": 0, "unresolved_n": 0, "unconfirmed_faults_n": 0}, set()
    onset = min(fault.start_s for fault in faults)
    observed_due = {row["task_id"] for row in result["tasks"]
                    if row.get("service_end_s") is not None and row["service_end_s"] <= onset + EPS}
    required = (admitted.keys() & affected) - observed_due
    commitments = {row["chosen_task_id"]: row["now_s"] for row in result["decisions"]}
    supply_starts = {row["task_id"]: row["time_s"] for row in result["events"]
                     if row["event_type"] == "supply_start"}
    cleared = {row["fault_id"]: row["at_s"] for row in log if row["phase"] == "clear"}
    waiting = {tid for tid in required if tid not in commitments or
               (admitted[tid]["service"]["kind"] == "cast" and tid not in supply_starts)}
    unconfirmed = len(faults) - len(cleared)
    recovered_at = None
    if not waiting and not unconfirmed:
        recovered_at = max(onset, *cleared.values(), *(commitments[tid] for tid in required),
                           *(supply_starts[tid] for tid in required if tid in supply_starts))
    announced = min((row["at_s"] for row in log if row["phase"] == "notice"), default=None)
    first_commit = min((at for tid, at in commitments.items()
                        if tid in required and announced is not None and at >= announced - EPS), default=None)
    return {
        "at_s": recovered_at,
        "elapsed_s": recovered_at - onset if recovered_at is not None else None,
        "censor_lower_s": max(0., horizon - onset) if recovered_at is None else None,
        "affected_required_n": len(required), "unresolved_n": len(waiting),
        "unconfirmed_faults_n": unconfirmed,
        "first_affected_commit_after_notice_s": first_commit,
        "first_affected_commit_lag_s": first_commit - announced if first_commit is not None else None,
    }, required


def optimistic_motion(distance, motion):
    """Rest-to-rest lower bound after relaxing local zones, traffic, and empty approach."""
    cap = max(motion["gear_speed_caps_m_s"].values())
    reciprocal = 1 / motion["acceleration_m_s2"] + 1 / motion["deceleration_m_s2"]
    if distance <= cap * cap * reciprocal / 2:
        return sqrt(2 * distance * reciprocal)
    return distance / cap + cap * reciprocal / 2


def necessary_time_certificates(case, profile, tape, intervals, admitted, required):
    stations = profile["station_positions_m"] | profile["interface_positions_m"]
    motion = profile["motion"]["mobile_450t"]
    prep = case["params"]["prep_s"]

    @lru_cache(maxsize=None)
    def earliest(tid):
        if tid not in admitted:
            return None
        task = admitted[tid]
        predecessor = task["predecessor"]
        if predecessor is None:
            if task["rho_s"] is None:
                return None
            ready = next_open(max(0., task["rho_s"]), intervals.get(("root_delay", tid), ()))
        else:
            previous = earliest(predecessor)
            if previous is None or previous[2] is None:
                return None
            transfer = case["transfer_operation_s"] if admitted[predecessor]["service"]["kind"] == "cast" else 0.
            ready = previous[2] + transfer + prep
        pickup_bound = task["pickup_window"]["hard_earliest_s"]
        pickup = max(ready, pickup_bound) if pickup_bound is not None else ready
        distance = abs(stations[task["origin"]] - stations[task["destination"]])
        transport = case["pickup_operation_s"] + optimistic_motion(distance, motion[task["load_state"]])
        drop = pickup + transport + case["drop_operation_s"]
        drop_bound = task["delivery_window"]["hard_earliest_s"]
        if drop_bound is not None:
            drop = max(drop, drop_bound)
        service, duration = task["service"], tape.get(tid)
        finish = None
        if service is not None and duration is not None and isfinite(duration) and duration > 0:
            caster_prep = case["caster_preparation_s"] if service["kind"] == "cast" else 0.
            start = max(drop + caster_prep, service["not_before_s"])
            start = next_open(start, intervals.get(("service_gate", task["destination"]), ()))
            finish = start + duration
        return pickup, drop, finish

    certificates = []
    for tid in sorted(required):
        bounds = earliest(tid)
        if bounds is None:
            continue
        pickup, drop, _ = bounds
        task = admitted[tid]
        checks = [("hard_pickup", task["pickup_window"]["hard_latest_s"], pickup),
                  ("hard_delivery", task["delivery_window"]["hard_latest_s"], drop),
                  ("plan_delivery", task["plan_target_s"], drop)]
        for limit, deadline, lower in checks:
            if deadline is not None and deadline <= case["horizon_s"] + EPS and lower > deadline + EPS:
                certificates.append({"task_id": tid, "deadline_type": limit, "deadline_s": deadline,
                                     "necessary_time_lower_s": lower, "shortfall_lower_s": lower - deadline,
                                     "basis": "conditional_realized_tape_optimistic_precedence_and_loaded_motion"})
    return certificates


def classify_case(faults, result, required, certificates, changes, recovery):
    if not faults:
        return "no_fault_replay"
    if any(row["deadline_type"].startswith("hard_") for row in certificates):
        return "physically_infeasible"
    deadlines = {row["task_id"]: row["plan_target_s"] for row in result["tasks"]
                 if row["required_in_ef_scope"] and row["plan_target_s"] is not None
                 and row["plan_target_s"] <= result["horizon_s"]}
    actual = {row["task_id"]: row["drop_complete_s"] for row in result["tasks"]}
    all_delivered = all(actual[tid] is not None for tid in required)
    witnessed = all_delivered and recovery["at_s"] is not None
    if (witnessed and deadlines and
            all(actual[tid] is not None and actual[tid] <= due + EPS for tid, due in deadlines.items())):
        return "strict_plan_feasible"
    if witnessed and not deadlines and changes["count"] == 0:
        return "strict_plan_feasible"
    if (witnessed and deadlines and all(actual[tid] is not None for tid in deadlines)
            and any(row["deadline_type"] == "plan_delivery" for row in certificates)):
        return "necessary_delay_with_witness"
    return "search_undetermined"


def audit_dispatch(case, profile, tape, faults, plan, result, fault_log, affected, locks):
    """Reject a hard replay violation and summarize conditional evidence at the cutoff."""
    intervals = gate_intervals(faults)
    check_fault_timeline(faults, fault_log, case["horizon_s"])
    observed_case = replay_case(case, result, intervals)
    settings = {"profile": profile, "settings": {"strict": result["witness_mode"] == "strict_target_conditional"}}
    verify_resources(observed_case, result)
    event = audit_events(chosen_decision_view(result), settings, observed_case, tape)
    motion = audit_motion(result, settings, observed_case)
    issues = Counter(issue["code"] for issue in event["issues"] + motion["issues"])
    if issues or not motion["full_track_coverage"]:
        raise ValueError(f"Q3 hard replay checks failed: {dict(issues)!r}")
    batches = check_snapshots(case, result, fault_log, locks)
    changes = plan_changes(plan, result)
    admitted = admitted_tasks(case, profile)
    recovery, required = recovery_measure(result, faults, fault_log, set(affected), admitted)
    certificates = necessary_time_certificates(case, profile, tape, intervals, admitted, required)
    classification = classify_case(faults, result, required, certificates, changes, recovery)
    return {"changes": changes, "recovery": recovery, "classification": classification,
            "certificates": certificates, "audit": {"issues": [], "full_track_coverage": True,
             "min_gap_m": motion["min_gap"], "min_margin_m": motion["min_margin"],
             "segment_count": motion["segment_count"],
             "checked_service_durations": event["service_duration_checks"],
             "checked_commitments": len(result["decisions"]), "checked_fault_batches": batches}}
