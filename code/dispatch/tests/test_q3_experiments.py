"""Experiment boundary tests with temporary, non-production fixtures."""

import gzip
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from q3_experiments import (
    POLICIES, compact_distribution, compare_commonly_observed_waits, pre_notice_prefix,
    public_summary, read_replicates,
)


class RegisteredInputsTests(unittest.TestCase):
    def archive(self, path, ids):
        with gzip.open(path, "wt", encoding="utf-8") as out:
            for key in ids:
                out.write(json.dumps({"replicate_id": key}) + "\n")

    def test_archive_inventory_matches_keys_not_row_count(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "test.jsonl.gz"
            self.archive(path, (3, 1, 2))
            self.assertEqual(read_replicates(path, [2, 3], {1, 2, 3}),
                             {2: {"replicate_id": 2}, 3: {"replicate_id": 3}})
            for bad in ((1, 2, 2), (1, 3), (1, 2, 4), (True, 2, 3)):
                with self.subTest(ids=bad):
                    self.archive(path, bad)
                    with self.assertRaises(ValueError):
                        read_replicates(path, [2, 3], {1, 2, 3})

    def test_only_actual_motion_and_prior_decisions_enter_prefix(self):
        trials = {
            policy: {
                "events": [{"time_s": 1.0}, {"time_s": 3.0, "policy_specific": policy}],
                "decisions": [{"now_s": 2.0, "strategy": policy}, {"now_s": 3.0, "strategy": policy}],
                "trajectories": [{"t0_s": 1.0, "t1_s": 5.0, "x0": 4.0, "x1": 12.0,
                                  "v0": 0.0, "v1": 4.0, "a": 1.0}],
            }
            for policy in POLICIES
        }
        baseline = pre_notice_prefix(trials["A"], 3.0)
        self.assertEqual(baseline, pre_notice_prefix(trials["B"], 3.0))
        self.assertEqual(baseline[0], [{"time_s": 1.0}])
        self.assertEqual(baseline[1], [{"now_s": 2.0}])
        self.assertEqual((baseline[2][0]["x1"], baseline[2][0]["v1"]), (6.0, 2.0))
        trials["C"]["trajectories"][0]["a"] = 0.5
        self.assertNotEqual(baseline, pre_notice_prefix(trials["C"], 3.0))

    def test_censored_outcome_is_not_a_zero_recovery_time(self):
        self.assertEqual(compact_distribution([None, None]),
                         {"n": 0, "mean": None, "p50": None, "p90": None})
        self.assertEqual(compact_distribution([None, 10.0, 20.0])["mean"], 15.0)

    def test_paired_wait_uses_identical_completed_task_stages(self):
        def wait(task, phase, status, time):
            return {"task_id": task, "stage": phase, "status": status, "duration_s": time}

        observed = {policy: {"metrics": {}, "waits": [
            wait("shared", "pickup", "complete", length),
            wait("shared", "service", "censored" if policy == "A" else "complete", 50.0),
            wait(policy, "pickup", "complete", 71.0),
        ]} for policy, length in zip(POLICIES, (2.0, 5.0, 3.0), strict=True)}
        compare_commonly_observed_waits(observed)
        self.assertEqual([item["metrics"]["wait_common_complete_n"] for item in observed.values()],
                         [1, 1, 1])
        self.assertEqual([item["metrics"]["wait_common_complete_sum_s"] for item in observed.values()],
                         [2.0, 5.0, 3.0])

    def test_historical_release_omits_quantiles_and_singletons_in_nested_metrics(self):
        waits = {"complete_case": {"n": 1, "mean": 432.125, "p50": 432.125, "p90": 432.125}}
        paired = {"n": 2, "mean": 25.37, "p50": 25.37, "p90": 66.728, "higher_n": 1}
        group = {"supply_gap_proxy": waits, "paired_wait_s": paired}
        summary = {"groups": {"F1/Q1W07": group, "F3B/S2": group}}
        output = public_summary(summary, {"historical": {"windows": ["Q1W07"]}})
        historic = output["groups"]["F1/Q1W07"]
        self.assertEqual(historic["supply_gap_proxy"]["complete_case"], {"n": 1, "mean": None})
        self.assertEqual(historic["paired_wait_s"], {"n": 2, "mean": 25., "higher_n": 1})
        self.assertEqual(output["groups"]["F3B/S2"], group)


if __name__ == "__main__":
    unittest.main()
