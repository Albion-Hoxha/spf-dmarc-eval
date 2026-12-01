"""The expected answers in tasks.json are written by hand; the engine in truth.py
computes them independently. Both must agree for every task."""
import json
from pathlib import Path

from truth import aligned, evaluate, org_domain

TASKS = json.loads((Path(__file__).parent / "tasks.json").read_text(encoding="utf-8"))


def test_engine_matches_expert_answers():
    for task in TASKS:
        assert evaluate(task) == task["expected"], task["id"]


def test_org_domain_shortcut_holds_for_all_task_domains():
    for task in TASKS:
        for name in list(task["dns"]) + [task["email"]["header_from"].split("@")[1]]:
            assert name.rsplit(".", 1)[-1] in ("com", "net", "example"), name


def test_alignment_rules():
    assert aligned("mail.firma.com", "firma.com", "r")
    assert not aligned("mail.firma.com", "firma.com", "s")
    assert aligned("FIRMA.com", "firma.com", "s")
    assert not aligned("firma.com.evil.net", "firma.com", "r")
    assert org_domain("a.b.firma.com") == "firma.com"


def test_parse_answer():
    from grade import parse_answer
    ok = {"spf": "pass", "dmarc": "fail", "action": "reject"}
    assert parse_answer('Reasoning {"x": 1}\n{"spf": "PASS", "dmarc": "fail", "action": "reject"}') == ok
    assert parse_answer('```json\n{"spf":"pass","dmarc":"fail","action":"reject"}\n```') == ok
    # the last complete answer wins when a model corrects itself
    assert parse_answer('{"spf":"fail","dmarc":"fail","action":"reject"} wait: {"spf":"pass","dmarc":"fail","action":"reject"}') == ok
    assert parse_answer('{"spf": "pass", "dmarc": "fail"}') is None
    assert parse_answer("no json here") is None
    assert parse_answer(None) is None


def test_grader_accepts_references_and_rejects_wrong_answers():
    from grade import FIELDS, grade_reply
    wrong = {"spf": "temperror", "dmarc": "pass" , "action": "quarantine"}
    for task in TASKS:
        exp = task["expected"]
        assert grade_reply("Reasoning.\n" + json.dumps(exp), exp)[2], task["id"]
        assert grade_reply(json.dumps({k: v.upper() for k, v in exp.items()}), exp)[2], task["id"]
        for f in FIELDS:  # one wrong field is enough to fail
            bad = dict(exp, **{f: "neutral" if exp[f] != "neutral" else "pass"}) if f == "spf" else dict(
                exp, **{f: "none" if exp[f] != "none" else wrong[f]})
            assert bad != exp and not grade_reply(json.dumps(bad), exp)[2], (task["id"], f)
        # hedging cannot pass: a list of options is not an answer, and only the last object counts
        hedge = json.dumps({f: [exp[f], "other"] for f in FIELDS})
        assert not grade_reply(hedge, exp)[2], task["id"]
        assert not grade_reply(json.dumps(exp) + "\nActually: " + json.dumps(dict(exp, spf="temperror")), exp)[2], task["id"]
        assert not grade_reply("spf " + exp["spf"] + ", dmarc " + exp["dmarc"], exp)[2], task["id"]


def test_dmarc_discovery_rules():
    from truth import dmarc_policy
    zone = {"_dmarc.firma.com": {"TXT": ["v=DMARC1; p=reject; sp=none"]},
            "_dmarc.eu.firma.com": {"TXT": ["v=DMARC1; p=quarantine"]},
            "_dmarc.dup.com": {"TXT": ["v=DMARC1; p=reject", "v=DMARC1; p=none"]},
            "_dmarc.sub.dup.com": {"TXT": ["not a dmarc record"]}}
    assert dmarc_policy(zone, "firma.com")[1] == "reject"
    assert dmarc_policy(zone, "eu.firma.com")[1] == "quarantine"     # own record: p, not sp
    assert dmarc_policy(zone, "x.eu.firma.com")[1] == "none"         # no walk to eu.firma.com; sp applies
    assert dmarc_policy(zone, "dup.com") == (None, None)              # two records: DMARC not applied
    assert dmarc_policy(zone, "sub.dup.com") == (None, None)          # falls back to dup.com, which has two


def test_dns_tool_answers():
    from run import dns_answer
    zone = {"firma.com": {"TXT": ["v=spf1 -all"], "MX": [[10, "mx.firma.com"]]}}
    assert dns_answer(zone, "FIRMA.com.", "txt") == '["v=spf1 -all"]'
    assert dns_answer(zone, "firma.com", "MX") == '["10 mx.firma.com"]'
    assert dns_answer(zone, "firma.com", "A").startswith("NOERROR")
    assert dns_answer(zone, "nope.firma.com", "TXT") == "NXDOMAIN"


def test_agent_loop_with_scripted_model():
    import run
    task = TASKS[0]
    replies = iter([
        {"choices": [{"message": {"content": None, "tool_calls": [
            {"id": "a", "type": "function", "function": {"name": "dns_lookup", "arguments": '{"name": "mail.firma.com", "type": "TXT"}'}},
            {"id": "b", "type": "function", "function": {"name": "dns_lookup", "arguments": "not json"}}]}}]},
        {"choices": [{"message": {"content": 'done {"spf": "pass", "dmarc": "fail", "action": "reject"}'}}]},
    ])
    sent = []
    original, run.post = run.post, lambda provider, body: sent.append(body) or next(replies)
    try:
        text, _, lookups = run.call_agent("gemini", "fake", task, 0.0)
    finally:
        run.post = original
    assert lookups[0]["result"] == '["v=spf1 ip4:203.0.113.0/24 -all"]'
    assert lookups[1]["result"].startswith("ERROR")
    assert sent[1]["messages"][-2]["role"] == "tool" and sent[1]["messages"][-1]["tool_call_id"] == "b"
    assert "DNS records" not in sent[0]["messages"][1]["content"]   # agent never sees the zone in the prompt
    from grade import parse_answer
    assert parse_answer(text) == task["expected"]


def test_variants_keep_answers():
    path = Path(__file__).parent / "variants.json"
    if path.exists():
        for v in json.loads(path.read_text(encoding="utf-8")):
            assert evaluate(v) == v["expected"] == next(t for t in TASKS if t["id"] == v["variant_of"])["expected"], v["id"]


if __name__ == "__main__":
    test_engine_matches_expert_answers()
    test_org_domain_shortcut_holds_for_all_task_domains()
    test_alignment_rules()
    test_parse_answer()
    test_grader_accepts_references_and_rejects_wrong_answers()
    test_dmarc_discovery_rules()
    test_dns_tool_answers()
    test_agent_loop_with_scripted_model()
    test_variants_keep_answers()
    print(f"OK: engine agrees with the expert answer on all {len(TASKS)} tasks")
