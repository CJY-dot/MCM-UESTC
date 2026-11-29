"""Run the Q3 audit independently on positive replays and altered evidence."""

from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from q2_a2_synthetic import case_and_profile, tape_and_forecast
from q2_scheduler import Dispatch
from q3_audit import audit_dispatch, classify_case, gate_intervals, replay_case
from q3_scheduler import Fault, reference_plan, run_q3

ROLLING = {"lookahead_s": 1800, "expanded_lookahead_s": 3600, "max_alternatives": 4, "max_steps": 5}


class AuditTests(unittest.TestCase):
    def test_gate_audit_rejects_start_during_unavailability(self):
        case, profile = case_and_profile("S2")
        tape, forecasts = tape_and_forecast(case, 40)
        unchanged = Dispatch(case, profile, forecasts, tape, "fcfs", False).run()
        fault = Fault("g", "service_gate", "LF1", 400, 500, 440, 550)
        with self.assertRaisesRegex(ValueError, "inside a physical gate"):
            replay_case(case, unchanged, gate_intervals([fault]))
        gated = run_q3(case, profile, tape, forecasts, [fault], "C", ROLLING)
        starts = [row["time_s"] for row in gated["dispatch"]["events"] if row["event_type"] == "refine_start"]
        self.assertEqual(starts[0], fault.end_s)
        self.assertTrue(gated["audit"]["full_track_coverage"])

    def test_motion_snapshot_and_announced_information_are_replayed(self):
        case, profile = case_and_profile("S2")
        tape, forecasts = tape_and_forecast(case, 40)
        plan = reference_plan(case, profile, forecasts)
        fault = Fault("g", "service_gate", "LF1", 300, 500, 350, 550)
        run = run_q3(case, profile, tape, forecasts, [fault], "C", ROLLING, plan=plan)
        self.assertEqual(run["audit"]["checked_fault_batches"], 4)

        def replay(log):
            return audit_dispatch(case, profile, tape, [fault], plan, run["dispatch"],
                                  log, run["affected_keys"], run["commitment_locks"])

        with self.subTest("position jumps at the failure cut"):
            corrupted = deepcopy(run["fault_log"])
            corrupted[0]["after"]["cranes"]["3#450"]["x"] += 1
            with self.assertRaisesRegex(ValueError, "invents motion"):
                replay(corrupted)
        with self.subTest("future announcement leaks into the physical cut"):
            corrupted = deepcopy(run["fault_log"])
            corrupted[0]["after"]["known_open"] = {"g": ("service_gate", "LF1")}
            with self.assertRaisesRegex(ValueError, "incorrect fault information"):
                replay(corrupted)
        with self.subTest("clear announcement silently dropped"):
            with self.assertRaisesRegex(ValueError, "missing, duplicate or out-of-order"):
                replay(run["fault_log"][:-1])
        for field, forged in (("claims", {"refine/LF1": 99}), ("locked_operations", {}),
                              ("stage_progress", {"A:return": "running"})):
            with self.subTest(field=field):
                corrupted = deepcopy(run["fault_log"])
                corrupted[0]["after"][field] = forged
                with self.assertRaisesRegex(ValueError, "snapshot"):
                    replay(corrupted)
        corrupted = deepcopy(run["fault_log"])
        corrupted[0]["after"]["cranes"]["3#450"]["gear"] = "invalid"
        with self.assertRaisesRegex(ValueError, "path or crane phase"):
            replay(corrupted)
        corrupted = deepcopy(run["fault_log"])
        corrupted[0]["after"]["cranes"]["3#450"]["a"] = 999
        with self.assertRaisesRegex(ValueError, "path or crane phase"):
            replay(corrupted)

    def test_zero_commitment_snapshot_cannot_claim_real_future_tracks(self):
        case, profile = case_and_profile("S2")
        tape, forecasts = tape_and_forecast(case, 40)
        plan = reference_plan(case, profile, forecasts)
        fault = Fault("g", "service_gate", "LF1", 10, 11, 10, 11)
        run = run_q3(case, profile, tape, forecasts, [fault], "C", ROLLING, plan=plan)
        log = deepcopy(run["fault_log"])
        early = next(segment for segment in run["dispatch"]["trajectories"]
                     if segment["crane_id"] == "3#450")
        for entry in log:
            if entry["at_s"] == 10:
                for snap in (entry["before"], entry["after"]):
                    self.assertEqual(snap["commitment_count"], 0)
                    snap["locked_tracks"]["3#450"] = [early]
                    snap["locked_until_s"]["3#450"] = early["t1_s"]
        with self.assertRaisesRegex(ValueError, "outside its commitment prefix"):
            audit_dispatch(case, profile, tape, [fault], plan, run["dispatch"], log,
                           run["affected_keys"], run["commitment_locks"])

    def test_touching_root_gates_and_missing_clear_censor_recovery(self):
        case, profile = case_and_profile("S2")
        tape, forecasts = tape_and_forecast(case, 40)
        faults = [Fault("first", "root_delay", "B:refine", 650, 770, 670, 800),
                  Fault("second", "root_delay", "B:refine", 770, 850, 790, 3100)]
        run = run_q3(case, profile, tape, forecasts, faults, "C", ROLLING)
        release = next(row["time_s"] for row in run["dispatch"]["events"]
                       if row["task_id"] == "B:refine" and row["event_type"] == "physical_release")
        self.assertEqual(release, 850)
        self.assertIsNone(run["recovery"]["elapsed_s"])
        self.assertEqual(run["recovery"]["unconfirmed_faults_n"], 1)
        self.assertEqual(run["recovery"]["censor_lower_s"], 2350)

    def test_late_witness_and_hard_impossibility_are_distinguished(self):
        case, profile = case_and_profile("S1")
        tape, forecasts = tape_and_forecast(case, 40)
        fault = Fault("x", "root_delay", "B:refine", 650, 1850, 650, 1850)
        soft = run_q3(case, profile, tape, forecasts, [fault], "C", ROLLING)
        self.assertEqual(soft["classification"], "necessary_delay_with_witness")
        self.assertEqual(soft["certificates"][0]["shortfall_lower_s"], 165)
        self.assertIsNotNone(soft["recovery"]["at_s"])

        cast = next(task for task in case["tasks"] if task["id"] == "B:cast")
        cast["delivery_window"]["hard_latest_s"] = cast["plan_target_s"]
        hard = run_q3(case, profile, tape, forecasts, [fault], "C", ROLLING)
        self.assertEqual(hard["classification"], "physically_infeasible")
        self.assertEqual(hard["certificates"][0]["deadline_type"], "hard_delivery")
        self.assertIsNone(hard["recovery"]["at_s"])

    def test_strict_or_late_witness_needs_window_targets_and_recovered_handoffs(self):
        fault = [Fault("x", "root_delay", "affected", 2, 4, 2, 4)]
        changes = {"count": 0}
        required = {"affected", "unfinished_required"}
        result = {"horizon_s": 20, "tasks": [
            {"task_id": "elsewhere", "required_in_ef_scope": True, "plan_target_s": 5, "drop_complete_s": 10},
            {"task_id": "affected", "required_in_ef_scope": True, "plan_target_s": 10, "drop_complete_s": 9},
            {"task_id": "unfinished_required", "required_in_ef_scope": True, "plan_target_s": None,
             "drop_complete_s": 10},
        ]}
        self.assertEqual(classify_case(fault, result, required, [], changes, {"at_s": 15}), "search_undetermined")
        result["tasks"][1]["drop_complete_s"] = 11
        self.assertEqual(classify_case(fault, result, required, [{"deadline_type": "plan_delivery"}],
                                       changes, {"at_s": None}), "search_undetermined")


if __name__ == "__main__":
    unittest.main()
