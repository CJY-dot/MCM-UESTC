"""Audit revised commitments independently of the Q3 event-loop interlocks."""

from collections import Counter, defaultdict
from itertools import groupby
from math import isclose

from q3_audit import (admitted_tasks, check_fault_timeline, classify_case, gate_intervals,
                      necessary_time_certificates, plan_changes, recovery_measure, replay_case)
from q2_event_audit import (TRANSPORT, audit_transport_trajectory, check_occupancy,
                            inspect_event_ledger, validate_task)
from q2_motion_audit import audit_motion, state_at
from run_q2 import verify_resources


TOL = 1e-7
PHASE_TIMES = dict(zip(TRANSPORT, ("pickup_s", "lift_s", "arrival_s", "drop_start_s", "drop_s")))


def close(x, y):
    return isclose(x, y, abs_tol=TOL, rel_tol=0)


def in_interval(at, pairs):
    return any(begin <= at < end for begin, end in pairs)


def holder_at(events, ladle, at):
    return next((event["holder_after"] for event in reversed(events)
                 if event["ladle_id"] == ladle and event.get("holder_after")
                 and event["time_s"] <= at), None)


def track_state(track, at):
    segment = next(row for row in track if row["t0_s"] - TOL <= at <= row["t1_s"] + TOL)
    return state_at(segment, at)


def executed_prefix(track, at):
    prefix = []
    for row in track:
        if row["t0_s"] >= at:
            break
        if row["t1_s"] <= at:
            prefix.append(row)
        else:
            x, v = state_at(row, at)
            prefix.append(row | {"t1_s": at, "x1": x, "v1": v})
    return prefix


