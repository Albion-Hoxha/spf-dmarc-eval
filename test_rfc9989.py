"""DMARC policy discovery and alignment per RFC 9989 (May 2026, obsoletes RFC 7489).

Each case cites the section it comes from. The shipped tasks were run with a prompt
that names RFC 7489, so the last tests also show where the two standards agree and differ.
"""
import json
from pathlib import Path

from truth import dmarc_records, evaluate, org_domain_9989

TASKS = json.loads((Path(__file__).parent / "tasks.json").read_text(encoding="utf-8"))


def zone(**records):
    """zone(firma_com="p=reject") publishes that DMARC policy at _dmarc.firma.com."""
    return {"_dmarc." + name.replace("_", "."): {"TXT": ["v=DMARC1; " + tags]} for name, tags in records.items()}


def verdict(dns, header_from, standard="rfc9989", dkim=()):
    """(dmarc, action) for a message without SPF, signed by the given passing DKIM domains."""
    r = evaluate({"dns": dns, "email": {
        "ip": "192.0.2.77", "helo": "h.example.net", "mail_from": "a@bounce.example.net",
        "header_from": "a@" + header_from, "dkim": [{"d": d, "result": "pass"} for d in dkim]}}, standard)
    return r["dmarc"], r["action"]


def test_org_domain_is_the_record_with_fewest_labels():  # 4.10.2 rule 3, RFC example
    z = zone(mail_example_com="p=none", example_com="p=none")
    assert org_domain_9989(z, "a.mail.example.com") == "example.com"


def test_org_domain_stops_at_psd_n():  # 4.10.2 rule 1, RFC example
    z = zone(mail_example_com="p=none; psd=n", example_com="p=none")
    assert org_domain_9989(z, "a.mail.example.com") == "mail.example.com"


def test_org_domain_is_one_label_below_psd_y():  # 4.10.2 rule 2, RFC example
    assert org_domain_9989(zone(com="p=none; psd=y"), "a.mail.example.com") == "example.com"


def test_psd_y_at_the_starting_domain_is_its_own_org_domain():  # 4.10.2 rule 2 excludes the start
    assert org_domain_9989(zone(gov_example="p=none; psd=y"), "gov.example") == "gov.example"


def test_org_domain_without_records_is_the_domain_itself():  # 4.10.2, last rule
    assert org_domain_9989({}, "A.Mail.Example.com") == "a.mail.example.com"


def test_long_names_jump_to_seven_labels():  # 4.10 step 4
    long = "a.b.c.d.e.f.g.h.i.j.mail.example.com"
    assert org_domain_9989(zone(h_i_j_mail_example_com="p=none"), long) == "h.i.j.mail.example.com"
    assert org_domain_9989(zone(f_g_h_i_j_mail_example_com="p=none"), long) == long  # 8 labels: never queried
    assert org_domain_9989(zone(b_c_d_e_f_g_com="p=none"), "a.b.c.d.e.f.g.com") == "b.c.d.e.f.g.com"  # exactly 8


def test_author_domain_record_uses_p():  # 4.10.1
    z = zone(eu_firma_com="p=quarantine; sp=reject", firma_com="p=reject; sp=none")
    assert verdict(z, "eu.firma.com") == ("fail", "quarantine")


def test_intermediate_record_is_seen_but_not_selected():  # 4.10.1 with 4.10.2 rule 3 (task H06)
    z = zone(eu_firma_com="p=quarantine", firma_com="p=reject; sp=none")
    assert verdict(z, "mail.eu.firma.com") == ("fail", "accept")


def test_intermediate_record_with_psd_n_is_selected():  # differs from RFC 7489
    z = zone(eu_firma_com="p=quarantine; psd=n", firma_com="p=reject; sp=none")
    assert verdict(z, "mail.eu.firma.com") == ("fail", "quarantine")
    assert verdict(z, "mail.eu.firma.com", "rfc7489") == ("fail", "accept")


def test_only_an_intermediate_record():  # differs from RFC 7489
    z = zone(eu_firma_com="p=reject")
    assert verdict(z, "mail.eu.firma.com") == ("fail", "reject")
    assert verdict(z, "mail.eu.firma.com", "rfc7489") == ("none", "accept")


def test_duplicate_author_records_are_discarded_and_the_walk_continues():  # 4.10 steps 2, 6; differs
    z = zone(firma_com="p=reject")
    z["_dmarc.eu.firma.com"] = {"TXT": ["v=DMARC1; p=none", "v=DMARC1; p=quarantine"]}
    assert verdict(z, "eu.firma.com") == ("fail", "reject")
    assert verdict(z, "eu.firma.com", "rfc7489") == ("none", "accept")


