"""Q3 event-loop extension for seat interlocks and a single interrupted crane."""

from dataclasses import dataclass
from heapq import heapify, heappop
from math import copysign, isfinite

from q2_motion import state_at, validate_motion
from q2_scheduler import EPS, choose_candidate, stationary
from q3_crane import _phase, _prefix
from q3_scheduler import (Fault, FaultDispatch, Projection, projected_state, reference_plan,
                          roll_score, same_appointment)


TRANSPORT = {
    "pickup_start": "pickup_s", "pickup_complete": "lift_s", "delivery_arrival": "arrival_s",
    "drop_start": "drop_start_s", "drop_complete": "drop_s",
}


@dataclass(frozen=True)
class InterlockFault:
    fault_id: str
    kind: str
    target: str
    start_s: float
    end_s: float
    notice_s: float
    clear_s: float
    reaction_s: float = 0.

    def __post_init__(self):
        Fault(self.fault_id, "service_gate", self.target, self.start_s,
              self.end_s, self.notice_s, self.clear_s)
        if (self.kind not in {"seat_gate", "crane_outage"} or type(self.reaction_s) not in (int, float)
                or not isfinite(self.reaction_s) or self.reaction_s < 0
                or self.kind == "seat_gate" and self.reaction_s != 0):
            raise ValueError("Invalid Q3 interlock kind or reaction time.")


class JointRepairRequired(ValueError):
    """The registered single-crane template cannot preserve other locked motion."""


class InterlockProjection(Projection):
    def available(self, resource):
        return resource not in self.closed_seats and super().available(resource)

    def idle(self, crane):
        return crane not in self.unavailable_cranes and super().idle(crane)


