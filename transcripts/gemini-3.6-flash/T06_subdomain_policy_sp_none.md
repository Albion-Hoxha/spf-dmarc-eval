# T06_subdomain_policy_sp_none / gemini:gemini-3.6-flash / trial 1

Result: PASS
Graded answer: {"spf": "none", "dmarc": "fail", "action": "accept"}
Expected: {"spf": "none", "dmarc": "fail", "action": "accept"}
Why this task is hard: The From domain is a subdomain with no own DMARC record, so the organizational record's sp=none applies, not p=reject.

## System prompt

You are an email authentication expert. You evaluate SPF (RFC 7208) and DMARC (RFC 7489) exactly as a standards-compliant receiving mail server would.

Assumptions:
- The DNS records listed are the complete DNS data. Any name or record type not listed does not exist (NXDOMAIN / no records).
- SPF is evaluated for the MAIL FROM identity with the given connecting IP, and the receiver enforces the processing limits of RFC 7208 section 4.6.4.
- DKIM results are already verified and given to you as final.
- The receiver's action is decided only by DMARC: it applies the published policy exactly as written (no local overrides, pct is 100 unless stated). SPF or DKIM results alone never cause rejection or quarantine, so with no applicable DMARC policy the message is accepted.

Answer fields:
- "spf": one of "pass", "fail", "softfail", "neutral", "none", "permerror", "temperror"
- "dmarc": "pass", "fail", or "none" (none = no applicable DMARC record)
- "action": "accept", "quarantine", or "reject"

Explain your reasoning briefly, then end your reply with one line that contains only the JSON object, for example:
{"spf": "pass", "dmarc": "pass", "action": "accept"}

## User prompt

DNS records:
  firma.com.  TXT  "v=spf1 ip4:203.0.113.0/24 -all"
  _dmarc.firma.com.  TXT  "v=DMARC1; p=reject; sp=none"

Incoming message:
  Connecting IP: 192.0.2.66
  HELO: mailer.unknown-host.net
  MAIL FROM: <invoices@billing.firma.com>
  Header From: <invoices@billing.firma.com>
  DKIM: no DKIM signature

What are the SPF result, the DMARC result, and the receiver's action?

## Model reply

1. **SPF Evaluation**: The `MAIL FROM` domain is `billing.firma.com`. There are no SPF records published for `billing.firma.com`, resulting in an SPF result of `none`.
2. **DKIM Evaluation**: There is no DKIM signature present.
3. **DMARC Evaluation**: The `Header From` domain is `billing.firma.com`. DMARC looks for `_dmarc.billing.firma.com`, which does not exist, so it falls back to the organizational domain's record at `_dmarc.firma.com` (`v=DMARC1; p=reject; sp=none`). Neither SPF nor DKIM passes in alignment, so DMARC fails (`fail`). However, the policy explicitly specified for subdomains (`sp=none`) dictates that the receiver should take no restrictive action.
4. **Action**: `accept` (per `sp=none`).

{"spf": "none", "dmarc": "fail", "action": "accept"}