def test_psd_policy_applies_when_org_domain_has_no_record():  # 4.10.1, lowest preference
    z = zone(gov_example="p=none; sp=reject; psd=y")
    z["agency.gov.example"] = {"A": ["192.0.2.1"]}
    assert verdict(z, "agency.gov.example") == ("fail", "reject")


def test_np_applies_only_to_non_existent_subdomains():  # 4.7 np, 3.2.13
    z = zone(firma_com="p=none; sp=quarantine; np=reject")
    z["real.firma.com"] = {"A": ["192.0.2.1"]}
    z["host.ent.firma.com"] = {"A": ["192.0.2.2"]}
    assert verdict(z, "ghost.firma.com") == ("fail", "reject")
    assert verdict(z, "real.firma.com") == ("fail", "quarantine")
    assert verdict(z, "ent.firma.com") == ("fail", "quarantine")  # has a name below it: NODATA, not NXDOMAIN
    assert verdict(z, "firma.com") == ("fail", "accept")
    assert verdict(z, "ghost.firma.com", "rfc7489") == ("fail", "quarantine")


def test_np_falls_back_to_sp_then_p():  # 4.7 np
    assert verdict(zone(firma_com="p=reject; sp=quarantine"), "ghost.firma.com") == ("fail", "quarantine")
    assert verdict(zone(firma_com="p=reject"), "ghost.firma.com") == ("fail", "reject")


def test_t_y_lowers_the_policy_one_level():  # 4.7 t
    assert verdict(zone(firma_com="p=reject; t=y"), "firma.com") == ("fail", "quarantine")
    assert verdict(zone(firma_com="p=quarantine; t=y"), "firma.com") == ("fail", "accept")
    assert verdict(zone(firma_com="p=none; t=y"), "firma.com") == ("fail", "accept")
    assert verdict(zone(firma_com="p=reject; t=n"), "firma.com") == ("fail", "reject")
    assert verdict(zone(firma_com="p=reject; t=y"), "firma.com", "rfc7489") == ("fail", "reject")


def test_relaxed_alignment_compares_org_domains():  # 4.10.2
    z = zone(firma_com="p=reject")
    assert verdict(z, "a.firma.com", dkim=["b.firma.com"]) == ("pass", "accept")
    assert verdict(z, "firma.com", dkim=["firma.com.evil.net"]) == ("fail", "reject")


def test_psd_n_separates_domains_for_alignment():  # 4.10.2; differs from RFC 7489
    z = zone(eu_firma_com="p=reject; psd=n", firma_com="p=reject")
    assert verdict(z, "mail.eu.firma.com", dkim=["firma.com"]) == ("fail", "reject")
    assert verdict(z, "mail.eu.firma.com", "rfc7489", dkim=["firma.com"]) == ("pass", "accept")


def test_strict_alignment_needs_the_same_name():  # 4.10.2
    z = zone(firma_com="p=reject; adkim=s")
    assert verdict(z, "firma.com", dkim=["mail.firma.com"]) == ("fail", "reject")
    assert verdict(z, "firma.com", dkim=["FIRMA.com"]) == ("pass", "accept")


def test_version_tag_must_be_exact():  # 4.7 v: first tag, case-sensitive value, both standards
    for bad in ("v=DMARC10; p=reject", "v=dmarc1; p=reject", "p=reject; v=DMARC1"):
        assert dmarc_records({"_dmarc.firma.com": {"TXT": [bad]}}, "firma.com") == [], bad
    for good in ("v=DMARC1; p=reject", "v = DMARC1 ;p=reject"):
        assert dmarc_records({"_dmarc.firma.com": {"TXT": [good]}}, "firma.com") == [good], good


def test_dns_names_are_case_insensitive():  # RFC 4343, both standards
    z = {"_DMARC.Firma.com": {"TXT": ["v=DMARC1; p=reject"]}}
    assert verdict(z, "firma.com") == verdict(z, "firma.com", "rfc7489") == ("fail", "reject")


def test_unknown_standard_is_rejected():
    try:
        evaluate(TASKS[0], "rfc0000")
    except ValueError:
        return
    raise AssertionError("evaluate accepted an unknown standard")


def test_every_task_has_the_same_answer_under_both_standards():
    for t in TASKS + json.loads((Path(__file__).parent / "variants.json").read_text(encoding="utf-8")):
        assert evaluate(t, "rfc7489") == evaluate(t, "rfc9989") == t["expected"], t["id"]


if __name__ == "__main__":
    tests = [f for name, f in list(globals().items()) if name.startswith("test_")]
    for f in tests:
        f()
    print(f"OK: {len(tests)} RFC 9989 tests")
