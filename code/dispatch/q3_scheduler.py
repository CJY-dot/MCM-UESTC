"""Fault-aware EF dispatch on the same physical task and track model as Q2."""

from collections import Counter, defaultdict
from copy import deepcopy
from dataclasses import dataclass
from heapq import heappop
from math import inf, isfinite

from q2_motion import state_at
from q2_scheduler import Dispatch, EPS, choose_candidate


POLICIES = ("A", "B", "C")
CAUSAL_QUEUE_EVENTS = {
    "ready", "crane_idle", "pickup_start", "pickup_complete", "delivery_arrival",
    "drop_start", "drop_complete", "prepare_complete", "start_service", "start_cast",
}
STATE_FIELDS = (
    "paths", "book", "claims", "holders", "log", "occupancy", "active", "unloaded",
    "completed", "released", "lifted", "service_end", "work", "rejections",
)


@dataclass(frozen=True)
class Fault:
    fault_id: str
    kind: str
    target: str
    start_s: float
    end_s: float
    notice_s: float
    clear_s: float

    def __post_init__(self):
        times = (self.start_s, self.end_s, self.notice_s, self.clear_s)
        if any(type(x) not in (int, float) or not isfinite(x) or x < 0 for x in times):
            raise ValueError("Fault times must be finite nonnegative seconds.")
        if (self.kind not in {"root_delay", "service_gate"} or not self.fault_id or not self.target
                or self.end_s <= self.start_s or self.notice_s < self.start_s
                or self.clear_s < max(self.end_s, self.notice_s)):
            raise ValueError("Invalid fault interval, target, or announcement chronology.")


def means_for(case, forecasts):
    return {t["id"]: forecasts.get(t["id"], (t["service"]["duration_s"], 0))[0]
            for t in case["tasks"] if t.get("service") and t["kind"] == "ef" and not t["blocks"]}


def reference_plan(case, profile, forecasts):
    """Make the public reference from forecasts rather than realized durations."""
    simulation = Dispatch(case, profile, forecasts, means_for(case, forecasts), "fcfs", False)
    simulation.run()
    return {
        tid: {"time_s": row["reserved_at_s"], "pickup_s": row["pickup_s"],
              "drop_s": row["drop_s"], "crane_id": row["crane_id"]}
        for tid, row in simulation.active.items()
    }


def commitment_log(dispatch, options, chosen):
    visible_options = [{key: (None if val == inf else val) for key, val in option.items()
                        if key not in {"source", "receiver", "additions"}} for option in options]
    dispatch.decisions.append({
        "now_s": dispatch.now, "strategy": dispatch.strategy,
        "chosen_task_id": chosen["task_id"], "chosen_crane_id": chosen["crane_id"],
        "candidates": visible_options,
    })
    dispatch.commit(chosen)
    dispatch.commitment_locks.append({cid: len(track) for cid, track in dispatch.paths.items()})


def same_appointment(option, plan, now):
    reference = plan.get(option["task_id"])
    return reference is not None and option["crane_id"] == reference["crane_id"] and all(
        abs(x - y) <= EPS for x, y in (
            (now, reference["time_s"]), (option["pickup_s"], reference["pickup_s"]),
            (option["drop_s"], reference["drop_s"]),
        )
    )


def drain(dispatch):
    while dispatch.queue and dispatch.queue[0][0] <= dispatch.now + EPS:
        _, _, kind, tid = heappop(dispatch.queue)
        if kind != "crane_idle":
            dispatch.process(kind, tid)
    dispatch.release_visible()


class Projection(Dispatch):
    """A short forecast using committed geometry and only the visible fault status."""

    def start_service(self, tid):
        if self.tasks[tid]["destination"] not in self.closed_stations:
            super().start_service(tid)


def projected_state(world):
    # The estimator receives only announced closure flags plus the physical
    # prefix. Complete-service and root request queue timestamps are private.
    mean = means_for(world.case, world.forecasts)
    projected = Projection(world.case, world.profile, world.forecasts, mean, "fcfs", False)
    public_state = deepcopy({name: getattr(world, name) for name in STATE_FIELDS})
    projected.__dict__.update(public_state)
    projected.now = world.now
    projected.queue.clear()
    projected.closed_stations = {target for kind, target in world.known_open.values() if kind == "service_gate"}
    closed_roots = {target for kind, target in world.known_open.values() if kind == "root_delay"}
    for at, _, kind, tid in sorted(world.queue):
        if kind in CAUSAL_QUEUE_EVENTS:
            projected.schedule(at, kind, tid)
    for tid in sorted(world.open - world.released.keys()):
        task = world.tasks[tid]
        rho = task["rho_s"]
        if task["predecessor"] is None and rho is not None and tid not in closed_roots:
            # A past-due root that has not appeared provides no usable arrival time.
            if max(0, rho) > world.now + EPS:
                projected.schedule(rho, "request", tid)
    for tid, status in world.work.items():
        if status == "running":
            start = world.unloaded[tid]["service_start_s"]
            projected.schedule(max(world.now + 1, start + mean[tid]), "complete_service", tid)
    return projected