def audit_interlocks(case, profile, result, faults, incident_log):
    """Reconstruct old-prefix binding, the commanded stop and authorized restart."""
    tracks, phased = defaultdict(list), defaultdict(list)
    for seg in result["trajectories"]:
        tracks[seg["crane_id"]].append(seg)
    tasks = {row["id"]: row for row in case["tasks"]}
    fault_by_id = {fault.fault_id: fault for fault in faults}
    seat_faults = [fault for fault in faults if fault.kind == "seat_gate"]
    events = result["events"]
    latest = {row["task_id"]: row for row in incident_log}
    for event in events:
        if event["event_type"] != "drop_start":
            continue
        tid = event["task_id"]
        for gate in seat_faults:
            if tasks[tid]["service"]["kind"] == "cast" and gate.target == "seat/" + tasks[tid]["destination"]:
                if in_interval(event["time_s"], ((gate.start_s, gate.end_s), (gate.notice_s, gate.clear_s))):
                    raise ValueError("Reception starts inside a physical or announced seat closure.")
    accepted_special = {}
    for interruption in incident_log:
        cid, tid, at = (interruption[key] for key in ("crane", "task_id", "at_s"))
        task, track = tasks[tid], tracks[cid]
        prefix = executed_prefix(track, at)
        if prefix != interruption["executed_prefix"]:
            raise ValueError("Previously executed crane trajectory changed.")
        for neighbour, old in interruption["other_locked_tracks"].items():
            if tracks[neighbour][:len(old)] != old:
                raise ValueError("A retained neighbouring trajectory changed.")
        x, v = track_state(track, at)
        stop, stop_x = interruption["stop_s"], interruption["stop_x_m"]
        if not close(x, interruption["x_m"]) or not close(v, interruption["v_m_s"]):
            raise ValueError("Interrupted cut did not inherit position or velocity.")
        resume = interruption["resume_s"]
        until = case["horizon_s"] if resume is None else resume
        load = interruption["load"]
        actor = interruption["kind"]
        if actor == "crane_outage":
            fault = fault_by_id[interruption["cause"]]
            if fault.target != cid or not close(fault.start_s, at) or resume is not None and resume < fault.clear_s:
                raise ValueError("Crane fault did not follow its authorization clock.")
            reaction = fault.reaction_s if abs(v) > 1e-8 else 0.
            brake = profile["motion"]["mobile_450t"][load]["deceleration_m_s2"]
            expected_stop = at + reaction + abs(v) / brake
            expected_x = x + reaction * v + v * abs(v) / (2 * brake)
            if not close(stop, expected_stop) or not close(stop_x, expected_x) or not close(
                interruption["reaction_s"], reaction
            ):
                raise ValueError("Observed stop does not match the independent braking bound.")
            if reaction:
                x1, v1 = track_state(track, at + reaction)
                if not close(x1, x + reaction * v) or not close(v1, v):
                    raise ValueError("Reaction state is inconsistent with the declared stop.")
            if interruption["require_clearance"] != [fault.fault_id]:
                raise ValueError("Crane interlock lost its required clearance.")
        else:
            cause = interruption["cause"]
            initial = {g.fault_id for g in seat_faults if g.target == cause
                       and in_interval(at, ((g.start_s, g.end_s), (g.notice_s, g.clear_s)))}
            overlapped = {g.fault_id for g in seat_faults if g.target == cause and at < g.start_s <= until}
            expected = initial | overlapped
            if (not initial or set(interruption["require_clearance"]) != expected or resume is not None
                    and any(fault_by_id[key].clear_s > resume for key in expected)):
                raise ValueError("An interrupted drop lacks a required seat clearance.")
        actual_stop = track_state(track, stop)
        if not close(actual_stop[0], stop_x) or not close(actual_stop[1], 0.):
            raise ValueError("Fault car did not reach the declared stationary state.")
        own = cid if load != "no_load" else interruption["original"]["source"]
        if interruption["holder"] != own or holder_at(events, task["ladle"], at) != own:
            raise ValueError("Interrupted action lost the original holder.")
        if any(e["task_id"] == tid and e["time_s"] >= at and e["event_type"] in interruption["withdrawn"]
               and (resume is None or e["time_s"] < resume) for e in events):
            raise ValueError("A withdrawn transport event was executed before reauthorization.")
        if any(at - TOL < d["now_s"] < until - TOL and d["chosen_crane_id"] == cid for d in result["decisions"]):
            raise ValueError("An unavailable crane received a new commitment.")
        if resume is not None:
            if any(at + TOL < d["now_s"] < interruption["ready_for_new_task_s"] - TOL
                   and d["chosen_crane_id"] == cid for d in result["decisions"]):
                raise ValueError("Crane was redispatched before the resumed parking suffix completed.")
            if latest[tid] is interruption:
                revised = interruption["revised"]
                for phase in interruption["withdrawn"]:
                    actual = [e["time_s"] for e in events if e["task_id"] == tid and e["event_type"] == phase]
                    if len(actual) != 1 or not close(actual[0], revised[PHASE_TIMES[phase]]):
                        raise ValueError("An amended action executed its obsolete appointment.")
        for index, row in enumerate(track):
            if row["t0_s"] >= at - TOL and row["t1_s"] <= until + TOL and row["t0_s"] < until - TOL:
                if row["task_id"] != tid or row["load_state"] != load or (
                    row["ladle_id"] != (task["ladle"] if load != "no_load" else None)
                ):
                    raise ValueError("Fault segment violates interrupted load identity.")
                midpoint = (row["t0_s"] + row["t1_s"]) / 2
                if holder_at(events, task["ladle"], midpoint) != own:
                    raise ValueError("Ladle ownership changed during a locked fault segment.")
                if row["t0_s"] >= stop - TOL:
                    if (not close(row["x0"], stop_x) or not close(row["x1"], stop_x)
                            or any(not close(row[k], 0.) for k in ("v0", "v1", "a"))):
                        raise ValueError("The fault car moved during stationary hold.")
                    if actor == "crane_outage":
                        accepted_special[cid, index] = {"hold", "loaded" if load != "no_load" else "empty"}
                elif actor == "crane_outage":
                    phase = row.get("fault_phase")
                    if phase not in {"reaction", "brake"}:
                        raise ValueError("Undeclared segment during emergency braking.")
                    expected_a = 0. if phase == "reaction" else -brake if v > 0 else brake
                    if not close(row["a"], expected_a):
                        raise ValueError("Unexpected acceleration during reaction or braking.")
                    if phase == "brake":
                        accepted_special[cid, index] = {"brake"}
                phased[tid].append(row)
        if until > stop + TOL and not any(close(s["t0_s"], stop) and close(s["t1_s"], until)
                                          for s in phased[tid]):
            raise ValueError("No explicit full-duration stationary occupancy after the cut.")
    return accepted_special


