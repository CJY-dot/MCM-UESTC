"""Bounded EF witnesses for a stopped or braking crane on one fixed-order rail."""

from dataclasses import dataclass
from itertools import pairwise
from math import copysign, isfinite, sqrt

from q2_motion import EPS, check_gap, hold_segment, plan_move, state_at, validate_motion


@dataclass(frozen=True)
class Outage:
    trigger_s: float
    notice_s: float
    reaction_s: float
    brake_m_s2: float
    repair_s: float | None
    confirmation_s: float | None


@dataclass(frozen=True)
class Load:
    task_id: str
    ladle_id: str
    mass_t: float
    load_state: str
    authorized_cranes: tuple[str, ...]
    origin_m: float
    destination_m: float
    pickup_s: float
    receiver: str
    receiver_ready_s: float = 0.
    drop_operation_s: float = 0.
    plan_target_s: float | None = None
    hard_latest_s: float | None = None


def _finite_number(value):
    return type(value) in (int, float) and isfinite(value)


def _nonnegative(value):
    return _finite_number(value) and value >= 0


def _gaps(profile):
    return {(row["left_crane"], row["right_crane"]): row["min_distance_m"]
            for row in profile["clearance"]["adjacent_pairs"]}


def _cover(path, crane, initial, horizon, *, mode="idle"):
    """Keep an existing Q2 prefix and expose its stationary tail explicitly."""
    end = path[-1]["t1_s"] if path else 0.
    x = path[-1]["x1"] if path else initial
    if end < horizon:
        return [*path, hold_segment(end, horizon, x, crane_id=crane, mode=mode)]
    return list(path)


def _prefix(path, at, x, v):
    prefix = [row.copy() for row in path if row["t1_s"] <= at]
    if prefix and prefix[-1]["t1_s"] == at:
        return prefix
    crossing = next((row for row in path if row["t0_s"] < at < row["t1_s"]), None)
    if crossing is not None:
        prefix.append(crossing | {"t1_s": at, "x1": x, "v1": v})
    return prefix


def _phase(active, start, stop, x, v, acceleration, mode):
    dt = stop - start
    return active | {"t0_s": start, "t1_s": stop, "x0": x, "v0": v,
                     "x1": x + v * dt + acceleration * dt**2 / 2, "v1": v + acceleration * dt,
                     "a": acceleration, "mode": mode}


def earliest_rest_to_rest_s(distance_m, speed_m_s, accel_m_s2, brake_m_s2):
    """Relax zones, waits and conflicts for a lower bound on remaining travel."""
    distance = abs(distance_m)
    inverse = 1 / accel_m_s2 + 1 / brake_m_s2
    peak = min(speed_m_s, sqrt(2 * distance / inverse))
    if not peak:
        return 0.
    return peak * inverse + (distance - .5 * peak**2 * inverse) / peak


def barrier_certificate(profile, *, actor, target_m, stopped_crane, stopped_x_m,
                        occupied_through_s, deadline_s, authorized_cranes,
                        no_bypass_or_transfer):
    """Bound one authorized crane while the fixed-order obstruction persists."""
    order = profile["crane_order"]
    a, b = order.index(actor), order.index(stopped_crane)
    rail_left, rail_right = profile["rail_limits_m"]
    if (not _nonnegative(deadline_s) or not _nonnegative(occupied_through_s)
            or any(not _finite_number(x) or not rail_left <= x <= rail_right
                   for x in (target_m, stopped_x_m))):
        raise ValueError("The barrier proof requires documented rail positions and finite times")
    if (a == b or set(authorized_cranes) != {actor} or no_bypass_or_transfer is not True
            or occupied_through_s <= deadline_s):
        return {"status": "search_unresolved", "certificate": None}
    gaps = _gaps(profile)
    thresholds = [gaps[pair] for pair in pairwise(order[min(a, b): max(a, b) + 1])]
    if any(not _finite_number(g) or g <= 0 for g in thresholds):
        raise ValueError("The barrier proof requires positive finite adjacent clearance")
    separation = sum(thresholds)
    bound = stopped_x_m - separation if a < b else stopped_x_m + separation
    violated = target_m > bound + EPS if a < b else target_m < bound - EPS
    return {
        "status": "physical_infeasibility" if violated else "search_unresolved",
        "certificate": {"kind": "stationary_rail_barrier", "bound_m": bound, "target_m": target_m,
                        "bound_direction": "maximum" if a < b else "minimum",
                        "stopped_crane": stopped_crane, "actor": actor, "deadline_s": deadline_s,
                        "occupied_through_s": occupied_through_s, "target_excluded": violated},
    }


