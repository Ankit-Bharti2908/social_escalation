from __future__ import annotations

from app.spine.extract_ids import extract_identifiers, looks_placeholder


def _kinds(idents) -> set[str]:
    return {i.kind for i in idents}


def test_structured_phone_is_trusted():
    idents = extract_identifiers("no number in text", contact_number="9130195075")
    phones = [i for i in idents if i.kind == "phone"]
    assert phones and phones[0].value == "9130195075" and phones[0].confidence >= 0.9


def test_claim_is_keyword_anchored():
    idents = extract_identifiers("my health claim 3021434 is pending 10 days")
    claims = [i for i in idents if i.kind == "claim"]
    assert claims and claims[0].value == "3021434"


def test_email_and_phone_in_free_text():
    idents = extract_identifiers("reach me at john.doe@gmail.com or 9876543210")
    assert {"email", "phone"} <= _kinds(idents)


def test_marketing_copy_yields_no_false_identifier():
    idents = extract_identifiers("Get a 5 Lac health plan @Rs. 373/Month https://t.co/abc")
    assert not ({"phone", "claim", "policy", "email"} & _kinds(idents))


def test_insurer_tag_and_regulator():
    idents = extract_identifiers("@TATAAIGIndia this is wrongful denial, escalating to IRDAI")
    assert "insurer_tag" in _kinds(idents)
    assert "regulator" in _kinds(idents)


def test_brand_handle_is_not_an_insurer_tag():
    idents = extract_identifiers("@policybazaar please help me")
    assert "insurer_tag" not in _kinds(idents)


def test_brand_name_does_not_become_a_policy_id():
    # "PolicyBazaar" must not yield a policy identifier; a real numeric policy must.
    idents = extract_identifiers("PolicyBazaar Health claim under policy 51574426")
    policies = [i for i in idents if i.kind == "policy"]
    assert policies and policies[0].value == "51574426"
    assert all(p.value != "Bazaar" for p in policies)


def test_placeholder_detection():
    assert looks_placeholder("Facebook User", None) is True
    assert looks_placeholder("Nikhil Srivastav", None) is False
    assert looks_placeholder(None, None) is True