def check_boundary_snapshots(case, result, faults, fault_log):
    check_fault_timeline(faults, fault_log, result["horizon_s"])
    known = {}
    events = result["events"]
    tasks = {row["id"]: row for row in case["tasks"]}
    tracks = defaultdict(list)
    for row in result["trajectories"]:
        tracks[row["crane_id"]].append(row)
    for at, rows in groupby(fault_log, key=lambda row: row["at_s"]):
        entries = list(rows)
        before, after = entries[0]["before"], entries[0]["after"]
        for snapshot in (before, after):
            if snapshot is after:
                for entry in entries:
                    if entry["phase"] == "notice":
                        known[entry["fault_id"]] = (entry["kind"], entry["target"])
                    if entry["phase"] == "clear":
                        known.pop(entry["fault_id"], None)
            if {key: tuple(value) for key, value in snapshot["known_open"].items()} != known:
                raise ValueError("Fault snapshot exposes a future announcement or omits a known one.")
            prefix = events[:snapshot["event_count"]]
            if (len(prefix) != snapshot["event_count"] or any(e["time_s"] > at + TOL for e in prefix)
                    or any(e["time_s"] < at - TOL for e in events[snapshot["event_count"]:])):
                raise ValueError("Fault snapshot is not an executed event prefix.")
            event_ids = {event["event_id"] for event in prefix}
            holders = {e["ladle_id"]: e["holder_after"] for e in prefix if e.get("holder_after")}
            holds = [row["start_event_id"] for row in result["occupancy"] if row["start_event_id"] in event_ids
                     and row["end_event_id"] not in event_ids]
            if holders != snapshot["holders"] or sorted(holds) != sorted(
                row["start_event_id"] for row in snapshot["occupancy"]
            ):
                raise ValueError("Fault snapshot changed executed occupation or ladle ownership.")
            commitments = result["decisions"][:snapshot["commitment_count"]]
            if (len(commitments) != snapshot["commitment_count"] or any(
                    decision["now_s"] > at + TOL for decision in commitments)):
                raise ValueError("Fault snapshot is not a valid commitment prefix.")
            claims = Counter()
            for decision in commitments:
                tid = decision["chosen_task_id"]
                if f"{tid}/drop_start" not in event_ids:
                    task = tasks[tid]
                    kind = task["service"]["kind"]
                    claims[f"{'seat' if kind == 'cast' else kind}/{task['destination']}"] += 1
            for event in prefix:
                if event["event_type"] == "supply_start" and f"{event['task_id']}/supply_end" not in event_ids:
                    station = event["holder_after"].rsplit("/", 1)[-1]
                    claims[f"return/{station}"] += 1
            if any(type(n) is not int or n < 0 for n in snapshot["claims"].values()) or +claims != Counter(
                {key: n for key, n in snapshot["claims"].items() if n}
            ):
                raise ValueError("Fault snapshot invalidated or invented a receiver capacity claim.")
            for crane, state in snapshot["cranes"].items():
                x, v = track_state(tracks[crane], at)
                if not close(x, state["x"]) or not close(v, state["v"]) or not state["track_presence"]:
                    raise ValueError("Fault snapshot omits or moves a crane on its rail.")