def loaded_outage(profile, initial, nominal, crane, load, outage, horizon, *, followup_pickups=()):
    """Replace a single already-loaded Q2 path suffix and verify all five paths.

    An authorized receiving position is available from receiver_ready_s for this
    load. Other cranes keep their exact paths. This is a conditional, single
    affected-crane witness and presumes no alternative unloading or transfer.
    """
    order = profile["crane_order"]
    followup_pickups = tuple(followup_pickups)
    if len(order) != 5 or len(set(order)) != 5 or set(initial) != set(nominal) or set(order) != set(initial):
        raise ValueError("Supply the five occupied, fixed-order crane tracks and initial positions")
    catalog = {row["crane_id"]: row for row in profile["crane_catalog"]}
    item = catalog[crane]
    if (crane not in load.authorized_cranes or not item["dispatch_candidate"]
            or not _nonnegative(load.mass_t) or load.mass_t > item["capacity_t"]
            or load.load_state not in {"loaded", "empty_ladle"}):
        raise ValueError("The carrier/mass combination requires transport authorization")
    time_fields = (horizon, outage.trigger_s, outage.notice_s, outage.reaction_s,
                   load.pickup_s, load.receiver_ready_s, load.drop_operation_s)
    optional_times = (outage.repair_s, outage.confirmation_s, load.hard_latest_s, load.plan_target_s)
    if (any(not _nonnegative(t) for t in time_fields)
            or any(t is not None and not _nonnegative(t) for t in optional_times)
            or not _finite_number(outage.brake_m_s2) or outage.brake_m_s2 <= 0.
            or not load.pickup_s <= outage.trigger_s < horizon or outage.notice_s < outage.trigger_s
            or outage.repair_s is not None and outage.repair_s < outage.trigger_s
            or outage.confirmation_s is not None and (outage.repair_s is None
                or outage.confirmation_s < max(outage.repair_s, outage.notice_s))):
        raise ValueError("Invalid fault, permission, transfer or horizon time")
    if any(not _nonnegative(at) or at < outage.trigger_s for _, at in followup_pickups):
        raise ValueError("Follow-up appointments must be unexecuted at failure")
    left, right = profile["rail_limits_m"]
    if any(not _finite_number(x) or not left <= x <= right for x in (load.origin_m, load.destination_m)):
        raise ValueError("An authorized load endpoint is outside the modeled rail")

    tracks = {cid: _cover(nominal[cid], cid, initial[cid], horizon) for cid in order}
    validate_motion(profile, tracks, initial_positions=initial, horizon_s=horizon)
    at = outage.trigger_s
    path = tracks[crane]
    active = next(row for row in path if row["t0_s"] <= at < row["t1_s"])
    carried = [row for row in path if row["t1_s"] > load.pickup_s and row["t0_s"] <= at]
    pickup_x, pickup_v, _ = state_at(path, initial[crane], load.pickup_s)
    if (active["mode"] != "loaded_move" or not carried
            or any((row["task_id"], row["ladle_id"], row["load_state"]) !=
                          (load.task_id, load.ladle_id, load.load_state) for row in carried)
            or abs(pickup_x - load.origin_m) > EPS or abs(pickup_v) > EPS):
        raise ValueError("The historical prefix does not confirm binding to the declared carried load")

    x, v, _ = state_at(path, initial[crane], at)
    preserved = _prefix(path, at, x, v)
    motion = profile["motion"]["mobile_450t"][load.load_state]
    reaction = outage.reaction_s if v else 0.
    t_brake = at + reaction
    t_stop = t_brake + abs(v) / outage.brake_m_s2
    braking_start = x + v * reaction
    stop_x = braking_start + copysign(v**2 / (2 * outage.brake_m_s2), v)
    log = [{"event": "load_bound", "time_s": load.pickup_s, "holder": crane},
           {"event": "physical_fault", "time_s": at, "visible_at_s": outage.notice_s,
            "holder": crane, "position_m": x, "velocity_m_s": v}]
    if outage.repair_s is not None and outage.repair_s <= horizon:
        log.append({"event": "physical_repair", "time_s": outage.repair_s,
                    "visible_at_s": outage.confirmation_s, "holder": crane})
    if outage.confirmation_s is not None and outage.confirmation_s <= horizon:
        log.append({"event": "resume_authorized", "time_s": outage.confirmation_s, "holder": crane})
    record = {
        "label": "INJECTED SCENARIO",
        "task_id": load.task_id, "ladle_id": load.ladle_id,
        "trigger": {"time_s": at, "x_m": x, "v_m_s": v, "holder": crane},
        "stop_candidate": {"time_s": t_stop, "x_m": stop_x, "v_m_s": 0.},
        "prefix_frozen_segments": len(preserved), "unchanged_neighbor_cranes": [c for c in order if c != crane],
        "nominal_holder": crane, "events": log, "paths": None, "trajectory_verified": False,
    }
    dependent = sorted(cid for cid in order if cid != crane and any(
        row["ladle_id"] == load.ladle_id and row["t1_s"] > at for row in tracks[cid]
    ))
    if dependent:
        return record | {"status": "search_unresolved", "dependent_cranes": dependent,
                         "reason": "downstream_same_ladle_reservation_requires_joint_repair"}
    if t_stop > horizon or outage.brake_m_s2 > motion["deceleration_m_s2"] + EPS:
        return record | {"status": "search_unresolved", "reason": "stop_not_witnessed_within_authorized_limits"}

    emergency = list(preserved)
    if reaction:
        emergency.append(_phase(active, at, t_brake, x, v, 0., "fault_reaction"))
    if v:
        emergency.append(_phase(active, t_brake, t_stop, braking_start, v,
                                -copysign(outage.brake_m_s2, v), "fault_brake"))
    stationary_event = {"event": "stationary_after_fault", "time_s": t_stop,
                        "position_m": stop_x, "holder": crane}

    def loaded_hold(until):
        return [hold_segment(t_stop, until, stop_x, crane_id=crane, mode="fault_hold",
                             load=load.load_state, task_id=load.task_id, ladle_id=load.ladle_id)
                ] if until > t_stop else []

    def verified(paths):
        return validate_motion(profile, paths, initial_positions=initial, horizon_s=horizon)

    def result(status, *, chosen, clearance, delivery=None, resume=None, rejoin=None,
               certificate=None, reason=None):
        events = [*log, stationary_event]
        if delivery is not None:
            events.append({"event": "resume_movement", "time_s": resume,
                           "position_m": stop_x, "velocity_m_s": 0., "holder": crane})
            events.append({"event": "drop_complete", "time_s": delivery,
                           "holder_before": crane, "holder": load.receiver})
        return record | {
            "status": status, "reason": reason, "paths": chosen,
            "events": sorted(events, key=lambda event: event["time_s"]),
            "trajectory_verified": True, "clearance": clearance, "delivery_s": delivery,
            "rejoin_s": rejoin, "certificate": certificate,
            "holder_at_horizon": load.receiver if delivery is not None else crane,
            "followup_pickups": [{"task_id": task, "original_pickup_s": current,
                                  "status": "invalidated" if rejoin is None or current < rejoin - EPS
                                  else "requires_fresh_validation"} for task, current in followup_pickups],
        }

    stopped = tracks | {crane: emergency + loaded_hold(horizon)}
    ready = None if outage.confirmation_s is None else max(t_stop, outage.confirmation_s)
    cutoff = horizon if load.hard_latest_s is None else min(horizon, load.hard_latest_s)
    earliest = None
    if ready is not None:
        gear, speed = max(motion["gear_speed_caps_m_s"].items(), key=lambda opt: opt[1])
        distance = load.destination_m - stop_x
        travel_lb = earliest_rest_to_rest_s(distance, speed, motion["acceleration_m_s2"],
                                             motion["deceleration_m_s2"])
        earliest = max(ready + travel_lb, load.receiver_ready_s) + load.drop_operation_s
        if ready <= horizon and earliest <= cutoff + EPS:
            try:
                resumed = plan_move(profile, stop_x, load.destination_m, ready, load.load_state, gear,
                                    crane_id=crane, task_id=load.task_id, ladle_id=load.ladle_id)
            except ValueError:
                resumed = None
            if resumed is not None:
                arrival = resumed[-1]["t1_s"] if resumed else ready
                drop_start = max(arrival, load.receiver_ready_s)
                delivery = drop_start + load.drop_operation_s
                if delivery <= cutoff + EPS:
                    if drop_start > arrival:
                        resumed.append(hold_segment(arrival, drop_start, load.destination_m, crane_id=crane,
                                                    mode="wait_drop", load=load.load_state,
                                                    task_id=load.task_id, ladle_id=load.ladle_id))
                    if delivery > drop_start:
                        resumed.append(hold_segment(drop_start, delivery, load.destination_m, crane_id=crane,
                                                    mode="drop", load=load.load_state,
                                                    task_id=load.task_id, ladle_id=load.ladle_id))
                    for point in sorted(profile["parking_positions_m"], key=lambda p: abs(p - load.destination_m)):
                        try:
                            parking = plan_move(profile, load.destination_m, point, delivery,
                                                gear="creep", crane_id=crane, mode="yield")
                            carrier = emergency + loaded_hold(ready) + resumed + parking
                            final_paths = tracks | {crane: _cover(carrier, crane, initial[crane], horizon)}
                            gap = verified(final_paths)
                        except ValueError:
                            continue
                        subsequent_ready = parking[-1]["t1_s"] if parking else delivery
                        status, certificate = _target_status(delivery, earliest, load.plan_target_s)
                        return result(status, chosen=final_paths, clearance=gap, delivery=delivery,
                                      resume=ready, rejoin=subsequent_ready, certificate=certificate)
    try:
        stationary_clearance = verified(stopped)
    except ValueError as exc:
        return record | {"status": "search_unresolved", "reason": str(exc), "events":
                         sorted(log, key=lambda event: event["time_s"])}
    if earliest is not None and load.hard_latest_s is not None and earliest > load.hard_latest_s + EPS:
        return result("physical_infeasibility", chosen=stopped, clearance=stationary_clearance,
                      certificate=_time_certificate(earliest, load.hard_latest_s),
                      reason="hard_deadline_excludes_every_admissible_continuation")
    return result("search_unresolved", chosen=stopped, clearance=stationary_clearance,
                  reason="no_verified_transport_suffix")