class RevisedDispatch(FaultDispatch):
    """Keep Q2's transport kernel and run the new interlocks inside Q3's clock."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.paused = {}
        self.interruptions = []
        self.confirmed_faults = set()

    def closed_to_handling(self, receiver):
        return self.closed("seat_gate", receiver) or ("seat_gate", receiver) in self.known_open.values()

    def available(self, resource):
        # Candidate filtering uses announced constraints. Actual physical
        # admission is checked by the independent drop-start interlock.
        return ("seat_gate", resource) not in self.known_open.values() and super().available(resource)

    def idle(self, crane):
        return crane not in self.paused and super().idle(crane)

    def closure(self, kind, target):
        if kind == "seat_gate":
            return super().closure("service_gate", target.split("/", 1)[1])
        if kind == "crane_outage":
            affected = set()
            for tid in self.open - self.completed.keys():
                if (self.active.get(tid, {}).get("crane_id") == target
                        or self.plan.get(tid, {}).get("crane_id") == target
                        or self.tasks[tid]["eligible"] == [target]):
                    affected.update(super().closure("root_delay", tid))
            return affected
        return super().closure(kind, target)

    def fault_boundary(self, phase, fault):
        super().fault_boundary(phase, fault)
        if phase == "clear":
            self.confirmed_faults.add(fault.fault_id)
        if phase == "physical_begin" and fault.kind == "seat_gate":
            for pause in self.paused.values():
                if pause["kind"] == "seat_gate" and pause["cause"] == fault.target:
                    pause["require_clearance"].append(fault.fault_id)
        if phase != "physical_begin" or fault.kind != "crane_outage":
            return
        crane = fault.target
        segment = next((row for row in self.paths[crane] if row["t0_s"] <= self.now < row["t1_s"]), {})
        tid = segment.get("task_id")
        if segment.get("mode") not in {"empty_move", "loaded_move"} or tid not in self.active:
            raise JointRepairRequired("The single-crane fault requires a committed approach or loaded travel segment.")
        self.pause(tid, "crane_outage", fault.fault_id, fault.reaction_s)

    def process(self, kind, tid):
        if kind == "drop_start":
            receiver = self.active[tid]["receiver"]
            if self.closed_to_handling(receiver):
                self.pause(tid, "seat_gate", receiver, 0.)
                self.blocked_checks["seat_drop_start"] += 1
                return
        super().process(kind, tid)

    def pause(self, tid, kind, cause, reaction):
        action, task = self.active[tid], self.tasks[tid]
        crane = action["crane_id"]
        if crane in self.paused:
            raise JointRepairRequired("Overlapping changes on one interrupted crane need a joint suffix.")
        path = self.paths[crane]
        x, speed, _ = state_at(path, self.positions[crane], self.now)
        carried = self.holders.get(task["ladle"]) == crane
        load = task["load_state"] if carried else "no_load"
        reaction = reaction if abs(speed) > EPS else 0.
        stop_time, stop_x = self.now, x
        replacement = _prefix(path, self.now, x, speed)
        if abs(speed) > EPS:
            if kind != "crane_outage":
                raise JointRepairRequired("The receiving interlock expected a stationary handling point.")
            active = next(s for s in path if s["t0_s"] <= self.now < s["t1_s"])
            braking = self.profile["motion"]["mobile_450t"][load]["deceleration_m_s2"]
            brake_at = self.now + reaction
            if reaction:
                replacement.append(_phase(active, self.now, brake_at, x, speed, 0., active["mode"])
                                   | {"fault_phase": "reaction"})
            stop_time = brake_at + abs(speed) / braking
            replacement.append(_phase(active, brake_at, stop_time, x + reaction * speed, speed,
                                       -copysign(braking, speed), active["mode"]) | {"fault_phase": "brake"})
            stop_x = replacement[-1]["x1"]
        proposed = self.paths | {crane: replacement}
        try:
            validate_motion(self.profile, proposed, initial_positions=self.positions,
                            horizon_s=self.horizon, minimum_gap=self.gaps)
        except ValueError as exc:
            raise JointRepairRequired(f"Holding the failed crane would invalidate locked motion: {exc}") from exc
        canceled = ({"drop_complete"} if kind == "seat_gate" else
                    {"delivery_arrival", "drop_start", "drop_complete"} if carried else set(TRANSPORT))
        self.queue[:] = [entry for entry in self.queue if not (entry[3] == tid and entry[2] in canceled)]
        heapify(self.queue)
        self.paths[crane] = replacement
        if kind == "seat_gate":
            blockers = [key for key in self.physical_open.keys() | self.known_open.keys()
                        if (self.physical_open.get(key) or self.known_open.get(key)) == ("seat_gate", cause)]
        else:
            blockers = [cause]
        incident = {
            "kind": kind, "cause": cause, "at_s": self.now, "crane": crane, "task_id": tid,
            "x_m": x, "v_m_s": speed, "reaction_s": reaction, "stop_s": stop_time, "stop_x_m": stop_x,
            "load": load, "holder": self.holders.get(task["ladle"]),
            "resume_s": None, "original": action.copy(), "executed_prefix": _prefix(path, self.now, x, speed),
            "other_locked_tracks": {cid: track[:] for cid, track in self.paths.items() if cid != crane},
            "withdrawn": sorted(canceled | ({"drop_start"} if kind == "seat_gate" else set())),
            "require_clearance": sorted(blockers),
        }
        self.paused[crane] = incident
        self.interruptions.append(incident)

    def holding_segment(self, pause, end):
        start = pause["stop_s"]
        if end <= start + EPS:
            return []
        task = self.tasks[pause["task_id"]]
        waiting = pause["kind"] == "seat_gate"
        return [stationary(pause["crane"], start, end, pause["stop_x_m"],
                           "wait_drop" if waiting else "fault_hold", task, pause["load"])]

    def try_resume(self, pause):
        tid, crane = pause["task_id"], pause["crane"]
        task, old = self.tasks[tid], self.active[tid]
        now = self.now
        if (now < pause["stop_s"] - EPS or self.closed_to_handling(old["receiver"])
                or self.closed("crane_outage", crane) or ("crane_outage", crane) in self.known_open.values()):
            return
        # Even when a repair occurs physically, only its own clearance message
        # can reauthorize a crane. Its future clock stays in the event queue.
        if set(pause["require_clearance"]) - self.confirmed_faults:
            return
        holder = self.holders.get(task["ladle"])
        carrying = pause["load"] != "no_load"
        if holder != (crane if carrying else old["source"]):
            raise JointRepairRequired("An interrupted transfer no longer has its original lawful holder.")
        if self.claims[old["receiver"]] <= 0:
            raise JointRepairRequired("The interrupted receiver reservation lost its capacity claim.")
        waiting = self.holding_segment(pause, now)
        new = old.copy()
        delayed_phases = {"drop_start", "drop_complete"}
        x = pause["stop_x_m"]
        path = []
        if pause["kind"] == "crane_outage":
            if not carrying:
                path = self.move(crane, x, self.stations[task["origin"]], now,
                                 "no_load", "cruise", "empty_move", task)
                approach = path[-1]["t1_s"] if path else now
                earliest = task["pickup_window"]["hard_earliest_s"]
                pick = max(approach, earliest if earliest is not None else approach)
                latest = task["pickup_window"]["hard_latest_s"]
                if (pick > old["released_s"] + self.case["params"]["max_pick_wait_s"] + EPS
                        or latest is not None and pick > latest + EPS):
                    return
                lift = pick + self.case["pickup_operation_s"]
                x = self.stations[task["origin"]]
                for begin, end, mode in ((approach, pick, "wait_empty"), (pick, lift, "pickup")):
                    if end > begin + EPS:
                        path.append(stationary(crane, begin, end, x, mode, task))
                new.update(pickup_s=pick, lift_s=lift)
                delayed_phases |= {"pickup_start", "pickup_complete"}
            direct = self.move(crane, x, self.stations[task["destination"]],
                               now if carrying else new["lift_s"], task["load_state"],
                               "cruise", "loaded_move", task)
            path.extend(direct)
            new["arrival_s"] = path[-1]["t1_s"] if path else now
            delayed_phases.add("delivery_arrival")
        dest = self.stations[task["destination"]]
        arrival = max(now, new["arrival_s"])
        earliest = task["delivery_window"]["hard_earliest_s"]
        duration = self.case["drop_operation_s"]
        lower = max(arrival, earliest - duration if earliest is not None else arrival)
        drop = lower + duration
        latest = task["delivery_window"]["hard_latest_s"]
        if drop > self.horizon or (latest is not None and drop > latest + EPS):
            return
        for start, stop, mode in ((arrival, lower, "wait_drop"), (lower, drop, "drop")):
            if stop > start + EPS:
                path.append(stationary(crane, start, stop, dest, mode, task, task["load_state"]))
        for parking in sorted(self.profile["parking_positions_m"], key=lambda pos: (abs(pos - dest), pos)):
            tail = self.move(crane, dest, parking, drop, "no_load", "creep", "yield")
            end = tail[-1]["t1_s"] if tail else drop
            proposed = self.paths[crane] + waiting + path + tail
            if end > self.horizon:
                continue
            try:
                validate_motion(self.profile, self.paths | {crane: proposed}, initial_positions=self.positions,
                                horizon_s=self.horizon, minimum_gap=self.gaps)
            except ValueError:
                continue
            self.paths[crane] = proposed
            new.update(drop_start_s=lower, drop_s=drop, parking_end_s=end, parking_position_m=parking)
            self.active[tid] = new
            for phase, key in TRANSPORT.items():
                if phase in delayed_phases:
                    self.schedule(new[key], phase, tid)
            self.schedule(end, "crane_idle", tid)
            pause.update(resume_s=now, revised=new.copy(), ready_for_new_task_s=end)
            del self.paused[crane]
            return

    def release_visible(self):
        for pause in list(self.paused.values()):
            self.try_resume(pause)
        while self.queue and self.queue[0][0] <= self.now + EPS:
            _, _, phase, tid = heappop(self.queue)
            if phase != "crane_idle":
                self.process(phase, tid)
        super().release_visible()

    def select(self, options):
        # Known restrictions enter the rolling projection. Pending stop
        # occupancy is observable at the cut and stays fixed in the forecast.
        closed_seats = {target for kind, target in self.known_open.values() if kind == "seat_gate"}
        if self.policy != "C" or not self.alerted or not (closed_seats or self.paused) or not options:
            return super().select(options)
        exact = [p for p in options if p["task_id"] not in self.impact and same_appointment(p, self.plan, self.now)]
        if exact:
            return choose_candidate("fcfs", exact), "preserved_reference"
        local = [p for p in options if p["task_id"] in self.impact]
        due = {tid for tid in self.impact - self.active.keys() if self.tasks[tid]["plan_target_s"] is not None
               and self.tasks[tid]["plan_target_s"] <= self.now + self.rolling["lookahead_s"]}
        covered = {p["task_id"] for p in local if p["task_id"] in due
                   and p["drop_s"] <= self.tasks[p["task_id"]]["plan_target_s"] + EPS}
        expanded = not local or bool(due - covered)
        shortlist = sorted(options if expanded else local,
                           key=lambda p: (p["margin_s"], p["drop_s"], p["task_id"], p["crane_id"]))
        stop = min(self.horizon, self.now + self.rolling["expanded_lookahead_s" if expanded else "lookahead_s"])
        def score(choice):
            projection = projected_state(self)
            projection.__class__ = InterlockProjection
            projection.unavailable_cranes = set(self.paused)
            projection.closed_seats = closed_seats
            return roll_score(projection, choice, self.plan, stop, self.rolling["max_steps"])
        return min(shortlist[:self.rolling["max_alternatives"]], key=score), (
            "rolling_expanded" if expanded else "rolling_local")

    def result(self):
        # A safe held-at-cutoff state has an explicit occupancy tail even
        # when the fixed stopping position is not a nominal parking waypoint.
        movable = self.movable
        for crane, record in self.paused.items():
            self.paths[crane].extend(self.holding_segment(record, self.horizon))
        self.movable = movable - self.paused.keys()
        try:
            return super().result()
        finally:
            self.movable = movable


def run_revision(case, profile, tape, forecasts, faults, policy, rolling, *, plan=None):
    """Add interlocks to Q3 without changing the frozen Q3 entry or its results."""
    from q3_revision_audit import audit_revision

    faults = tuple(faults)
    if policy not in {"A", "B", "C"} or len({f.fault_id for f in faults}) != len(faults):
        raise ValueError("Invalid policy or duplicate fault key.")
    outages = [f for f in faults if f.kind == "crane_outage"]
    movable = {row["crane_id"] for row in profile["initial_state_layouts"][profile["initial_layout"]]
               if row["dispatch_allowed"]}
    tasks = {task["id"]: task for task in case["tasks"] if task["kind"] == "ef" and not task["blocks"]}
    service_stations = {task["destination"] for task in tasks.values() if task.get("service")}
    for fault in faults:
        if fault.kind == "seat_gate" and (not fault.target.startswith("seat/") or fault.target not in case["capacity"]):
            raise ValueError("Seat fault requires a declared caster reception resource.")
        if fault.kind == "root_delay" and (fault.target not in tasks or tasks[fault.target]["predecessor"]
                                           or tasks[fault.target]["rho_s"] is None):
            raise ValueError("Root delay requires an eligible scheduled EF root.")
        if fault.kind == "service_gate" and fault.target not in service_stations:
            raise ValueError("Service gate requires a modeled EF station.")
    if len(outages) > 1 or any(f.target not in movable for f in outages):
        raise ValueError("Only a single admitted moving crane may be interrupted in this template.")
    if plan is None:
        plan = reference_plan(case, profile, forecasts)
    world = RevisedDispatch(case, profile, tape, forecasts, faults, policy, plan, rolling)
    try:
        result = world.run()
    except JointRepairRequired as exc:
        return {"classification": "search_undetermined", "dispatch": None, "reason": str(exc)}
    return audit_revision(case, profile, tape, faults, plan, result, world)
