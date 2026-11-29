"""Check deadline accounting in the Q2-A2 evidence audit."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from q2_a2_evidence import deadline_outcome, plan_ledger


class EvidenceTests(unittest.TestCase):
    def test_cutoff_does_not_turn_missing_into_observed_lateness(self):
        self.assertEqual(deadline_outcome(20, False, None, 100), "unmapped")
        self.assertEqual(deadline_outcome(20, True, None, 100), "no_event_by_cutoff")
        self.assertEqual(deadline_outcome(20, True, 110, 100), "no_event_by_cutoff")
        self.assertEqual(deadline_outcome(20, True, 21, 100), "observed_late")
        self.assertEqual(deadline_outcome(20, True, 20, 100), "ontime")
        self.assertEqual(deadline_outcome(120, True, None, 100), "not_due")
        self.assertEqual(deadline_outcome(None, True, None, 100), "no_unique_plan_time")

    def test_ledger_keeps_unmapped_heat_and_ignores_actual_events(self):
        case = {"tasks": [
            {"id": "T1", "heat": "H1", "service": {
                "kind": "cast", "not_before_s": 20, "duration_s": 10,
            }},
            {"id": "T2", "heat": "H2", "service": {"kind": "refine"}},
        ]}
        rows = []
        for heat, start, end in (("H1", 120, 130), ("H2", 140, 145)):
            rows.extend({"heat_id": heat, "campaign": "C", "event": role,
                         "record_type": "plan", "event_status": "canonical", "time_s": str(ts)}
                        for role, ts in (("plan_bof_end", 100), ("plan_cast_start", start),
                                         ("plan_cast_end", end)))
        rows.append(rows[-1] | {"record_type": "actual", "time_s": "1400"})
        _, milestones = plan_ledger(rows, case)
        self.assertEqual(milestones, [
            (("H1", "C", "casting", "supply_start", 20), "T1"),
            (("H1", "C", "casting", "supply_end", 30), "T1"),
            (("H2", "C", "casting", "supply_start", 40), None),
            (("H2", "C", "casting", "supply_end", 45), None),
        ])


if __name__ == "__main__":
    unittest.main()
