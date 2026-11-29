"""Regression checks for the nonproduction Q2 A2 stress scenarios."""

from argparse import Namespace
from copy import deepcopy
import gzip
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import q2_a2_synthetic as synthetic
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


class FormalArchiveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.configs = {s: case_and_profile(s) for s in synthetic.SCENARIOS}
        cls.fixtures = {}
        for scenario, (case, profile) in cls.configs.items():
            cls.fixtures[scenario] = []
            for replicate in (40, 41):
                tape, forecast = tape_and_forecast(case, replicate)
                cls.fixtures[scenario].append({
                    "replicate_id": replicate, "tape": tape, "tape_sha256": synthetic.digest(tape),
                    "results": {policy: simulate(case, profile, {}, tape, policy, forecasts=forecast)
                                for policy in STRATEGIES},
                })

    def setUp(self):
        self.archive = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(synthetic, "MAIN_REPLICATES", 2))
        self.config_path = self.archive / "configuration.json"
        self.config_path.write_text(json.dumps(synthetic.configuration(self.configs)), encoding="utf-8")
        for name, records in self.fixtures.items():
            self.write_group(name, records)

    def write_group(self, name, records):
        with gzip.open(self.archive / f"{name}_main.jsonl.gz", "wt", encoding="utf-8") as out:
            for record in records:
                out.write((record if isinstance(record, str) else json.dumps(record)) + "\n")

    def detail(self):
        return synthetic.detail_from_archive(self.archive, self.configs)

    def test_legal_archive_uses_both_groups_and_all_strategies(self):
        report = self.detail()
        self.assertEqual(set(report), {"S1", "S2"})
        for stats in report.values():
            self.assertEqual(stats["replicates"], 2)
            self.assertEqual(set(stats["scalar_policy"]), set(STRATEGIES))
            self.assertEqual(len(stats["paired"]), 3)

    def test_missing_or_extra_group(self):
        (self.archive / "S2_main.jsonl.gz").unlink()
        with self.assertRaisesRegex(ValueError, r"missing .*S2_main"):
            self.detail()
        self.write_group("S2", self.fixtures["S2"])
        self.write_group("S3", self.fixtures["S2"])
        with self.assertRaisesRegex(ValueError, r"extra .*S3_main"):
            self.detail()

    def test_missing_duplicate_and_invalid_id(self):
        first, second = self.fixtures["S1"]
        invalid = [([], "missing formal"), ([first], "missing formal"),
                   ([first, first], "duplicate formal")]
        invalid.extend(([first, second | {"replicate_id": rep}], "Invalid")
                       for rep in (39, 42, 40.0, "40", True, None))
        for records, message in invalid:
            with self.subTest(records=len(records), message=message):
                self.write_group("S1", records)
                with self.assertRaisesRegex(ValueError, message):
                    self.detail()

    def test_missing_extra_invalid_or_duplicate_strategy(self):
        first, second = self.fixtures["S1"]
        runs = first["results"]
        for invalid in ({p: runs[p] for p in STRATEGIES[1:]},
                        runs | {"unknown": runs["fcfs"]},
                        {p: runs[p] for p in STRATEGIES[1:]} | {"unknown": runs["fcfs"]},
                        list(runs)):
            with self.subTest(archive_shape=type(invalid), keys=list(invalid)):
                self.write_group("S1", [first | {"results": invalid}, second])
                with self.assertRaisesRegex(ValueError, "exactly the three frozen strategies"):
                    self.detail()
        duplicate = json.dumps(first).replace('"results": {', '"results": {"fcfs": null, ', 1)
        self.write_group("S1", [duplicate, second])
        with self.assertRaisesRegex(ValueError, "Duplicate.*'fcfs'"):
            self.detail()

    def test_malformed_result_does_not_enter_statistics(self):
        first, second = self.fixtures["S1"]
        metrics = first["results"]["fcfs"]["metrics"]
        for key, corrupt in (("tasks", []), ("decisions", {}), ("gap", {}),
                             ("metrics", {}), ("metrics", metrics | {"completed_ef": True}),
                             ("metrics", metrics | {"waiting_s": {}}),
                             ("metrics", {key: value for key, value in metrics.items() if key != "braking_s"}),
                             ("events", []), ("strategy", "tight_margin")):
            with self.subTest(key=key):
                damaged = deepcopy(first)
                damaged["results"]["fcfs"][key] = corrupt
                self.write_group("S1", [damaged, second])
                with self.assertRaisesRegex(ValueError, r"S1_main.jsonl.gz line 1:"):
                    self.detail()

    def test_configuration_and_frozen_tape_checks(self):
        first, second = self.fixtures["S1"]
        wrong_tape = first["tape"] | {"B:cast": 42.0}
        for changes in ({"tape": wrong_tape, "tape_sha256": synthetic.digest(wrong_tape)},
                        {"tape_sha256": "0" * 64}):
            with self.subTest(fields=changes.keys()):
                self.write_group("S1", [first | changes, second])
                with self.assertRaisesRegex(ValueError, "donor tape"):
                    self.detail()
        expected = synthetic.configuration(self.configs)
        self.config_path.write_text(json.dumps(expected | {"master_seed": 0}), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "another configuration"):
            self.detail()
        self.config_path.write_text('{"master_seed": 0, ' + json.dumps(expected)[1:], encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Duplicate.*'master_seed'"):
            self.detail()

    def test_missing_nested_fields_and_nonfinite_values(self):
        first, second = self.fixtures["S1"]
        for field in ("buffer_s", "parking_end_s"):
            damaged = deepcopy(first)
            del damaged["results"]["fcfs"]["decisions"][0]["candidates"][0][field]
            self.write_group("S1", [damaged, second])
            with self.assertRaisesRegex(ValueError, "malformed synthetic candidates"):
                self.detail()
        damaged = deepcopy(first)
        damaged["results"]["fcfs"]["tasks"][0]["reasons"] = {}
        self.write_group("S1", [damaged, second])
        with self.assertRaisesRegex(ValueError, "synthetic task reasons"):
            self.detail()
        damaged = deepcopy(first)
        damaged["results"]["fcfs"]["decisions"][0]["candidates"][0]["parking_end_s"] = float("nan")
        nonfinite = json.dumps(damaged)
        for number in ("NaN", "1e309"):
            self.write_group("S1", [nonfinite.replace("NaN", number), second])
            with self.assertRaisesRegex(ValueError, "Non-finite synthetic archive number"):
                self.detail()

    def test_relabelled_fifo_with_hidden_or_rescored_competitor_fails(self):
        first, second = self.fixtures["S1"]
        for change in ("delete", "rescore"):
            with self.subTest(change=change):
                row = deepcopy(first)
                renamed = deepcopy(row["results"]["fcfs"])
                renamed["strategy"] = "tight_margin"
                for decision in renamed["decisions"]:
                    decision["strategy"] = "tight_margin"
                    if len(decision["candidates"]) > 1:
                        chosen = next(option for option in decision["candidates"]
                                      if option["task_id"] == decision["chosen_task_id"])
                        if change == "delete":
                            decision["candidates"] = [chosen]
                        else:
                            chosen["margin_s"] = -1000000.0
                row["results"]["tight_margin"] = renamed
                self.write_group("S1", [row, second])
                with self.assertRaisesRegex(ValueError, "shared dispatch prefix"):
                    self.detail()

    def test_delivered_task_fields_and_exact_record_types(self):
        first, second = self.fixtures["S1"]
        for field in ("source", "receiver", "delivered_s"):
            with self.subTest(field=field):
                row = deepcopy(first)
                task = next(task for task in row["results"]["fcfs"]["tasks"] if task["drop_complete_s"] is not None)
                del task[field]
                self.write_group("S1", [row, second])
                with self.assertRaisesRegex(ValueError, "malformed synthetic delivered task"):
                    self.detail()
        for table, field, wrong_type in (("tasks", "required_in_ef_scope", 1),
                                          ("occupancy", "demand", True),
                                          ("occupancy", "retained_at_horizon", 1)):
            with self.subTest(field=field):
                row = deepcopy(first)
                row["results"]["fcfs"][table][0][field] = wrong_type
                self.write_group("S1", [row, second])
                with self.assertRaisesRegex(ValueError, r"Malformed synthetic (occupancy|task scope)"):
                    self.detail()
        row = deepcopy(first)
        row["results"]["fcfs"]["gap"]["ok"] = 1
        self.write_group("S1", [row, second])
        with self.assertRaisesRegex(ValueError, "Invalid synthetic clearance result"):
            self.detail()

    def test_generated_runs_allow_explicitly_unstarted_groups(self):
        (self.archive / "S2_main.jsonl.gz").unlink()
        self.assertEqual(set(synthetic.summarize_details(self.archive, self.configs, {"S1"})), {"S1"})
        with self.assertRaisesRegex(ValueError, r"missing .*S2_main"):
            self.detail()

    def test_separate_runner_modes_preserve_unstarted_semantics(self):
        stem = self.archive / "code/dispatch/q2_a2_synthetic.py"
        output_root = self.archive / "local/stage03_a_q2_a2"
        for mode in ("pilot_only", "sensitivity_only", "no_pilot_divergence"):
            with (
                self.subTest(mode=mode),
                patch.object(synthetic, "__file__", str(stem)),
                patch.object(synthetic, "protected_output", side_effect=lambda path: path),
                patch.object(synthetic, "experiment",
                             return_value={"differing_decisions": 0, "replicates": 40}) as run_experiment,
            ):
                args = Namespace(output=output_root / mode, detail_from=None,
                                 pilot_only=mode == "pilot_only", sensitivity_only=mode == "sensitivity_only")
                synthetic.run(args)
                self.assertEqual(run_experiment.call_count, 2)
                detail = args.output / "detail.json"
                if mode == "no_pilot_divergence":
                    self.assertEqual(json.loads(detail.read_text(encoding="utf-8")), {})
                else:
                    self.assertFalse(detail.exists())


if __name__ == "__main__":
    unittest.main()
