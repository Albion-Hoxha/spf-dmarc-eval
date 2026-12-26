"""Run the official RFC 7208 test suite against pyspf through this project's DNS mock.

third_party/rfc7208-tests.yml is unmodified (see third_party/README.md). Cases that
expect a temperror are skipped: a task zone is complete by definition and cannot time out.
"""
from pathlib import Path

import yaml

from truth import spf_result

SUITE = Path(__file__).parent / "third_party" / "rfc7208-tests.yml"


def to_zone(zonedata):
    """Suite zone data in the format of tasks.json. As the suite requires, SPF records
    are copied to TXT unless the name lists TXT itself; 'NONE' means no such record."""
    zone = {}
    for name, records in zonedata.items():
        rrs = zone.setdefault(name, {})
        pairs = [kv for r in records if isinstance(r, dict) for kv in r.items()]
        has_txt = any(t == "TXT" for t, _ in pairs)
        for t, v in pairs:
            if t == "SPF":
                if has_txt:
                    continue
                t = "TXT"
            if v == "NONE":
                continue
            rrs.setdefault(t, []).append("".join(v) if t == "TXT" and isinstance(v, list) else v)
    return zone


def run_suite():
    passed, skipped, failed = 0, [], []
    for scenario in yaml.safe_load_all(SUITE.read_text(encoding="utf-8")):
        zone = to_zone(scenario["zonedata"])
        for name, t in scenario["tests"].items():
            want = t["result"] if isinstance(t["result"], list) else [t["result"]]
            if "temperror" in want:
                skipped.append(name)
                continue
            got = spf_result(zone, t["host"], t["mailfrom"], t["helo"])
            if got in want:
                passed += 1
            else:
                failed.append(f"{scenario['description']} / {name} (RFC 7208 {t['spec']}): got {got}, want {want}")
    return passed, skipped, failed


def test_official_suite():
    passed, skipped, failed = run_suite()
    assert not failed, "\n".join(failed)
    assert passed > 100, f"only {passed} cases ran"


if __name__ == "__main__":
    passed, skipped, failed = run_suite()
    print("\n".join(failed))
    print(f"{passed} passed, {len(failed)} failed, {len(skipped)} skipped (DNS timeouts)")
    raise SystemExit(bool(failed))