def roll_score(projection, first, plan, stop, steps):
    """Compare one legal near-term commitment and a short forecast suffix."""
    start = projection.now
    past = set(projection.active)
    if first is not None:
        projection.commit(first)
    count = int(first is not None)
    while projection.queue and projection.queue[0][0] <= stop + EPS:
        projection.now = projection.queue[0][0]
        drain(projection)
        if count >= steps:
            continue
        options = projection.candidates()
        while options and count < steps:
            projection.commit(choose_candidate("tight_margin", options))
            count += 1
            drain(projection)
            options = projection.candidates()
    due = [t for t in projection.tasks.values() if t["required_in_ef_scope"]
           and t["plan_target_s"] is not None and t["plan_target_s"] <= stop]
    committed = projection.active
    delay = [max(0, committed[t["id"]]["drop_s"] - t["plan_target_s"]) for t in due
             if t["id"] in committed and committed[t["id"]]["drop_s"] <= stop]
    novel = [committed[tid] for tid in sorted(committed.keys() - past)]
    changed = [row for row in novel if not same_appointment(row, plan, row["reserved_at_s"])]
    shift = sum(abs(row["pickup_s"] - plan[row["task_id"]]["pickup_s"])
                for row in changed if row["task_id"] in plan)
    waits = sum(row["pickup_s"] - row["released_s"] for row in novel)
    movement = sum(max(0, min(seg["t1_s"], stop) - max(seg["t0_s"], start))
                   for track in projection.paths.values() for seg in track
                   if seg["mode"] in {"empty_move", "loaded_move", "yield"})
    delivered = sum(row["drop_s"] <= stop for row in novel)
    return (len(due) - len(delay), sum(x > EPS for x in delay), sum(delay),
            -len(projection.completed), -delivered, len(changed), shift, waits, movement)


