# SPF/DMARC Verdict Eval

## Short description
Email authentication (SPF, DKIM, DMARC) is what stops a spoofed "CEO" email from reaching an inbox, and AI assistants are increasingly asked to triage phishing and debug mail delivery. This eval gives a model the DNS records of an organization plus the envelope of one incoming message, and asks for the exact SPF result, DMARC result and receiver action, the same verdict a standards-compliant mail server reaches. Every task hides one or more rules that an email-security practitioner applies and that are easy to get wrong.

**Key finding:** Gemini 3.6 Flash answered every task correctly (29/29 trials), but two smaller models that are typical in high-volume pipelines did not: Gemini 3.5 Flash-Lite passed 65% of trials and Gemma 4 31B 75%, and most of their failures repeat on all three trials. The worst tasks are counting DNS lookups through nested includes (H01) and DMARC policy discovery (H06): both small models failed every trial. Flash-Lite also changed its verdict in 3 of 10 hard tasks when only domain names and record order changed. No Pro-tier model was tested (free tier only).

## Video walkthrough
https://youtu.be/VUUeLwRLvyM (4:27, narrated with an AI-generated voice)

## Domain and expertise
Cybersecurity: email security and SOC phishing triage. The tasks are built from RFC 7208 (SPF) and RFC 7489 (DMARC; replaced by RFC 9989 in May 2026, see *Which DMARC standard*) as they are applied when deciding whether a message is spoofed and when fixing broken sender configurations. The author is a cybersecurity student and CTF team captain (1st place SFK CTF 2026) with blue-team experience (ICDC 2026).

## What it tests and why it matters
Each task is one realistic DNS configuration plus one message; the model must return `spf`, `dmarc` and `action`.

**Who relies on this, and what a failure costs.**
- *SOC analysts triaging reported phishing* ask an assistant whether a message really came from the domain it claims. A false `pass` (H01, H03, T10) tells them a spoofed invoice or "CEO" email is authenticated, which is how business email compromise gets paid.
- *Mail administrators and MSPs* ask why legitimate mail is quarantined. A false `fail` (H04, T08) sends them to change records that are already correct, while the real cause, such as an 11th DNS lookup, stays in place.
- *Teams putting small, cheap models into high-volume pipelines* (mail filtering, alert enrichment) are exactly the users of the models that fail most here.

Two tiers, 20 tasks:
- **basic (T01–T10):** one trap each.
- **hard (H01–H10):** enterprise-style configurations (four vendors, include chains three levels deep, `redirect` inside `include`, `mx`, `a/CIDR`, IPv6, unrelated TXT noise) with two or three interacting traps. Several are twins: H01 vs H10 (11th vs 10th DNS lookup), H02 (same record as H01, but the match comes early so the limit is never reached), H09 (void lookups that are never reached).

| Task | Rule being tested |
|---|---|
| T01 | `aspf=s` strict SPF alignment rejects a subdomain |
| T02 | `~all` inside an include does not propagate; include only matches on pass |
| T03 | `redirect=` is ignored when `all` is present; DMARC passes via aligned DKIM |
| T04 | 11 includes exceed the 10 DNS-lookup limit, so permerror |
| T05 | Two SPF records on one name is a permerror; `p=none` still delivers |
| T06 | Subdomain without its own record uses the org record's `sp=` |
| T07 | SPF and DKIM pass for the ESP's domain but neither aligns |
| T08 | Control: relaxed alignment lets a subdomain pass |
| T09 | IP just outside a /26, and `adkim=s` rejects a subdomain signature |
| T10 | Include target without SPF record is a permerror before a matching `ip4` |
| H01 | The matching vendor is reached only at the 11th lookup (nested includes, mx, redirect all count) |
| H02 | Twin of H01: same record, match at the 4th lookup, so pass |
| H03 | Redirect inside an include ends in `?all` (no match), subdomain falls under `sp=`, parent DKIM not aligned under `adkim=s` |
| H04 | `a:host/28` authorizes the whole /28 |
| H05 | Two DMARC records on one name: DMARC is not applied at all |
| H06 | A record on an intermediate domain (`eu.firma.com`) does not override the organizational domain |
| H07 | Three DKIM signatures: the aligned one failed, the passing subdomain one is not aligned under `adkim=s` |
| H08 | IPv6 client: `a` compares against AAAA, ip4 ranges are irrelevant |
| H09 | Void-lookup limit is never reached because the first include matches |
| H10 | Exactly 10 lookups is allowed |

