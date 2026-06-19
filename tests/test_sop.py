from __future__ import annotations

from sop.loader import load_sops, retrieve_sop


def test_all_sops_load_and_validate():
    sops = load_sops()
    assert len(sops) == 6
    # every SLA step declares the two fields whose gap is checked
    for sop in sops.values():
        for step in sop["steps"]:
            if step.get("sla_hours") is not None:
                assert step.get("start_field") and step.get("end_field")


def test_retrieve_by_sub_issue_is_most_specific():
    sop = retrieve_sop("health", "claim_delay", "claim_intimation_delay")
    assert sop["sop_id"] == "health-claims-intimation"
    sop2 = retrieve_sop("health", "cashless", "cashless_denial")
    assert sop2["sop_id"] == "health-cashless"


def test_retrieve_falls_back_to_issue_type():
    sop = retrieve_sop("health", "issuance", None)
    assert sop["sop_id"] == "health-issuance"


def test_product_filter_blocks_non_health():
    assert retrieve_sop("motor", "claim_delay", "claim_intimation_delay") is None


def test_has_pb_ops_sla_step():
    # the breach-detection target: a PB-ops step with an SLA in claims intimation
    sop = retrieve_sop("health", "claim_delay", "claim_intimation_delay")
    pb_sla = [s for s in sop["steps"] if s["actor"] == "PB-ops" and s.get("sla_hours")]
    assert pb_sla