class FaultDispatch(Dispatch):
    """Physical gates affect events. Advisors cannot see gate end times."""

    def __init__(self, case, profile, tape, forecasts, faults, policy, plan, rolling):
        super().__init__(case, profile, forecasts, tape, "fcfs", False)
        self.policy, self.plan, self.rolling = policy, plan, rolling
        self.pending_roots, self.pending_services = set(), set()
        self.physical_open, self.known_open = {}, {}
        self.impact, self.actual_impact = set(), set()
        self.fault_log, self.decision_modes, self.blocked_checks = [], Counter(), Counter()
        self.commitment_locks = []
        self.alerted = False
        self.timeline = sorted(
            (time, order, f.fault_id, phase, f)
            for f in faults
            for order, (time, phase) in enumerate(((f.end_s, "physical_end"), (f.start_s, "physical_begin"),
                                                   (f.notice_s, "notice"), (f.clear_s, "clear")))
        )
        self.plan_times = sorted({row["time_s"] for row in plan.values()})
        self.followers = defaultdict(set)
        for tid, task in self.tasks.items():
            for field in ("predecessor", "previous_bof", "previous_cast"):
                if task.get(field):
                    self.followers[task[field]].add(tid)

    def closed(self, kind, target):
        return (kind, target) in self.physical_open.values()

    def process(self, kind, tid):
        if kind == "request" and self.closed("root_delay", tid):
            self.pending_roots.add(tid)
            self.blocked_checks["root_release"] += 1
            return
        super().process(kind, tid)

    def start_service(self, tid):
        if self.closed("service_gate", self.tasks[tid]["destination"]):
            if tid not in self.pending_services:
                self.blocked_checks["service_start"] += 1
            self.pending_services.add(tid)
            return
        self.pending_services.discard(tid)
        super().start_service(tid)

    def release_visible(self):
        for tid in sorted(self.pending_roots):
            if not self.closed("root_delay", tid):
                self.pending_roots.remove(tid)
                super().process("request", tid)
        for tid in sorted(self.pending_services):
            # Q2 rechecks both caster seats and campaign order before a cast begins.
            if self.tasks[tid]["service"]["kind"] != "cast" and not self.closed(
                "service_gate", self.tasks[tid]["destination"]
            ):
                self.start_service(tid)
        super().release_visible()

    def closure(self, kind, target):
        seeds = ({target} if kind == "root_delay" else
                 {tid for tid in self.open if self.tasks[tid]["destination"] == target
                  and self.work.get(tid) != "running"})
        resource_neighbours = defaultdict(set)
        lookahead = self.now + self.rolling["lookahead_s"]
        near_plan = {tid for tid, row in self.plan.items()
                     if row["time_s"] <= lookahead and row["drop_s"] >= self.now}
        for tid in (near_plan | self.active.keys()) & (self.open - self.completed.keys()):
            for field in ("origin", "destination"):
                resource_neighbours[self.tasks[tid][field]].add(tid)
        seen = set()
        queue = sorted(seeds - self.completed.keys())
        while queue:
            tid = queue.pop()
            if tid in seen:
                continue
            seen.add(tid)
            task = self.tasks[tid]
            linked = self.followers[tid] | resource_neighbours[task["origin"]] | resource_neighbours[task["destination"]]
            queue.extend(sorted(linked - self.completed.keys() - seen))
        return seen

    def snapshot(self):
        cranes = {}
        for cid, track in self.paths.items():
            x, v, a = state_at(track, self.positions[cid], self.now)
            segment = next((row for row in track if row["t0_s"] <= self.now < row["t1_s"]), {})
            held = next((ladle for ladle, holder in self.holders.items() if holder == cid), None)
            cranes[cid] = {"x": x, "v": v, "a": a, "gear": segment.get("gear"),
                           "phase": segment.get("mode"), "track_presence": True,
                           "task_id": segment.get("task_id"),
                           "load_state": segment.get("load_state", "no_load"), "held_ladle_id": held}
        committed = {tid: {key: self.active[tid][key] for key in
                           ("crane_id", "source", "receiver", "lift_s", "drop_s", "parking_end_s")}
                     for tid in sorted(self.active.keys() - self.unloaded.keys())}
        running = {tid: self.unloaded[tid]["service_start_s"] for tid in sorted(self.work)
                   if self.work[tid] == "running"}
        return {"now_s": self.now, "cranes": cranes, "holders": dict(self.holders),
                "stage_progress": dict(self.work), "completed": sorted(self.completed),
                "released": sorted(self.released), "active": sorted(self.active.keys() - self.unloaded.keys()),
                "service_started_s": running, "locked_operations": committed,
                "locked_tracks": {cid: [dict(row) for row in track] for cid, track in self.paths.items()},
                "occupancy": [dict(row) for holds in self.book.values() for row in holds],
                "claims": dict(self.claims), "known_open": dict(self.known_open),
                "known_fault_history": self.alerted,
                "locked_until_s": {cid: track[-1]["t1_s"] if track else None for cid, track in self.paths.items()},
                "event_count": len(self.log), "commitment_count": len(self.decisions)}

    def fault_boundary(self, phase, fault):
        pair = fault.kind, fault.target
        key = fault.fault_id
        if phase == "physical_begin":
            self.actual_impact.update(self.closure(*pair))
            self.physical_open[key] = pair
        elif phase == "physical_end":
            self.physical_open.pop(key)
        elif phase == "notice":
            self.impact.update(self.closure(*pair))
            self.known_open[key] = pair
            self.alerted = True
        else:
            self.known_open.pop(key)

    def select(self, options):
        if not self.alerted:
            return choose_candidate("fcfs", options) if options else None, "pre_notice_fcfs"
        exact = [option for option in options if same_appointment(option, self.plan, self.now)]
        if self.policy == "A":
            return choose_candidate("fcfs", exact) if exact else None, "reference"
        preserved = [option for option in exact if option["task_id"] not in self.impact]
        if preserved:
            return choose_candidate("fcfs", preserved), "preserved_reference"
        local = [option for option in options if option["task_id"] in self.impact]
        if self.policy == "B":
            return choose_candidate("fcfs", local) if local else None, "local_fcfs"
        if not options:
            return None, "no_candidate"
        # Expand if local repair has no candidate, or the local alternatives
        # cannot directly maintain a due affected target inside this horizon.
        local_horizon = self.now + self.rolling["lookahead_s"]
        due = {tid for tid in self.impact - self.active.keys()
               if self.tasks[tid]["plan_target_s"] is not None
               and self.tasks[tid]["plan_target_s"] <= local_horizon}
        covered = {candidate["task_id"] for candidate in local
                   if candidate["task_id"] in due
                   and candidate["drop_s"] <= self.tasks[candidate["task_id"]]["plan_target_s"] + EPS}
        expand = not local or bool(due - covered)
        pool = options if expand else local
        limit = self.rolling["max_alternatives"]
        pool = sorted(pool, key=lambda x: (x["margin_s"], x["drop_s"], x["task_id"], x["crane_id"]))[:limit]
        lookahead = self.rolling["expanded_lookahead_s" if expand else "lookahead_s"]
        stop = min(self.horizon, self.now + lookahead)
        options_with_scores = [
            (roll_score(projected_state(self), choice, self.plan, stop, self.rolling["max_steps"]), i, choice)
            for i, choice in enumerate(pool)
        ]
        return min(options_with_scores)[2], "rolling_expanded" if expand else "rolling_local"

    def run(self):
        while self.now <= self.horizon:
            batch = []
            while self.timeline and self.timeline[0][0] <= self.now + EPS:
                batch.append(self.timeline.pop(0))
            before = self.snapshot() if batch else None
            for _, _, _, phase, fault in batch:
                self.fault_boundary(phase, fault)
            drain(self)
            if batch:
                after = self.snapshot()
                self.fault_log.extend({"at_s": self.now, "phase": phase, "fault_id": fault.fault_id,
                                       "kind": fault.kind, "target": fault.target, "before": before,
                                       "after": after}
                                      for _, _, _, phase, fault in batch)
            options = self.candidates()
            chosen, mode = self.select(options)
            if chosen:
                self.decision_modes[mode] += 1
                commitment_log(self, options, chosen)
                continue
            next_event = self.queue[0][0] if self.queue else inf
            next_fault = self.timeline[0][0] if self.timeline else inf
            next_slot = min((t for t in self.plan_times if t > self.now + EPS), default=inf) if self.alerted else inf
            following = min(next_event, next_fault, next_slot)
            if following > self.horizon:
                break
            self.now = following
        return self.result()