def _time_certificate(earliest, deadline):
    return {"kind": "rest_to_rest_time_lower_bound", "earliest_delivery_s": earliest,
            "deadline_s": deadline, "minimum_delay_s": earliest - deadline}


def _target_status(delivery, earliest, target):
    if target is None or delivery <= target + EPS:
        return "strict_witness", None
    if earliest > target + EPS:
        return "lateness_required", _time_certificate(earliest, target)
    return "late_witness_necessity_unproved", None


def _profile(speed, acceleration, gap, parking):
    order = ("C1", "C2", "C3", "C4", "C5")
    motion = {"gear_speed_caps_m_s": {"cruise": speed, "creep": speed / 2}, "acceleration_m_s2": acceleration,
              "deceleration_m_s2": acceleration}
    return {
        "rail_limits_m": (0., 100.), "crane_order": order, "parking_positions_m": parking,
        "crane_catalog": [{"crane_id": c, "capacity_t": 450 if c == "C2" else 150,
                           "dispatch_candidate": c == "C2"} for c in order],
        "motion": {"mobile_450t": dict.fromkeys(("no_load", "loaded", "empty_ladle"), motion)},
        "clearance": {"adjacent_pairs": [{"left_crane": a, "right_crane": b, "min_distance_m": gap}
                                          for a, b in pairwise(order)]},
    }


