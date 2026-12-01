# T06_subdomain_policy_sp_none / gemini:gemini-3.5-flash / trial 1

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

**SPF evaluation:**
The MAIL FROM domain is `billing.firma.com`. The DNS data contains no SPF record for `billing.firma.com`, so SPF evaluates to `none`.

**DMARC evaluation:**
1. The Header From domain is `billing.firma.com`.
2. No DMARC record exists at `_dmarc.billing.firma.com`, so lookup falls back to the Organizational Domain record at `_dmarc.firma.com` (`v=DMARC1; p=reject; sp=none`).
3. Neither SPF nor DKIM produces an aligned pass, so DMARC evaluates to `fail`.
4. Since `billing.firma.com` is a subdomain of `firma.com`, the subdomain policy `sp=none` applies instead of `p=reject`. 

**Action:**
With `sp=none`, the receiver accepts the message.

{"spf": "none", "dmarc": "fail", "action": "accept"}
