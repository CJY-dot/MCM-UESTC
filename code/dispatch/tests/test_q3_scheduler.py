"""Q3 production entry, observation boundary, and inherited Q2 state."""

from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from q2_a2_synthetic import case_and_profile, tape_and_forecast
from q2_scheduler import simulate
from q3_scheduler import Fault, FaultDispatch, projected_state, reference_plan, run_q3


ROLLING = {"lookahead_s": 1800, "expanded_lookahead_s": 3600, "max_alternatives": 4, "max_steps": 5}


class Q3SchedulerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.case, cls.profile = case_and_profile("S2")
        cls.tape, cls.forecasts = tape_and_forecast(cls.case, 40)
        cls.reference = reference_plan(cls.case, cls.profile, cls.forecasts)

    def solve(self, faults=(), policy="C"):
        return run_q3(self.case, self.profile, self.tape, self.forecasts, faults, policy,
                      ROLLING, plan=self.reference)

    def test_fault_free_returns_exact_q2_in_every_arm(self):
        baseline = simulate(self.case, self.profile, {}, self.tape, "fcfs", forecasts=self.forecasts)
        for policy in ("A", "B", "C"):
            with self.subTest(policy=policy):
                self.assertEqual(self.solve(policy=policy)["dispatch"], baseline)

    def test_overlapping_root_gates_propagate_and_require_clear(self):
        faults = (Fault("earlier", "root_delay", "B:refine", 650, 770, 680, 900),
                  Fault("later", "root_delay", "B:refine", 720, 950, 750, 1000))
        out = self.solve(faults)
        log = out["dispatch"]["events"]
        released = [row["time_s"] for row in log if row["event_id"] == "B:refine/physical_release"]
        self.assertEqual(released, [950])
        self.assertEqual(out["audit"]["blocked_checks"], {"root_release": 1})
        self.assertIn("B:cast", out["affected_keys"])
        confirmed = [row["at_s"] for row in out["fault_log"] if row["phase"] == "clear"]
        self.assertEqual(confirmed, [900, 1000])
        if out["recovery"]["at_s"] is not None:
            self.assertGreaterEqual(out["recovery"]["at_s"], 1000)

    def test_service_gate_at_start_blocks_new_work_but_preserves_transport(self):
        normal = self.solve()["dispatch"]
        first_start = next(row for row in normal["events"] if row["event_id"] == "A:refine/refine_start")
        attack = first_start["time_s"]
        out = self.solve((Fault("lf", "service_gate", "LF1", attack, attack + 125,
                                attack + 50, attack + 175),))
        e0, e1 = (r["events"] for r in (normal, out["dispatch"]))
        self.assertEqual([r for r in e0 if r["time_s"] < attack], [r for r in e1 if r["time_s"] < attack])
        wall = next(row["before"] for row in out["fault_log"] if row["phase"] == "physical_begin")
        self.assertIn("A:refine", wall["active"])
        start = next(row["time_s"] for row in e1 if row["event_id"] == "A:refine/refine_start")
        self.assertAlmostEqual(start, attack + 125)
        self.assertEqual(out["audit"]["blocked_checks"]["service_start"], 1)
        self.assertEqual([r for r in e0 if r["event_id"] == "A:refine/drop_complete"],
                         [r for r in e1 if r["event_id"] == "A:refine/drop_complete"])

    def test_in_progress_service_is_nonpreemptive(self):
        normal = self.solve()["dispatch"]["events"]
        start = next(row["time_s"] for row in normal if row["event_id"] == "A:refine/refine_start")
        candidate = Fault("lf", "service_gate", "LF1", start + 1, start + 300, start + 2, start + 300)
        changed = self.solve((candidate,))["dispatch"]["events"]
        self.assertEqual([r for r in normal if r["event_id"] == "A:refine/refine_end"],
                         [r for r in changed if r["event_id"] == "A:refine/refine_end"])

    def test_forecast_state_does_not_inherit_private_completion_or_repair(self):
        def branch(repair, service_end):
            f = Fault("lf", "service_gate", "LF1", 10, repair, 20, repair + 20)
            engine = FaultDispatch(self.case, self.profile, self.tape, self.forecasts, (f,), "C",
                                   self.reference, ROLLING)
            engine.now = 80
            engine.known_open[f.fault_id] = f.kind, f.target
            engine.work["A:refine"] = "running"
            engine.unloaded["A:refine"] = {"service_start_s": 30}
            engine.schedule(service_end, "complete_service", "A:refine")
            return projected_state(engine)

        left, right = branch(300, 350), branch(900, 1200)
        self.assertEqual(left.queue, right.queue)
        self.assertEqual(left.closed_stations, right.closed_stations)
        self.assertEqual(left.tape, right.tape)
        self.assertIn((130, "complete_service", "A:refine"),
                      [(at, phase, task) for at, _, phase, task in left.queue])

    def test_arbitrary_future_recovery_does_not_change_visible_prefix(self):
        early, late = (self.solve((Fault("root", "root_delay", "B:refine", 650, end, 680, end + 30),))
                       for end in (950, 1800))
        for key, tick in (("events", "time_s"), ("decisions", "now_s")):
            a, b = (item["dispatch"][key] for item in (early, late))
            self.assertEqual([row for row in a if row[tick] < 950], [row for row in b if row[tick] < 950])

    def test_impact_closure_expands_through_two_shared_resources(self):
        case = deepcopy(self.case)
        case["tasks"] = [case["tasks"][0] | {"id": key, "origin": start, "destination": end,
                                             "plan_target_s": 1000, "previous_bof": None}
                         for key, start, end in (("direct", "BOF_B", "LF1"), ("intermediate", "LF1", "CC3"),
                                                 ("second_level", "CC3", "SLAG:2#"))]
        appointments = {"intermediate": {"time_s": 200, "drop_s": 400},
                        "second_level": {"time_s": 500, "drop_s": 900}}
        engine = FaultDispatch(case, self.profile, self.tape, self.forecasts, (), "B", appointments, ROLLING)
        self.assertEqual(engine.closure("root_delay", "direct"), {"direct", "intermediate", "second_level"})

    def test_time_and_target_gate_validation(self):
        with self.assertRaises(ValueError):
            Fault("bad", "root_delay", "B:refine", 650, 900, 600, 900)
        with self.assertRaises(ValueError):
            self.solve((Fault("bad", "root_delay", "B:cast", 650, 900, 700, 900),))
        with self.assertRaisesRegex(ValueError, "admitted EF service"):
            self.solve((Fault("bad", "service_gate", "external_unknown", 650, 900, 700, 900),))

    def test_repeated_input_produces_same_full_result_without_mutating_inputs(self):
        before = deepcopy((self.case, self.profile, self.tape, self.forecasts, self.reference))
        faults = (Fault("root", "root_delay", "B:refine", 650, 770, 680, 800),
                  Fault("lf", "service_gate", "LF1", 780, 1020, 870, 1050))
        self.assertEqual(self.solve(faults), self.solve(faults))
        self.assertEqual((self.case, self.profile, self.tape, self.forecasts, self.reference), before)


if __name__ == "__main__":
    unittest.main()
