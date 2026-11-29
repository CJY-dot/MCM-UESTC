"""Regression checks for the nonproduction Q2 A2 stress scenarios."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from q2_a2_synthetic import case_and_profile, executed, tape_and_forecast, verify
from q2_scheduler import STRATEGIES, simulate


class SyntheticTests(unittest.TestCase):
    def test_one_shared_crane_and_two_verified_choices(self):
        case, profile = case_and_profile("S1")
        tape, forecast = tape_and_forecast(case, 40)
        paths = {}
        for policy in STRATEGIES:
            run = simulate(case, profile, {}, tape, policy, forecasts=forecast)
            verify(case, {"profile": profile, "settings": {"strict": False}}, run, tape)
            decision = next(d for d in run["decisions"]
                            if len({o["task_id"] for o in d["candidates"]}) > 1)
            self.assertEqual({o["task_id"] for o in decision["candidates"]}, {"A:return", "B:cast"})
            self.assertEqual({o["crane_id"] for o in decision["candidates"]}, {"3#450"})
            paths[policy] = executed(run)
        self.assertNotEqual(paths["fcfs"], paths["tight_margin"])
        self.assertEqual(paths["tight_margin"], paths["quantile_buffer"])

    def test_horizon_only_and_order_independent_tapes(self):
        s1, p1 = case_and_profile("S1")
        s2, p2 = case_and_profile("S2")
        self.assertEqual(p1, p2)
        self.assertEqual(s1["tasks"], s2["tasks"])
        self.assertGreater(s1["horizon_s"], s2["horizon_s"])
        reps = (539, 40, 83)
        forward = {rep: tape_and_forecast(s1, rep) for rep in reps}
        reverse = {rep: tape_and_forecast(s2, rep) for rep in reversed(reps)}
        self.assertEqual(forward, reverse)
        self.assertTrue(all(d > 0 for tape, _ in forward.values() for d in tape.values()))


if __name__ == "__main__":
    unittest.main()
