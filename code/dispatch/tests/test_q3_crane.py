"""Stage 02 analytical controls and Q3 bounded crane-outage negatives."""

from dataclasses import replace
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from q2_motion import hold_segment, plan_move, state_at, validate_motion
from q3_crane import Load, Outage, _profile, barrier_certificate, controlled_witnesses, loaded_outage


class ControlledWitnessTests(unittest.TestCase):
    def test_stage02_stationary_barrier_and_control(self):
        report = controlled_witnesses(include_paths=True)["stationary_barrier"]
        self.assertEqual(report["status"], "physical_infeasibility")
        self.assertEqual(report["certificate"]["bound_m"], 42.)
        self.assertEqual(report["comparison"]["delivery_s"], 12.)
        self.assertEqual(report["comparison"]["clearance"]["min_gap"], 10.)
        self.assertEqual(len(report["comparison"]["paths"]), 5)

    def test_barrier_requires_persistence_and_exclusive_eligibility(self):
        profile = _profile(4., 2., 8., [60.])
        kwargs = {"actor": "C2", "target_m": 60., "stopped_crane": "C3", "stopped_x_m": 50.,
                  "occupied_through_s": 20., "deadline_s": 15., "authorized_cranes": ("C2",),
                  "no_bypass_or_transfer": True}
        self.assertEqual(barrier_certificate(profile, **kwargs)["status"], "physical_infeasibility")
        for changed in ({"occupied_through_s": 14.}, {"authorized_cranes": ("C2", "C4")},
                        {"no_bypass_or_transfer": False}, {"target_m": 42.}):
            with self.subTest(changed=changed):
                self.assertEqual(barrier_certificate(profile, **(kwargs | changed))["status"],
                                 "search_unresolved")

    def test_stage02_bad_gap_is_interior(self):
        report = controlled_witnesses()["interior_clearance_negative"]
        self.assertFalse(report["ok"])
        self.assertEqual(report["endpoint_gaps_m"], [10., 10.])
        self.assertEqual((report["min_gap"], report["time_s"], report["threshold"]), (8., 1., 9.))

    def test_aggregate_safe_for_json_publication(self):
        report = controlled_witnesses()
        self.assertNotIn("paths", report["moving_loaded_outage"])
        self.assertNotIn("paths", report["stationary_barrier"]["comparison"])
        self.assertEqual(report["label"], "INJECTED SCENARIO")
        self.assertTrue(json.dumps(report, allow_nan=False))


