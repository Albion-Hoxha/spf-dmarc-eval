"""Ground truth for each task: SPF from pyspf (RFC 7208) over a mocked DNS zone,
DMARC alignment and policy per RFC 7489, or per RFC 9989, which replaced it in May 2026.
RFC 7489 is the default because the recorded runs used a prompt that names it."""
import re

import spf

ACTION_BY_POLICY = {"none": "accept", "quarantine": "quarantine", "reject": "reject"}


def make_lookup(zone):
    """Replacement for spf.DNSLookup that answers only from the task's zone.
    Names not in the zone behave like NXDOMAIN (empty answer)."""
    zone = {name.lower(): rrs for name, rrs in zone.items()}

    def lookup(name, qtype, strict=True, timeout=30):
        rrs = zone.get(name.lower().rstrip("."), {})
        out = []
        if "CNAME" in rrs:  # an alias has no other records; pyspf follows it
            return [((name, "CNAME"), target) for target in rrs["CNAME"]]
        for value in rrs.get(qtype, []):
            if qtype in ("TXT", "SPF"):
                value = [value.encode()]
            elif qtype == "MX":
                value = (value[0], value[1])
            out.append(((name, qtype), value))
        return out

    return lookup


def spf_result(zone, ip, mail_from, helo):
    spf.DNSLookup = make_lookup(zone)
    result, _expl = spf.check2(i=ip, s=mail_from, h=helo)
    return result


def org_domain(domain):
    # shortcut: last two labels; every task domain sits under a single-label TLD
    # (.com/.example/.net). Upgrade to the Public Suffix List for real-world domains.
    return ".".join(domain.lower().split(".")[-2:])


def aligned(auth_domain, from_domain, mode):
    a, f = auth_domain.lower(), from_domain.lower()
    return a == f if mode == "s" else org_domain(a) == org_domain(f)


def dmarc_records(zone, domain):
    """DMARC records at _dmarc.<domain>; TXT records that do not start with
    exactly v=DMARC1 are discarded (the value is case-sensitive)."""
    owner = ("_dmarc." + domain).lower()
    txts = next((rrs for name, rrs in zone.items() if name.lower() == owner), {}).get("TXT", [])
    return [t for t in txts if re.match(r"[vV]\s*=\s*DMARC1\s*(;|$)", t)]


def parse_dmarc(record):
    tags = {}
    for part in record.split(";"):
        if "=" in part:
            k, v = part.split("=", 1)
            tags[k.strip().lower()] = v.strip().lower()
    if tags.get("p") not in ACTION_BY_POLICY or any(tags.get(t, "none") not in ACTION_BY_POLICY for t in ("sp", "np")):
        raise ValueError(f"task uses an invalid DMARC p=/sp=/np= tag: {record!r}")
    return tags


def dmarc_policy(zone, from_domain):
    """Policy discovery per RFC 7489 6.6.3: the From domain, and only if that set is
    empty the organizational domain (no walk through intermediate labels). Zero or
    several records at the chosen name means DMARC is not applied. sp= applies when
    the record came from the organizational domain and the From domain is a subdomain."""
    records = dmarc_records(zone, from_domain)
    from_org = False
    if not records and org_domain(from_domain) != from_domain.lower():
        records, from_org = dmarc_records(zone, org_domain(from_domain)), True
    if len(records) != 1:
        return None, None
    tags = parse_dmarc(records[0])
    return tags, tags.get("sp", tags["p"]) if from_org else tags["p"]


def tree_walk(zone, domain):
    """RFC 9989 4.10: (name, tags) of every valid record from the domain up to the TLD,
    longest name first. Names with several records count as having none."""
    labels = domain.lower().split(".")
    parents = labels[1:] if len(labels) < 8 else labels[-7:]
    found = []
    for name in [domain.lower()] + [".".join(parents[i:]) for i in range(len(parents))]:
        records = dmarc_records(zone, name)
        if len(records) == 1:
            tags = parse_dmarc(records[0])
            found.append((name, tags))
            if tags.get("psd") in ("y", "n"):
                break
    return found


def org_domain_9989(zone, domain):
    """RFC 9989 4.10.2: psd=n marks the organizational domain, psd=y the name above it;
    otherwise it is the shortest name with a record, or the domain itself without any."""
    domain = domain.lower()
    found = tree_walk(zone, domain)
    if not found:
        return domain
    name, tags = found[-1]  # the walk stops at psd=, so only the last record can carry it
    if tags.get("psd") == "y":  # at the starting name itself this slice returns the whole domain
        return ".".join(domain.split(".")[-(name.count(".") + 2):])
    return name


def exists(zone, domain):
    """False only for NXDOMAIN: a name also exists when there are names below it (RFC 8020)."""
    return any(name.lower() == domain or name.lower().endswith("." + domain) for name in zone)


def dmarc_policy_9989(zone, from_domain):
    """RFC 9989 4.10.1: the record of the From domain, else of its organizational domain,
    else of the public suffix domain. t=y lowers the policy by one level (4.7)."""
    from_domain = from_domain.lower()
    records = dict(tree_walk(zone, from_domain))
    if not records:
        return None, None
    if from_domain in records:
        tags = records[from_domain]
        policy = tags["p"]
    else:
        # an organizational domain without a record means the walk ended at the PSD above it
        tags = records.get(org_domain_9989(zone, from_domain)) or list(records.values())[-1]
        policy = tags.get("sp", tags["p"])
        if not exists(zone, from_domain):
            policy = tags.get("np", policy)
    if tags.get("t") == "y":
        policy = {"reject": "quarantine"}.get(policy, "none")
    return tags, policy


def aligned_9989(zone, auth_domain, from_domain, mode):
    a, f = auth_domain.lower(), from_domain.lower()
    return a == f or (mode != "s" and org_domain_9989(zone, a) == org_domain_9989(zone, f))


def evaluate(task, standard="rfc7489"):
    if standard not in ("rfc7489", "rfc9989"):
        raise ValueError(f"unknown DMARC standard {standard!r}")
    new = standard == "rfc9989"
    zone, msg = task["dns"], task["email"]
    spf_res = spf_result(zone, msg["ip"], msg["mail_from"], msg["helo"])
    from_domain = msg["header_from"].split("@")[-1]
    tags, policy = (dmarc_policy_9989 if new else dmarc_policy)(zone, from_domain)
    if tags is None:
        return {"spf": spf_res, "dmarc": "none", "action": "accept"}

    def is_aligned(domain, mode):
        return aligned_9989(zone, domain, from_domain, mode) if new else aligned(domain, from_domain, mode)

    mail_from_domain = msg["mail_from"].split("@")[-1]
    spf_ok = spf_res == "pass" and is_aligned(mail_from_domain, tags.get("aspf", "r"))
    dkim_ok = any(sig["result"] == "pass" and is_aligned(sig["d"], tags.get("adkim", "r"))
                  for sig in msg.get("dkim", []))
    if spf_ok or dkim_ok:
        return {"spf": spf_res, "dmarc": "pass", "action": "accept"}
    return {"spf": spf_res, "dmarc": "fail", "action": ACTION_BY_POLICY[policy]}
