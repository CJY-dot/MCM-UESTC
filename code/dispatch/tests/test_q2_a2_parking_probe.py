"""Controlled witness and frozen archive coverage for the parking probe."""

from collections import Counter
import gzip
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "code/dispatch"))

import q2_a2_parking_probe as parking
import q2_metric_supplement as metrics


class ParkingEnvelopeTests(unittest.TestCase):
    def test_confirmed_synthetic_alternative_with_continuous_safety(self):
        source = json.loads((ROOT / "stages/03_implementation/B/q2_parameter_pack.json").read_text(
            encoding="utf-8"))
        report = parking.synthetic_tail(source)
        old, witness = report["g0"], report["wider_envelope_witness"]
        self.assertEqual(old["metrics"]["completed_ef"], 0)
        self.assertEqual(witness["metrics"]["completed_ef"], 1)
        self.assertTrue(witness["gap"]["ok"])
        self.assertIn(witness["tasks"][0]["parking_position_m"], report["profile"]["parking_positions_m"])


class ArchiveCoverageTests(unittest.TestCase):
    def setUp(self):
        self.archive = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(parking, "ARCHIVE", self.archive))
        self.forecast = self.enterContext(patch.object(parking, "forecast_map", return_value={}))
        self.replayed = []
        self.enterContext(patch.object(parking, "EnvelopeProbe", side_effect=self.probe))
        self.save("summary.json", {})
        for window in metrics.WINDOWS:
            self.save(f"{window}_case.json", {"window": window})
            for condition in metrics.COUNTS:
                folder = f"{window}/{condition}"
                self.save(f"{folder}/settings.json", {
                    "profile": {"condition": condition},
                    "settings": {"quantile": "p90", "override_lf1": None, "strict": False},
                })
                self.save(f"{folder}/paired.json", {})
                self.write_replicates(folder, (*parking.REPLICATES, 8))
        self.enterContext(patch.object(metrics, "SOURCE_DIGEST"))
        self.sign_fixture()

    def save(self, name, value):
        path = self.archive / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value), encoding="utf-8")

    def write_replicates(self, folder, ids):
        with gzip.open(self.archive / folder / "replicates.jsonl.gz", "wt", encoding="utf-8") as out:
            for rep in ids:
                row = {"replicate_id": rep, "durations_s": rep, "strategies": {"fcfs": rep}}
                out.write(json.dumps(row) + "\n")

    def sign_fixture(self):
        manifest = self.archive / "manifest.json"
        outputs = {p.relative_to(self.archive).as_posix(): metrics.sha(p)
                   for p in self.archive.rglob("*") if p.is_file() and p != manifest}
        self.save("manifest.json", {"outputs": outputs})
        metrics.SOURCE_DIGEST = metrics.sha(manifest)

    def probe(self, case, profile, forecast, tape, strategy, strict):
        self.replayed.append((case["window"], profile["condition"], tape))
        return FakeReplay(tape)

    def scan(self):
        return parking.scan({"calibration": {"model_selection": {}}, "policy_parameters": {}})

    def test_all_288_unique_keys_and_legal_unselected_id(self):
        report = self.scan()
        expected = {(w, c, r) for w in metrics.WINDOWS for c in metrics.COUNTS for r in parking.REPLICATES}
        self.assertEqual(report["compared"], 288)
        self.assertEqual(Counter(self.replayed), Counter(expected))

    def test_missing_member_before_replay(self):
        (self.archive / "Q1W01/main/settings.json").unlink()
        with self.assertRaisesRegex(ValueError, "inventory"):
            self.scan()
        self.forecast.assert_not_called()

    def test_fingerprint_mismatch_before_replay(self):
        self.save("Q1W01/main/settings.json", {})
        with self.assertRaisesRegex(ValueError, "member.*fingerprint"):
            self.scan()
        self.forecast.assert_not_called()

    def test_invalid_window_or_condition_before_replay(self):
        for path in ("Q1W99/main/settings.json", "Q1W01/unknown/settings.json"):
            with self.subTest(path=path):
                self.save(path, {})
                self.sign_fixture()
                with self.assertRaisesRegex(ValueError, "inventory"):
                    self.scan()
                (self.archive / path).unlink()
        self.forecast.assert_not_called()

    def test_missing_or_replaced_key(self):
        for extra, message in (((), "Missing"), ((0,), "duplicate")):
            with self.subTest(extra=extra):
                self.write_replicates("Q1W01/main", (*parking.REPLICATES[:-1], *extra))
                self.sign_fixture()
                with self.assertRaisesRegex(ValueError, message):
                    self.scan()

    def test_out_of_range_or_non_integer_id(self):
        for invalid_id in (-1, 200, True, 1.0, "1", None):
            with self.subTest(replicate=invalid_id):
                self.write_replicates("Q1W07/scale_low", (*parking.REPLICATES, invalid_id))
                self.sign_fixture()
                with self.assertRaisesRegex(ValueError, "Invalid G0 replicate ID"):
                    self.scan()


class FakeReplay:
    attempts = {"direct:accepted": 1}
    possible_additions = []

    def __init__(self, archived_result):
        self.archived_result = archived_result

    def run(self):
        return self.archived_result


if __name__ == "__main__":
    unittest.main()