def audit_physical(case, profile, tape, faults, result, fault_log, interruptions):
    special = audit_interlocks(case, profile, result, faults, interruptions)
    check_boundary_snapshots(case, result, faults, fault_log)
    intervals = gate_intervals(faults)
    observed = replay_case(case, result, intervals)
    tasks = {t["id"]: t for t in observed["tasks"]}
    verify_resources(observed, result)
    errors = []

    def fail(code, **details):
        errors.append((code, details))

    by_task, holds = inspect_event_ledger(result, tasks, case["horizon_s"], fail)
    check_occupancy(result["occupancy"], holds, case["capacity"], fail)
    if errors:
        raise ValueError(f"Revision event/occupancy audit failed: {errors[:3]}")
    ongoing = {row["task_id"]: row for row in interruptions if row["resume_s"] is None}
    settings = {"profile": profile, "settings": {"strict": False}}
    timings = {row["task_id"]: validate_task(tasks[row["task_id"]], row, by_task[row["task_id"]],
                                            by_task, tasks, observed, profile, settings["settings"], tape, fail)
               for row in result["tasks"]}
    errors = [(code, where) for code, where in errors
              if not (code == "transport_event_order_or_incomplete" and where["task_id"] in ongoing)]
    if errors:
        raise ValueError(f"Revision transport/campaign audit failed: {errors[:3]}")
    for tid, row in ongoing.items():
        present = [name for name in TRANSPORT if name in by_task[tid]]
        expected = (list(TRANSPORT[:3]) if row["kind"] == "seat_gate" else list(TRANSPORT[:2])
                    if row["load"] != "no_load" else [])
        if present != expected:
            raise ValueError("Censored transport has a skipped, invented, or reordered phase.")
    audit_transport_trajectory(result | {"trajectories": [seg for seg in result["trajectories"]
                               if not (seg.get("task_id") in ongoing
                               and by_task[seg["task_id"]].get("pickup_start") is None)]},
                               tasks, case, profile, timings, fail)
    if errors:
        raise ValueError(f"Revision motion/ownership connection failed: {errors[:3]}")
    # The Q2 independent geometry checker requires ordinary holds at their
    # service stations. Only independently reconstructed fault stops receive
    # a narrowly scoped exception to those waypoint/phase rules.
    local_index = defaultdict(int)
    normalized = []
    allowed_codes = {}
    for seg in result["trajectories"]:
        cid = seg["crane_id"]
        key = cid, local_index[cid]
        local_index[cid] += 1
        if "hold" in special.get(key, ()):
            if "empty" in special[key]:
                seg = seg | {"mode": "idle", "task_id": None}
                allowed_codes[key] = {"idle_outside_waypoints", "station_idle_reservation_absent"}
            else:
                seg = seg | {"mode": "wait_drop"}
                allowed_codes[key] = {"handling_station_position", "segment_outside_task_phase"}
        elif "brake" in special.get(key, ()):
            allowed_codes[key] = {"task_stop_away_from_service"}
        normalized.append(seg)
    shadow_rows = []
    for row in result["tasks"]:
        tid = row["task_id"]
        if tid in ongoing:
            pause = ongoing[tid]
            row = row | {"crane_id": pause["crane"], "reserved_at_s": pause["original"]["reserved_at_s"],
                         "pickup_s": case["horizon_s"], "arrival_s": case["horizon_s"],
                         "drop_start_s": case["horizon_s"]}
            row.update({key: by_task[tid][phase]["time_s"] for phase, key in PHASE_TIMES.items()
                        if phase in by_task[tid]})
        shadow_rows.append(row)
    motion = audit_motion(result | {"trajectories": normalized, "tasks": shadow_rows}, settings, case)
    violations = [issue for issue in motion["issues"] if issue["code"] not in
                  allowed_codes.get((issue.get("crane_id"), issue.get("segment_index")), ())]
    if violations or not motion["full_track_coverage"]:
        raise ValueError(f"Revision independent five-crane audit failed: {violations[:3]}")
    return {"violations": 0, "five_crane_coverage": True, "min_gap_m": motion["min_gap"],
            "minimum_margin_m": motion["min_margin"], "checked_segments": motion["segment_count"]}


def audit_revision(case, profile, tape, faults, plan, result, world):
    interruptions, log = world.interruptions, world.fault_log
    checked = audit_physical(case, profile, tape, faults, result, log, interruptions)
    amendments = {entry["task_id"]: entry for entry in interruptions}
    delivered = {row["task_id"] for row in result["tasks"] if row["drop_complete_s"] is not None}
    # A replaced commitment only counts for the recovery predicate after
    # permission and an independently verified feasible resumed suffix.
    decisions = [d | {"now_s": amendments[d["chosen_task_id"]]["resume_s"]}
                 if d["chosen_task_id"] in amendments else d for d in result["decisions"]
                 if d["chosen_task_id"] in delivered]
    observed = result | {"decisions": decisions}
    admitted = admitted_tasks(case, profile)
    affected = set(world.actual_impact)
    recovery, required = recovery_measure(observed, faults, log, affected, admitted)
    changes = plan_changes(plan, observed)
    certificates = necessary_time_certificates(case, profile, tape, gate_intervals(faults), admitted, required)
    classification = classify_case(faults, observed, required, certificates, changes, recovery)
    classification = {"necessary_delay_with_witness": "lateness_required",
                      "physically_infeasible": "physical_infeasibility"}.get(classification, classification)
    targets = [row for row in result["tasks"] if row["required_in_ef_scope"]
               and row["plan_target_s"] is not None and row["plan_target_s"] <= case["horizon_s"]]
    first_miss = min((row["plan_target_s"] for row in targets if row["drop_complete_s"] is None
                      or row["drop_complete_s"] > row["plan_target_s"] + TOL), default=None)
    first_risk = min([item["at_s"] for item in interruptions]
                     + ([first_miss] if first_miss is not None else []), default=None)
    return {"dispatch": result, "classification": classification, "certificates": certificates,
            "changes": changes, "recovery": recovery, "affected_keys": sorted(affected),
            "first_observed_target_miss_s": first_miss, "first_observed_recovery_risk_s": first_risk,
            "fault_log": log, "interruptions": interruptions,
            "decision_modes": dict(world.decision_modes), "blocked_checks": dict(world.blocked_checks),
            "audit": checked}
