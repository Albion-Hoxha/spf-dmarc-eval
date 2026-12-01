"""Write variants.json: two meaning-preserving rewrites of every task.

v1 shuffles the order of DNS records. v2 also renames every domain and permutes the
three documentation IP blocks (all prefixes are /24 or longer, so CIDR relations hold).
The correct answer must not change; the engine recomputes it and this script refuses
to write a variant whose answer differs from the original.
"""
import json
import random
import re
from pathlib import Path

from truth import evaluate

ROOT = Path(__file__).parent
DOMAINS = {"firma.com": "novatek.com", "esp-mailer.net": "sendwave.net", "crm-cloud.net": "salesbase.net",
           "helpdesk-app.net": "ticketly.net", "invoice-saas.net": "billhub.net", "old-provider.net": "legacymail.net",
           "unknown-host.net": "randomhost.net", "dmarc-vendor.net": "reportly.net"}
IP_BLOCKS = {"192.0.2.": "198.51.100.", "198.51.100.": "203.0.113.", "203.0.113.": "192.0.2."}
DOMAIN_RE = re.compile(r"(?<![\w-])(" + "|".join(re.escape(d) for d in DOMAINS) + r")(?![\w-])")
IP_RE = re.compile(r"(?<![\d.])(" + "|".join(re.escape(b) for b in IP_BLOCKS) + r")")


def shuffled(task, rng):
    t = json.loads(json.dumps(task))
    names = list(t["dns"].items())
    rng.shuffle(names)
    t["dns"] = dict(names)
    return t


def renamed(task):
    text = json.dumps(task)
    text = DOMAIN_RE.sub(lambda m: DOMAINS[m.group(1)], text)
    text = IP_RE.sub(lambda m: IP_BLOCKS[m.group(1)], text)
    return json.loads(text)


def main():
    rng = random.Random(2026)
    tasks = json.loads((ROOT / "tasks.json").read_text(encoding="utf-8"))
    out = []
    for task in tasks:
        for tag, variant in (("v1", shuffled(task, rng)), ("v2", shuffled(renamed(task), rng))):
            variant["id"], variant["variant_of"] = f"{task['id']}__{tag}", task["id"]
            got = evaluate(variant)
            if got != task["expected"]:
                raise SystemExit(f"{variant['id']}: answer changed to {got}, expected {task['expected']}")
            variant["expected"] = got
            out.append(variant)
    leftover = [d for d in DOMAINS if d in json.dumps([v for v in out if v["id"].endswith("v2")])]
    assert not leftover, f"domains not renamed: {leftover}"
    (ROOT / "variants.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {len(out)} variants; every answer matches its original")


if __name__ == "__main__":
    main()