def run_q3(case, profile, tape, forecasts, faults, policy, rolling, *, plan=None):
    """Run one paired strategy, then audit its realized events and full tracks."""
    from q3_audit import audit_dispatch

    faults = tuple(faults)
    if policy not in POLICIES or len({f.fault_id for f in faults}) != len(faults):
        raise ValueError("Invalid Q3 policy or duplicate fault identifier.")
    local, expanded = rolling["lookahead_s"], rolling["expanded_lookahead_s"]
    if (any(type(value) not in (int, float) or not isfinite(value) or value <= 0
            for value in (local, expanded)) or expanded < local
            or any(type(rolling[key]) is not int or rolling[key] <= 0
                   for key in ("max_steps", "max_alternatives"))):
        raise ValueError("Invalid Q3 rolling horizon or search budget.")
    tasks = {task["id"]: task for task in case["tasks"]}
    service_stations = set()
    for task in tasks.values():
        service = task.get("service")
        if task["kind"] == "ef" and not task["blocks"] and service:
            resource = "supply" if service["kind"] == "cast" else service["kind"]
            station = task["destination"]
            if f"{resource}/{station}" in case["capacity"]:
                service_stations.add(station)
    for fault in faults:
        if fault.kind == "root_delay":
            task = tasks.get(fault.target)
            if (task is None or task["kind"] != "ef" or task["blocks"]
                    or task["predecessor"] is not None or task["rho_s"] is None):
                raise ValueError("A root fault must reference an eligible, planned EF root.")
        elif fault.target not in service_stations:
            raise ValueError("A service fault must reference an admitted EF service resource.")
    if plan is None:
        plan = reference_plan(case, profile, forecasts)
    world = FaultDispatch(case, profile, tape, forecasts, faults, policy, plan, rolling)
    result = world.run()
    verification = audit_dispatch(case, profile, tape, faults, plan, result, world.fault_log,
                                  world.actual_impact, world.commitment_locks)
    verification["audit"].update(decision_modes=dict(world.decision_modes), blocked_checks=dict(world.blocked_checks))
    return {"dispatch": result, "fault_log": world.fault_log, "affected_keys": sorted(world.actual_impact),
            "commitment_locks": world.commitment_locks,
            "policy": policy, **verification}
