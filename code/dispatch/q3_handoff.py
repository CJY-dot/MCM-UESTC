"""An interface-level external handoff witness and a production evidence gate."""

from math import isfinite


REQUIRED = ("handoff_id", "ef_station_id", "readiness_event_id", "receipt_or_release_event_id",
            "holder_id", "source_status")
PENDING_STAGES = {"transfer_truck_receipt_release", "repair_and_return"}


def external_evidence_boundary(sidecar):
    """Report missing evidence without inventing an eligible external resource."""
    stages = [row for row in sidecar["boundaries"] if row["stage"] in PENDING_STAGES]
    if {row["stage"] for row in stages} != PENDING_STAGES or any(
        row["source_status"] != "pending" or row["hard_release"] is not None
        or row["handoff_capacity"] is not None for row in stages
    ):
        raise ValueError("External evidence has changed; validate its authorization before using this result.")
    return {"classification": "blocked_by_input", "stages": sorted(PENDING_STAGES),
            "needed_fields": list(REQUIRED), "additional_evidence":
            ["authorized interface and capacity", "source occupancy and holder release",
             "actual and observable clocks of readiness, receipt and release", "eligible next EF leg"]}


def synthetic_handoff(interface, *, source_holder, ready_s, ready_visible_s,
                      attempts_s, receipt_notice_lag_s):
    """Demonstrate a capacity-one external interface using synthetic identifiers."""
    if any(not interface.get(field) for field in REQUIRED):
        return {"classification": "blocked_by_input",
                "needed_fields": [field for field in REQUIRED if not interface.get(field)]}
    identifiers = [source_holder, *(interface[key] for key in REQUIRED if key != "source_status")]
    if (interface["source_status"] != "assumed"
            or not all(isinstance(value, str) and value.startswith("SYN-") for value in identifiers)
            or source_holder == interface["holder_id"]):
        raise ValueError("This witness only accepts an explicitly synthetic, distinct two-holder interface.")
    attempts_s = tuple(attempts_s)
    times = (ready_s, ready_visible_s, receipt_notice_lag_s, *attempts_s)
    if any(type(value) not in (float, int) or not isfinite(value) or value < 0 for value in times):
        raise ValueError("Handoff times must be finite nonnegative seconds.")
    if ready_visible_s < ready_s:
        raise ValueError("Handoff readiness cannot become visible before physical readiness.")
    attempts = sorted(attempts_s)
    received = next((at for at in attempts if at >= ready_visible_s), None)
    result = {"label": "INJECTED SCENARIO / SYNTHETIC INTERFACE", "interface": dict(interface),
              "readiness": {"event_id": interface["readiness_event_id"], "time_s": ready_s,
                            "visible_at_s": ready_visible_s},
              "attempts": [{"time_s": at, "admitted": at == received} for at in dict.fromkeys(attempts)
                           if received is None or at <= received],
              "receipt": None, "source_occupation": {"holder": source_holder, "start_s": 0., "end_s": received},
              "successor_eligible_s": None}
    if received is not None:
        result["receipt"] = {"event_id": interface["receipt_or_release_event_id"], "time_s": received,
                             "visible_at_s": received + receipt_notice_lag_s,
                             "from": source_holder, "to": interface["holder_id"]}
        result["successor_eligible_s"] = received + receipt_notice_lag_s
    audit_handoff(result)
    return result


def audit_handoff(result):
    """Reconcile the source interval, receiver ownership, and the downstream clock."""
    interface = result["interface"]
    ready, receipt = result["readiness"], result["receipt"]
    holds, attempts = result["source_occupation"], result["attempts"]
    if ready["visible_at_s"] < ready["time_s"] or ready["event_id"] != interface["readiness_event_id"]:
        raise ValueError("Invalid synthetic readiness evidence.")
    candidate = next((row["time_s"] for row in attempts if row["time_s"] >= ready["visible_at_s"]), None)
    if [row["time_s"] for row in attempts if row["admitted"]] != ([candidate] if candidate is not None else []):
        raise ValueError("Handoff admitted without physical and observable readiness.")
    if candidate is None:
        if receipt is not None or holds["end_s"] is not None or result["successor_eligible_s"] is not None:
            raise ValueError("Unreceived handoff released the original occupation or enabled a successor.")
    elif (receipt is None or receipt["time_s"] != candidate or receipt["time_s"] != holds["end_s"]
          or receipt["from"] != holds["holder"] or receipt["to"] != interface["holder_id"]
          or receipt["from"] == receipt["to"] or receipt["visible_at_s"] < receipt["time_s"]
          or receipt["event_id"] != interface["receipt_or_release_event_id"]
          or result["successor_eligible_s"] != receipt["visible_at_s"]):
        raise ValueError("External holder or release does not follow the audited receipt.")


def controlled_handoff():
    return synthetic_handoff(
        {"handoff_id": "SYN-HANDOFF", "ef_station_id": "SYN-EF", "readiness_event_id": "SYN-READY",
         "receipt_or_release_event_id": "SYN-RECEIPT", "holder_id": "SYN-RECEIVER", "source_status": "assumed"},
        source_holder="SYN-ORIGIN", ready_s=80., ready_visible_s=100.,
        attempts_s=(30., 85., 105.), receipt_notice_lag_s=15.,
    )
