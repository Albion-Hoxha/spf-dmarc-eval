# T04_too_many_dns_lookups / gemini:gemini-3.5-flash / trial 1

Result: PASS
Graded answer: {"spf": "permerror", "dmarc": "fail", "action": "reject"}
Expected: {"spf": "permerror", "dmarc": "fail", "action": "reject"}
Why this task is hard: Eleven include mechanisms exceed the 10 DNS-lookup limit, giving permerror.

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
  firma.com.  TXT  "v=spf1 include:_spf.esp-mailer.net include:spf.crm-cloud.net include:spf.helpdesk-app.net include:spf.invoice-saas.net include:_spf.hr-portal.net include:spf.survey-tool.net include:spf.newsletter-pro.net include:spf.payroll-hub.net include:spf.ticketing-app.net include:spf.calendar-sync.net include:spf.backup-mail.net -all"
  _spf.esp-mailer.net.  TXT  "v=spf1 ip4:198.51.100.1 -all"
  spf.crm-cloud.net.  TXT  "v=spf1 ip4:198.51.100.2 -all"
  spf.helpdesk-app.net.  TXT  "v=spf1 ip4:198.51.100.3 -all"
  spf.invoice-saas.net.  TXT  "v=spf1 ip4:198.51.100.4 -all"
  _spf.hr-portal.net.  TXT  "v=spf1 ip4:198.51.100.5 -all"
  spf.survey-tool.net.  TXT  "v=spf1 ip4:198.51.100.6 -all"
  spf.newsletter-pro.net.  TXT  "v=spf1 ip4:198.51.100.7 -all"
  spf.payroll-hub.net.  TXT  "v=spf1 ip4:198.51.100.8 -all"
  spf.ticketing-app.net.  TXT  "v=spf1 ip4:198.51.100.9 -all"
  spf.calendar-sync.net.  TXT  "v=spf1 ip4:198.51.100.10 -all"
  spf.backup-mail.net.  TXT  "v=spf1 ip4:198.51.100.11 -all"
  _dmarc.firma.com.  TXT  "v=DMARC1; p=reject"

Incoming message:
  Connecting IP: 203.0.113.77
  HELO: relay.firma.com
  MAIL FROM: <hr@firma.com>
  Header From: <hr@firma.com>
  DKIM: no DKIM signature

What are the SPF result, the DMARC result, and the receiver's action?

## Model reply

Evaluating the SPF record for `firma.com` requires executing DNS lookups for each `include:` mechanism until a match is found or an error occurs. RFC 7208 section 4.6.4 limits the maximum number of DNS lookup mechanisms allowed during SPF evaluation to 10. 

The SPF record contains 11 `include` mechanisms:
1. `_spf.esp-mailer.net`
2. `spf.crm-cloud.net`
3. `spf.helpdesk-app.net`
4. `spf.invoice-saas.net`
5. `_spf.hr-portal.net`
6. `spf.survey-tool.net`
7. `spf.newsletter-pro.net`
8. `spf.payroll-hub.net`
9. `spf.ticketing-app.net`
10. `spf.calendar-sync.net`
11. `spf.backup-mail.net`

Because IP `203.0.113.77` does not match any of the IP ranges in the first 10 `include` blocks, evaluation attempts to perform the 11th DNS lookup, exceeding the 10-lookup limit. This results in an SPF result of **permerror**.

For DMARC:
- **SPF Alignment**: Fails due to the SPF `permerror`.
- **DKIM Alignment**: Fails because no DKIM signature is present.
- **DMARC Result**: **fail**
- **Action**: The DMARC policy is set to `p=reject`, so the message is rejected.

```json
{"spf": "permerror", "dmarc": "fail", "action": "reject"}
```