class LoadedOutageTests(unittest.TestCase):
    def setUp(self):
        self.profile = _profile(3., 1., 5., [26.])
        self.initial = dict(zip(self.profile["crane_order"], (0., 10., 35., 55., 75.)))
        self.load = Load("SYN-T1", "SYN-L1", 330., "loaded", ("C2",), 10., 26., 0., "RX",
                         plan_target_s=12.)
        self.nominal = {crane: [] for crane in self.initial}
        self.nominal["C2"] = plan_move(self.profile, 10., 26., 0., "loaded", crane_id="C2",
                                       task_id=self.load.task_id, ladle_id=self.load.ladle_id)
        self.outage = Outage(2., 2., 1., 1., 8., 9.)

    def run_outage(self, *, outage=None, load=None, horizon=20.):
        return loaded_outage(self.profile, self.initial, self.nominal, "C2", load or self.load,
                             outage or self.outage, horizon, followup_pickups=(("SYN-T2", 15.),))

    def test_loaded_carrier_freezes_prefix_brakes_and_rejoins_after_authorized_delivery(self):
        report = self.run_outage()
        self.assertTrue(report["trajectory_verified"])
        self.assertEqual(report["status"], "lateness_required")
        self.assertEqual(report["trigger"], {"time_s": 2., "x_m": 12., "v_m_s": 2., "holder": "C2"})
        self.assertEqual(report["stop_candidate"], {"time_s": 5., "x_m": 16., "v_m_s": 0.})
        self.assertAlmostEqual(report["delivery_s"], 46 / 3)
        self.assertAlmostEqual(report["certificate"]["minimum_delay_s"], 10 / 3)
        self.assertEqual(report["followup_pickups"][0]["status"], "invalidated")
        path = report["paths"]["C2"]
        self.assertEqual(report["prefix_frozen_segments"], 1)
        for t in (0., .2, .9, 1.8):
            self.assertEqual(state_at(path, 10., t), state_at(self.nominal["C2"], 10., t))
        self.assertEqual([r["mode"] for r in path[1:4]], ["fault_reaction", "fault_brake", "fault_hold"])
        self.assertEqual((path[3]["t0_s"], path[3]["t1_s"]), (5., 9.))
        for row in path:
            if row["t0_s"] < report["delivery_s"]:
                self.assertEqual((row["task_id"], row["ladle_id"], row["load_state"]),
                                 ("SYN-T1", "SYN-L1", "loaded"))
        self.assertEqual(report["holder_at_horizon"], "RX")
        self.assertEqual(len(report["paths"]), 5)
        self.assertTrue(all(track[-1]["t1_s"] == 20. for track in report["paths"].values()))
        gap = validate_motion(self.profile, report["paths"], initial_positions=self.initial, horizon_s=20.)
        self.assertAlmostEqual(gap["min_gap"], 9.)

    def test_unannounced_recovery_preserves_load_and_never_resumes(self):
        outage = replace(self.outage, notice_s=4., confirmation_s=None)
        report = self.run_outage(outage=outage)
        self.assertTrue(report["trajectory_verified"])
        self.assertEqual(report["status"], "search_unresolved")
        self.assertEqual(report["holder_at_horizon"], "C2")
        self.assertIsNone(report["delivery_s"])
        self.assertEqual(report["paths"]["C2"][-1]["mode"], "fault_hold")
        self.assertEqual(report["paths"]["C2"][-1]["t1_s"], 20.)
        self.assertTrue(all(e["event"] not in {"resume_movement", "drop_complete"} for e in report["events"]))
        self.assertEqual(next(e for e in report["events"] if e["event"] == "physical_fault")["visible_at_s"], 4.)

    def test_hard_deadline_keeps_safe_holding_and_refuses_late_delivery(self):
        for hard in (0., 12.):
            with self.subTest(hard=hard):
                report = self.run_outage(load=replace(self.load, hard_latest_s=hard))
                self.assertEqual(report["status"], "physical_infeasibility")
                self.assertIsNone(report["delivery_s"])
                self.assertEqual(report["holder_at_horizon"], "C2")
                self.assertTrue(report["trajectory_verified"])
                self.assertAlmostEqual(report["certificate"]["earliest_delivery_s"], 46 / 3)

    def test_invalid_sweep_does_not_export_unsafe_witness(self):
        outage = replace(self.outage, reaction_s=9., repair_s=13., confirmation_s=14.)
        report = self.run_outage(outage=outage)
        self.assertEqual(report["status"], "search_unresolved")
        self.assertFalse(report["trajectory_verified"])
        self.assertIsNone(report["paths"])
        self.assertIn("Continuous adjacent-crane gap", report["reason"])
        self.assertNotIn("stationary_after_fault", [e["event"] for e in report["events"]])

    def test_ineligible_mass_bad_acknowledgment_and_wrong_ladle_are_rejected(self):
        for load in (replace(self.load, mass_t=451.), replace(self.load, authorized_cranes=("C3",)),
                     replace(self.load, ladle_id="WRONG")):
            with self.subTest(load=load), self.assertRaises(ValueError):
                self.run_outage(load=load)
        with self.assertRaisesRegex(ValueError, "permission"):
            self.run_outage(outage=replace(self.outage, confirmation_s=7.))

    def test_braking_longer_than_observed_horizon_has_no_safe_verified_witness(self):
        outage = replace(self.outage, reaction_s=6., brake_m_s2=.3)
        report = self.run_outage(outage=outage, horizon=10.)
        self.assertEqual(report["status"], "search_unresolved")
        self.assertIsNone(report["paths"])
        self.assertFalse(report["trajectory_verified"])

    def test_receiver_readiness_carries_load_through_wait_and_parking_delays_rejoin(self):
        self.profile["parking_positions_m"] = [28.]
        report = self.run_outage(load=replace(self.load, receiver_ready_s=16., drop_operation_s=1.),
                                  horizon=22.)
        self.assertEqual(report["delivery_s"], 17.)
        self.assertGreater(report["rejoin_s"], 17.)
        hold = next(row for row in report["paths"]["C2"] if row["mode"] == "wait_drop")
        self.assertEqual((hold["t1_s"], hold["ladle_id"], hold["x1"]), (16., "SYN-L1", 26.))
        drop = next(row for row in report["paths"]["C2"] if row["mode"] == "drop")
        self.assertEqual((drop["t0_s"], drop["t1_s"], drop["ladle_id"]), (16., 17., "SYN-L1"))
        post = next(row for row in report["paths"]["C2"] if row["t0_s"] == 17.)
        self.assertEqual((post["mode"], post["load_state"], post["ladle_id"]), ("yield", "no_load", None))
        self.assertEqual(post["gear"], "creep")

    def test_downstream_neighbor_cannot_pick_the_same_ladle_during_outage(self):
        self.profile["parking_positions_m"] = [10., 38.]
        row = next(crane for crane in self.profile["crane_catalog"] if crane["crane_id"] == "C3")
        row.update(dispatch_candidate=True, capacity_t=450)
        arrival = self.nominal["C2"][-1]["t1_s"]
        self.nominal["C2"] += plan_move(self.profile, 26., 10., arrival, gear="creep",
                                        crane_id="C2", mode="yield")
        self.nominal["C3"] = [hold_segment(0., 15., 35., crane_id="C3")]
        self.nominal["C3"] += plan_move(self.profile, 35., 26., 15., crane_id="C3", task_id="SYN-T2")
        pickup = self.nominal["C3"][-1]["t1_s"]
        self.nominal["C3"] += plan_move(self.profile, 26., 38., pickup, "loaded", crane_id="C3",
                                        task_id="SYN-T2", ladle_id=self.load.ladle_id)
        report = self.run_outage(outage=replace(self.outage, confirmation_s=None), horizon=45.)
        self.assertEqual(report["dependent_cranes"], ["C3"])
        self.assertFalse(report["trajectory_verified"])
        self.assertIsNone(report["paths"])


if __name__ == "__main__":
    unittest.main()