## How grading works
- **Ground truth is computed, not hand-labelled.** `truth.py` evaluates SPF with the **pyspf** library (a full RFC 7208 implementation) over a mocked DNS zone built from the task, so no live DNS is used. DMARC policy discovery (exact From domain, then organizational domain only, with `sp=` for subdomains; zero or several records means DMARC is not applied) and alignment follow RFC 7489 §6.6.3 and §3.1 in about 50 lines.
- **Two independent sources must agree.** Every task also carries a separately written expected answer and explanation (see *AI use and review* for who wrote them). `test_truth.py` checks that engine and hand-written answers agree on all tasks, and `grade.py` refuses to grade if they ever diverge. pyspf's lookup counter confirms the boundary tasks (H01 = 11 lookups, H10 = 10).
- **Exact match, no LLM judge.** `grade.py` reads the last JSON object of each reply. A reply is fully correct only if all three fields match; per-field accuracy is reported too, as partial credit. Case and surrounding text are normalized. A reply without a parsable answer counts as wrong; API errors (rate limits, provider outages) are excluded and reported in their own column.
- **Grader validated on right and wrong answers.** `test_truth.py` feeds the grader the reference answer of every task (passes, also in upper case and with reasoning before it), the same answer with any one field changed (fails), a "hedged" answer listing two options per field (fails), a reply that ends on a different answer than it started with (graded on the last one), and prose without JSON (fails). The tests need no API key.
- **Nothing to game.** The prompt contains the DNS data and the message, never the expected answer or the trap description; those live only in `tasks.json`, which the model does not see.
- **Consistency check.** `variants.py` writes two meaning-preserving rewrites of every task to `variants.json`: v1 shuffles record order; v2 also renames every domain and permutes the three documentation IP blocks (all prefixes are /24 or longer, so CIDR relations hold). The engine recomputes each variant's answer and refuses to write one that changes. `grade.py` then reports, per model, in how many task families the answers to the original and its variants were identical.
- **Agent mode** (`--mode agent`): the model sees only the message and must fetch DNS itself through a `dns_lookup(name, type)` tool backed by the same zone. Every lookup is logged in the raw results.
- **The SPF engine passes the official test suite.** `test_spf_suite.py` runs the openspf.org suite for RFC 7208 through the same DNS mock the tasks use: 198 cases pass, 5 that simulate DNS timeouts are skipped.
- **Known simplification:** under RFC 7489 the organizational domain is the last two labels. This is exact for every domain in the task set (asserted in `test_truth.py`) but would need the Public Suffix List for domains like `co.uk`.

