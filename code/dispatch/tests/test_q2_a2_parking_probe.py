"""Controlled witness for the parking-envelope search boundary."""

import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "code/dispatch"))

from q2_a2_parking_probe import synthetic_tail


class ParkingEnvelopeTests(unittest.TestCase):
    def test_confirmed_synthetic_alternative_with_continuous_safety(self):
        source = json.loads((ROOT / "stages/03_implementation/B/q2_parameter_pack.json").read_text(
            encoding="utf-8"))
        report = synthetic_tail(source)
        old, witness = report["g0"], report["wider_envelope_witness"]
        self.assertEqual(old["metrics"]["completed_ef"], 0)
        self.assertEqual(witness["metrics"]["completed_ef"], 1)
        self.assertTrue(witness["gap"]["ok"])
        self.assertIn(witness["tasks"][0]["parking_position_m"], report["profile"]["parking_positions_m"])


if __name__ == "__main__":
    unittest.main()