def controlled_witnesses(*, include_paths=False):
    """Execute the three Stage 02 analytical controls on self-contained SI data."""
    obstructed = _profile(4., 2., 8., [60.])
    blocked = barrier_certificate(obstructed, actor="C2", target_m=60., stopped_crane="C3",
                                  stopped_x_m=50., occupied_through_s=20., deadline_s=15.,
                                  authorized_cranes=("C2",), no_bypass_or_transfer=True)
    initial = dict(zip(obstructed["crane_order"], (5., 20., 70., 80., 95.)))
    nominal = {cid: [] for cid in initial}
    nominal["C2"] = plan_move(obstructed, 20., 60., 0., "loaded", crane_id="C2")
    control = {cid: _cover(path, cid, initial[cid], 15.) for cid, path in nominal.items()}
    blocked["comparison"] = {"delivery_s": nominal["C2"][-1]["t1_s"],
                             "clearance": validate_motion(obstructed, control, initial_positions=initial,
                                                          horizon_s=15.)}

    interior_initial = {"C1": 5., "C2": 20., "C3": 30., "C4": 60., "C5": 80.}
    interior_paths = {cid: [hold_segment(0., 2., pos, crane_id=cid)]
                      for cid, pos in interior_initial.items()}
    interior_paths["C2"] = [{"crane_id": "C2", "t0_s": 0., "t1_s": 2., "x0": 20., "x1": 26.,
                             "v0": 4., "v1": 2., "a": -1.}]
    interior_paths["C3"] = [{"crane_id": "C3", "t0_s": 0., "t1_s": 2., "x0": 30., "x1": 36.,
                             "v0": 0., "v1": 6., "a": 3.}]
    interior = check_gap(interior_paths, interior_initial, 9., initial_positions=interior_initial,
                         horizon_s=2., detailed=True)
    interior["endpoint_gaps_m"] = [10., 10.]

    profile = _profile(3., 1., 5., [26.])
    initial = dict(zip(profile["crane_order"], (0., 10., 35., 55., 75.)))
    load = Load("SYN-OUTAGE-L1", "SYN-LADLE-1", 330., "loaded", ("C2",), 10., 26., 0.,
                "synthetic_receiver", plan_target_s=12.)
    nominal = {cid: [] for cid in initial}
    nominal["C2"] = plan_move(profile, 10., 26., 0., "loaded", crane_id="C2",
                              task_id=load.task_id, ladle_id=load.ladle_id)
    outage = Outage(2., 2., 1., 1., 8., 9.)
    moving = loaded_outage(profile, initial, nominal, "C2", load, outage, 20.,
                           followup_pickups=(("SYN-FOLLOWUP", 15.),))
    moving["nominal_delivery_s"] = nominal["C2"][-1]["t1_s"]
    if include_paths:
        blocker_initial = dict(zip(obstructed["crane_order"], (5., 20., 50., 80., 95.)))
        blocked["occupied_tracks"] = {cid: [hold_segment(0., 20., x, crane_id=cid)]
                                      for cid, x in blocker_initial.items()}
        blocked["comparison"]["paths"] = control
        interior["negative_example_paths"] = interior_paths
    else:
        del moving["paths"]
    return {"label": "INJECTED SCENARIO", "stationary_barrier": blocked,
            "interior_clearance_negative": interior, "moving_loaded_outage": moving}