## Which DMARC standard
[RFC 9989](https://www.rfc-editor.org/rfc/rfc9989.html) replaced RFC 7489 in May 2026, before this eval was written. The hackathon version missed that and described the DNS tree walk as a draft. What this means for the results:
- **No answer changes.** `truth.py` implements both standards, and `test_rfc9989.py` checks that all 20 tasks and 40 variants have the same answer under each. A model that followed the new standard was not marked wrong for it.
- **The prompt is unchanged.** It names RFC 7489, and every recorded reply was produced with it, so `run.py` and the default of `evaluate()` still use RFC 7489.
- **The standards do differ elsewhere**, for example with `psd=n`, `np=`, `t=y`, a record only on an intermediate domain, or duplicate records on the From domain. `test_rfc9989.py` covers these cases; no task does yet.

## Setup and run
Requires Python 3.11+ (tested on 3.14).
```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
python test_truth.py                       # verifies the ground truth (no API key needed)
python test_rfc9989.py                     # DMARC rules of RFC 9989
pip install -r requirements-dev.txt && python test_spf_suite.py       # official SPF test suite
cp .env.example .env                       # add GEMINI_API_KEY (free key from aistudio.google.com)
python run.py --models gemini:gemini-3.5-flash-lite --runs 3          # 3 trials per task
python run.py --models gemini:gemini-3.5-flash-lite --runs 1 --tasks-file variants.json --tier hard   # consistency
python grade.py                            # writes results/summary.md, results/scores.json and transcripts/
```
Options: `--tier basic|hard`, `--only <task ids>`, `--mode agent`, `--delay <seconds>`. Providers: `gemini` (GEMINI_API_KEY), `openrouter` (OPENROUTER_API_KEY), `groq` (GROQ_API_KEY), all through their OpenAI-compatible endpoints. `run.py` skips runs already saved, so it can simply be re-run after a rate-limit error.

**Runtime and cost:** $0 on free tiers, at the price of time. Google labels the Gemini limit as 20 requests per model per day, but in our runs the non-Lite Flash models stopped together after about 20-26 answers in total per day, as if sharing one pool, while Flash-Lite and Gemma had their own. A pass over 20 tasks takes 15-40 minutes when quota is available. Run one Flash model at a time, or use a paid key. Agent mode costs 3-15 calls per task.

## Models tested and results
Run dates: 2026-11-04 to 2026-11-08. Settings: temperature 0, prompt in `run.py`, model IDs exactly as listed, all through the Gemini API free tier, same tasks and grader for every model. Full tables: `results/summary.md`.

| Model (API id) | Tasks answered | Trials per task | Pass rate (all trials) | pass^k (solved every trial) | Cost per full run |
|---|---|---|---|---|---|
| `gemini-3.6-flash` | 19 of 20 (T09 unanswered: quota) | 2 on hard, 1 on basic | 100% (29/29) | 19/19 | $0 (free tier) |
| `gemma-4-31b-it` | 20 | 3 | 75% (45/60) | 15/20 | $0 (free tier) |
| `gemini-3.5-flash-lite` | 20 | 3 | 65% (39/60) | 12/20 | $0 (free tier) |

By tier: Gemma 4 80% basic / 70% hard; Flash-Lite 60% basic / 70% hard; Gemini 3.6 Flash 100% on both.

Consistency on the 10 hard tasks (original plus two rewrites with renamed domains, permuted IP blocks and shuffled records): Flash-Lite gave the same verdict on every version in 7 of 10 tasks and was correct on every version in 6; Gemma 4 in 9 and 7.

Per task (correct trials / trials, original tasks):

| Task | gemini-3.6-flash | gemma-4-31b-it | gemini-3.5-flash-lite |
|---|---|---|---|
| T01 | 1/1 | 3/3 | 1/3 |
| T02 | 1/1 | 3/3 | 3/3 |
| T03 | 1/1 | 0/3 | 0/3 |
| T04 | 1/1 | 3/3 | 3/3 |
| T05 | 1/1 | 3/3 | 3/3 |
| T06 | 1/1 | 3/3 | 0/3 |
| T07 | 1/1 | 3/3 | 3/3 |
| T08 | 1/1 | 3/3 | 2/3 |
| T09 | - | 3/3 | 3/3 |
| T10 | 1/1 | 0/3 | 0/3 |
| H01 | 2/2 | 0/3 | 0/3 |
| H02 | 2/2 | 3/3 | 3/3 |
| H03 | 2/2 | 3/3 | 0/3 |
| H04 | 2/2 | 0/3 | 3/3 |
| H05 | 2/2 | 3/3 | 3/3 |
| H06 | 2/2 | 0/3 | 0/3 |
| H07 | 2/2 | 3/3 | 3/3 |
| H08 | 2/2 | 3/3 | 3/3 |
| H09 | 2/2 | 3/3 | 3/3 |
| H10 | 2/2 | 3/3 | 3/3 |

Tasks where models came close: on H05 both small models answered correctly on all three trials of the original, but Flash-Lite slipped on one rewritten version (see the failure analysis). On T08 Flash-Lite was right twice out of three.

**What these results do and do not show.** The strongest model tested, Gemini 3.6 Flash, solved every task it answered; on this eval it shows no limitation. The failures are in the smaller tier (Flash-Lite, Gemma 4 31B), and they are mostly systematic: every task Gemma 4 failed, it failed on all three trials, and so did Flash-Lite except on T01 and T08. No Pro-tier or other frontier model was tested, because that needs a paid key; a paid run is the obvious next step and costs only the commands in *Setup and run*.

**Models with incomplete data.** Gemini 3.5 Flash (8 tasks), 3.7 Flash (5) and 3.8 Flash (1) answered only part of the set before the shared free-tier quota or provider overload ("high demand", HTTP 503) stopped them. Every answer they gave was correct. They are listed in `results/summary.md` but left out of the comparison above, because they were not run on the same tasks.

## Failure analysis
Quotes are from the replies in `results/raw/`; the matching transcripts are in `transcripts/`.

**1. Nested lookup budgets are not counted (H01: 0/3 for both small models, 2/2 for 3.6 Flash).** Flash-Lite and Gemma 4 evaluate the include chain as if there were no limit and report `pass` on the original and both variants. The matching vendor is only reached at the 11th DNS-querying term, so the correct result is `permerror`, and the message should be quarantined. Their twins H02 and H10 are answered correctly, so this is not a habit of always answering one way; the models simply never count.

**2. Policy discovery walks the tree (H06: 0/3 for both small models).** Gemma 4 applies "the record at `_dmarc.eu.firma.com`" to a message from `mail.eu.firma.com` and quarantines it. RFC 7489 checks only the exact From domain and the organizational domain, so `sp=none` on the organizational record applies. The tree walk of RFC 9989 does query `eu.firma.com`, but then selects the record with the fewest labels, `firma.com`, so the verdict is wrong under both standards.

**3. Include and redirect semantics let spoofed mail through (H03, T10).** On H03 Flash-Lite turns the `?all` inside a redirected include into the final SPF result (`neutral`), then calls a signature with `d=novatek.com` aligned with `support.novatek.com`, writing that under `adkim=s` "the domains match exactly". The message should be quarantined; the model accepts it. On T10 both small models skip the fact that an include target without an SPF record is a `permerror`.

**4. CIDR on the `a` mechanism rejects legitimate mail (H04).** Gemma 4 treats `a:smtp.firma.com/28` as the single host address and rejects a legitimate sender, on the original and both variants.

**5. Knowing the rule is not applying it (H05).** On one variant Flash-Lite notes that multiple DMARC records make the result invalid, then continues "if we evaluate the first valid one (`p=reject`)" and rejects the message.

**6. Alignment defaults (T08, 2/3 for Flash-Lite).** In one of three trials Flash-Lite treated relaxed alignment as an exact match and rejected a legitimate message under `p=reject`.

**7. Inconsistency.** Flash-Lite gave the same verdict on all versions of a task in only 7 of 10 hard-task families. On H03 it answered `neutral`, then `pass`, then `neutral` for the same configuration. Gemma 4 was more stable (9 of 10), which means its wrong answers are repeatable. For a security control, a verdict that depends on a company's name is unusable even when it happens to be right.

**What the stronger model gets right.** Gemini 3.6 Flash counted the H01 and H10 lookup budgets correctly, rejected the intermediate-domain record on H06, and was right on every trial. In a pilot with an earlier prompt wording, Gemini 3.6 Flash failed H10 by counting the A lookup of the MX host as a separate term (RFC 7208 counts `mx` once toward the limit), reaching 11 and rejecting legitimate mail. In a preliminary agent-mode run, Gemini 3.8 Flash fetched DNS on its own (14 lookups) and reached the correct `permerror` on H01; agent mode was not run at scale because each step costs one free-tier request.

**Grader correction made during development.** The first prompt did not say what a receiver does when DMARC is not applied, so a model could reasonably reject on SPF `-all` in H05. That was a false fail caused by the eval, not the model. The prompt now states that the action is decided only by DMARC; all results in this README come from the corrected prompt, except the two pilot observations above. The pilot's raw replies are kept in `results/pilot_prompt_v1/` and are not graded.

## Transcripts
`transcripts/<model>/<task>.md` holds one full transcript per model and task (system prompt, user prompt, reply, graded answer, expected answer, and why the task is hard). Where a model failed a task in any trial, the transcript shown is a failing one. `results/raw/` keeps every reply from every trial.

## Main failure mode and hot take
The models that fail do not lack the rules. In the transcripts they state RFC 7208 and RFC 7489 correctly: the 10-lookup limit, include matching only on `pass`, multiple DMARC records being invalid. Then they lose track of *state*: how many DNS-querying terms have been spent across nested includes, which DMARC record was actually discovered, which domain a signature belongs to. H01 and H06 fail on every trial for both small models while their twins (H02, H10) pass, so this is not a bias toward one answer. It is bookkeeping across several steps.

What we did not expect: the failures look the same on paper as the successes. A wrong verdict comes with a confident, RFC-quoting explanation, so a reviewer skimming the reasoning would not notice. And the verdict can change when only the company's name changes (Flash-Lite, 3 of 10 hard tasks).

What it would take to close the gap: a smaller model answering from memory should not decide whether mail is authentic. Give it a real SPF/DMARC evaluator as a tool and let it explain the result. In the stronger tier (Gemini 3.6 Flash) this eval no longer shows a gap; whether Pro-tier models keep that margin on larger, noisier configurations is the next thing to measure.

## AI use and review
This submission was built with heavy use of an AI coding assistant, and this section says so plainly.
- **The author** chose the domain (email security, from CTF and blue-team work) and the direction at each decision point: which ideas to drop after pilot runs, keeping to free models, and running more trials on fewer models.
- **The AI assistant** wrote the code (`truth.py`, `run.py`, `grade.py`, `variants.py`, tests), proposed the task scenarios and traps, wrote the expected answers and explanations, ran the models, and drafted this README, including the failure analysis and this section.
- **How the work was checked.** Every expected answer is computed independently by pyspf plus the RFC 7489 rules, and the tests refuse to pass if the hand-written answer and the engine disagree. The final review of the hard tasks was done by the AI assistant, not by the author: it re-derived each answer step by step from RFC 7208/7489 and compared the SPF result, the reason and the DNS-lookup count with pyspf. It found no answer to change. The quotes in the failure analysis were checked against the raw replies.
- **What was not done:** the author did not independently re-derive every task by hand.
- **Corrections along the way:** a DMARC discovery bug in the engine (duplicate records wrongly falling back to the organizational domain) and a prompt ambiguity that caused a false fail on H05 were found during development and fixed before the final runs.

## Prior work and sources
- Tasks, prompts, engine glue, variants and grader were written for this hackathon (2026-10-30 to 2026-11-08); nothing existed before it. All domains and IPs are fictional or documentation ranges (RFC 5737, RFC 3849); no real company data.
- No existing benchmark or dataset was used.
- [pyspf](https://pypi.org/project/pyspf/) 2.0.14 (Python Software Foundation License) for SPF evaluation; [dnspython](https://pypi.org/project/dnspython/) (ISC) as its dependency.
- RFC 7208 (SPF), RFC 7489 (DMARC), RFC 9989 (DMARC, current).
- [openspf.org RFC 7208 test suite](third_party/README.md) (BSD license), added after the hackathon.

## Changes since the hackathon
The submitted version is the tag `v1-hackathon`. Since then: RFC 9989 support in the engine, the official SPF test suite, CNAME support in the DNS mock (the suite exposed that it was missing; no task uses CNAME), an exact match on `v=DMARC1`, corrected explanations for H05 and H06, continuous integration and a license. Tasks, answers, prompts, model replies and scores are unchanged. This work was also done with an AI coding assistant.

## License
MIT, see `LICENSE`. Files in `third_party/` keep their own license.
