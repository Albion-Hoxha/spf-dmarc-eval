"""Ground truth for each task: SPF from pyspf (RFC 7208) over a mocked DNS zone,
DMARC alignment and policy per RFC 7489."""
import spf

ACTION_BY_POLICY = {"none": "accept", "quarantine": "quarantine", "reject": "reject"}


def make_lookup(zone):
    """Replacement for spf.DNSLookup that answers only from the task's zone.
    Names not in the zone behave like NXDOMAIN (empty answer)."""
    zone = {name.lower(): rrs for name, rrs in zone.items()}

    def lookup(name, qtype, strict=True, timeout=30):
        rrs = zone.get(name.lower().rstrip("."), {})
        out = []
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
    """DMARC records at _dmarc.<domain>; TXT records without v=DMARC1 are discarded."""
    txts = zone.get(("_dmarc." + domain).lower(), {}).get("TXT", [])
    return [t for t in txts if t.replace(" ", "").upper().startswith("V=DMARC1")]


def parse_dmarc(record):
    tags = {}
    for part in record.split(";"):
        if "=" in part:
            k, v = part.split("=", 1)
            tags[k.strip().lower()] = v.strip().lower()
    if tags.get("p") not in ACTION_BY_POLICY or tags.get("sp", "none") not in ACTION_BY_POLICY:
        raise ValueError(f"task uses an invalid DMARC p=/sp= tag: {record!r}")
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


def evaluate(task):
    zone, msg = task["dns"], task["email"]
    spf_res = spf_result(zone, msg["ip"], msg["mail_from"], msg["helo"])
    from_domain = msg["header_from"].split("@")[-1]
    tags, policy = dmarc_policy(zone, from_domain)
    if tags is None:
        return {"spf": spf_res, "dmarc": "none", "action": "accept"}

    mail_from_domain = msg["mail_from"].split("@")[-1]
    spf_ok = spf_res == "pass" and aligned(mail_from_domain, from_domain, tags.get("aspf", "r"))
    dkim_ok = any(
        sig["result"] == "pass" and aligned(sig["d"], from_domain, tags.get("adkim", "r"))
        for sig in msg.get("dkim", [])
    )
    if spf_ok or dkim_ok:
        return {"spf": spf_res, "dmarc": "pass", "action": "accept"}
    return {"spf": spf_res, "dmarc": "fail", "action": ACTION_BY_POLICY[policy]}
