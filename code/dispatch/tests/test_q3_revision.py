"""PR #22 interlock, ownership, and event-loop regression tests."""

from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from q2_a2_synthetic import case_and_profile, tape_and_forecast
from q2_motion import plan_move, state_at
from q2_scheduler import simulate
from q3_handoff import audit_handoff, controlled_handoff, synthetic_handoff
from q3_revision import InterlockFault, run_revision
from q3_revision_audit import audit_physical, holder_at
from q3_scheduler import Fault
from q2_motion_audit import clearance_overlaps

ROLL = {"lookahead_s": 1800, "expanded_lookahead_s": 3600, "max_alternatives": 4, "max_steps": 5}


def seat_fault(start=950., end=1100., notice=1020., clear=1130.):
    return InterlockFault("seat", "seat_gate", "seat/CC3", start, end, notice, clear)


def crane_fault(start=300., end=400., notice=330., clear=420.):
    return InterlockFault("down", "crane_outage", "3#450", start, end, notice, clear, 5.)


def event(trace, name):
    return next(row for row in trace["events"] if row["event_id"] == name)


class RevisionTests(unittest.TestCase):
    def setUp(self):
        self.case, self.profile = case_and_profile("S2")
        self.tape, self.forecasts = tape_and_forecast(self.case, 40)

    def run_case(self, *faults, policy="C"):
        out = run_revision(self.case, self.profile, self.tape, self.forecasts, faults, policy, ROLL)
        self.assertIsNotNone(out["dispatch"], out.get("reason"))
        self.assertTrue(out["audit"]["five_crane_coverage"])
        return out

    def test_closed_seat_intercepts_preaccepted_incoming_ladle(self):
        out = self.run_case(seat_fault())
        trace = out["dispatch"]
        self.assertEqual(event(trace, "A:cast/delivery_arrival")["time_s"], 1007.25)
        self.assertEqual(holder_at(trace["events"], "A", 1105.), "3#450")
        self.assertEqual(event(trace, "A:cast/drop_start")["time_s"], 1130.)
        self.assertEqual(event(trace, "A:cast/drop_complete")["holder_after"], "seat/CC3")
        hold = next(row for row in trace["occupancy"] if row["task_id"] == "A:cast")
        self.assertEqual(hold["start_s"], 1130.)
        self.assertEqual(out["interruptions"][0]["original"]["drop_s"], 1007.25)

    def test_occupied_seat_remains_occupied_after_physical_reopen_and_clear(self):
        faults = (Fault("bof", "root_delay", "B:refine", 650., 1080., 680., 1080.),
                  seat_fault(1040., 1100., 1050., 1110.),
                  Fault("cast", "service_gate", "CC3", 1040., 1250., 1080., 1270.))
        trace = self.run_case(*faults)["dispatch"]
        self.assertEqual(event(trace, "A:cast/drop_complete")["time_s"], 1007.25)
        self.assertEqual(holder_at(trace["events"], "A", 1110.), "seat/CC3")
        self.assertEqual(event(trace, "A:cast/supply_start")["time_s"], 1250.)
        self.assertEqual(event(trace, "B:refine/physical_release")["time_s"], 1080.)
        self.assertGreaterEqual(event(trace, "B:cast/supply_start")["time_s"],
                                event(trace, "A:cast/supply_end")["time_s"])

    def test_gate_does_not_interrupt_an_already_started_drop(self):
        self.case["drop_operation_s"] = 20.
        reference = simulate(self.case, self.profile, {}, self.tape, "fcfs", forecasts=self.forecasts)
        first = event(reference, "A:cast/drop_start")["time_s"]
        out = self.run_case(seat_fault(first + 5, first + 60, first + 7, first + 65))
        self.assertEqual(event(out["dispatch"], "A:cast/drop_complete"),
                         event(reference, "A:cast/drop_complete"))
        self.assertFalse(out["interruptions"])

    def test_exact_boundary_drop_start_is_interlocked(self):
        out = self.run_case(seat_fault(1007.25, 1100., 1020., 1130.))
        self.assertEqual(event(out["dispatch"], "A:cast/drop_start")["time_s"], 1130.)

    def test_physical_reopen_before_notice_does_not_release_a_blocked_drop(self):
        late_notice = seat_fault(950., 1040., 1080., 1120.)
        out = self.run_case(late_notice)
        trace = out["dispatch"]
        self.assertEqual(holder_at(trace["events"], "A", 1050.), "3#450")
        self.assertEqual(event(trace, "A:cast/drop_start")["time_s"], 1120.)

    def test_motion_faults_keep_empty_source_and_loaded_carrier(self):
        for fault, holder, stop in ((crane_fault(180., 260., 210., 280.), "bof/BOF_B", 205.),
                                    (crane_fault(), "3#450", 325.)):
            with self.subTest(fault=fault):
                out = self.run_case(fault)
                trace = out["dispatch"]
                pause, = out["interruptions"]
                self.assertEqual(pause["stop_s"], stop)
                self.assertEqual(pause["holder"], holder)
                self.assertEqual(holder_at(trace["events"], "A", fault.end_s + 5.), holder)
                self.assertEqual(pause["resume_s"], fault.clear_s)
                self.assertTrue(any(d["chosen_crane_id"] == "3#450" and d["now_s"] >= pause["ready_for_new_task_s"]
                                    for d in trace["decisions"]))

    def test_unannounced_repair_keeps_stationary_on_track_and_right_censors(self):
        out = self.run_case(crane_fault(clear=3100.))
        trace = out["dispatch"]
        pause, = out["interruptions"]
        self.assertIsNone(pause["resume_s"])
        self.assertEqual(out["recovery"]["censor_lower_s"], 2700.)
        self.assertIsNone(out["recovery"]["at_s"])
        self.assertEqual(holder_at(trace["events"], "A", 3000.), "3#450")
        self.assertTrue(any(s["mode"] == "fault_hold" and s["t1_s"] == 3000.
                            for s in trace["trajectories"]))

    def test_stopped_car_is_obstacle_in_independent_continuous_audit(self):
        out = self.run_case(crane_fault(clear=3100.))
        track = out["dispatch"]["trajectories"]
        stop = out["interruptions"][0]
        stationary = next(s for s in track if s["crane_id"] == "3#450" and s["mode"] == "fault_hold")
        other = [s for s in track if s["crane_id"] == "5#450"]
        x, _, _ = state_at(other, other[0]["x0"], 500.)
        approach = plan_move(self.profile, x, stop["stop_x_m"] + 8., 500.,
                             crane_id="5#450", mode="yield", gear="creep")
        pair = next(row for row in self.profile["clearance"]["adjacent_pairs"]
                    if (row["left_crane"], row["right_crane"]) == ("3#450", "5#450"))
        self.assertLess(min(row[0] for row in clearance_overlaps([stationary], approach)),
                        pair["min_distance_m"])

    def test_independent_audit_rejects_old_appointment_and_lost_claim(self):
        fault = seat_fault()
        out = self.run_case(fault)
        damaged = deepcopy(out["dispatch"])
        event(damaged, "A:cast/drop_start")["time_s"] = 1007.25
        with self.assertRaisesRegex(ValueError, "seat closure"):
            audit_physical(self.case, self.profile, self.tape, [fault], damaged,
                           out["fault_log"], out["interruptions"])
        fault_log = deepcopy(out["fault_log"])
        snap = next(row["before"] for row in fault_log if row["phase"] == "notice")
        snap["claims"]["seat/CC3"] = 0
        with self.assertRaisesRegex(ValueError, "capacity claim"):
            audit_physical(self.case, self.profile, self.tape, [fault], out["dispatch"],
                           fault_log, out["interruptions"])

    def test_future_repair_time_does_not_change_realized_prefix(self):
        a = self.run_case(crane_fault())
        b = self.run_case(crane_fault(end=600., clear=620.))
        for key, time_key in (("events", "time_s"), ("decisions", "now_s")):
            baseline, comparison = (out["dispatch"][key] for out in (a, b))
            self.assertEqual([row for row in baseline if row[time_key] < 420.],
                             [row for row in comparison if row[time_key] < 420.])


class HandoffTests(unittest.TestCase):
    def test_receipt_requires_known_readiness_and_conserves_ownership(self):
        out = controlled_handoff()
        self.assertEqual([row["admitted"] for row in out["attempts"]], [False, False, True])
        self.assertEqual(out["source_occupation"]["end_s"], 105.)
        self.assertEqual(out["receipt"]["to"], "SYN-RECEIVER")
        self.assertEqual(out["successor_eligible_s"], 120.)
        out["source_occupation"]["end_s"] = 85.
        with self.assertRaisesRegex(ValueError, "audited receipt"):
            audit_handoff(out)

    def test_missing_evidence_and_no_receipt_keep_blocked_paths(self):
        spec = controlled_handoff()["interface"]
        requested = {"source_holder": "SYN-ORIGIN", "ready_s": 80., "ready_visible_s": 100.,
                     "attempts_s": (30., 85.), "receipt_notice_lag_s": 15.}
        incomplete = synthetic_handoff(spec | {"holder_id": None}, **requested)
        self.assertEqual(incomplete["classification"], "blocked_by_input")
        out = synthetic_handoff(spec, **requested)
        self.assertIsNone(out["source_occupation"]["end_s"])
        self.assertIsNone(out["successor_eligible_s"])
