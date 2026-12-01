## Accuracy (original tasks)

Pass rate is over all trials. pass^k counts tasks solved on every trial.

| Model | Mode | Tier | Tasks | Trials per task | Pass rate | pass^k | SPF | DMARC | Action | Unparsable | Unanswered after API errors (model+mode, incl. variants) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| gemini:gemini-3.5-flash | direct | basic | 8 | 1-1 | 100% | 8/8 | 100% | 100% | 100% | 0 | 12 |
| gemini:gemini-3.6-flash | direct | basic | 9 | 1-1 | 100% | 9/9 | 100% | 100% | 100% | 0 | 1 |
| gemini:gemini-3.7-flash | direct | basic | 5 | 1-1 | 100% | 5/5 | 100% | 100% | 100% | 0 | 15 |
| gemini:gemini-3.8-flash | direct | basic | 1 | 1-1 | 100% | 1/1 | 100% | 100% | 100% | 0 | 19 |
| gemini:gemma-4-31b-it | direct | basic | 10 | 3-3 | 80% | 8/10 | 80% | 100% | 100% | 0 | 0 |
| gemini:gemini-3.5-flash-lite | direct | basic | 10 | 3-3 | 60% | 5/10 | 70% | 83% | 90% | 0 | 0 |
| gemini:gemini-3.6-flash | direct | hard | 10 | 2-2 | 100% | 10/10 | 100% | 100% | 100% | 0 | 1 |
| gemini:gemini-3.5-flash-lite | direct | hard | 10 | 3-3 | 70% | 7/10 | 73% | 77% | 73% | 0 | 0 |
| gemini:gemma-4-31b-it | direct | hard | 10 | 3-3 | 70% | 7/10 | 80% | 80% | 70% | 0 | 0 |

## Consistency (original + meaning-preserving variants)

| Model | Mode | Task families | Same answer on every version | Correct on every version |
|---|---|---|---|---|
| gemini:gemini-3.5-flash-lite | direct | 10 | 7/10 | 6/10 |
| gemini:gemma-4-31b-it | direct | 10 | 9/10 | 7/10 |

## Per task (originals and variants, all models and modes)

| Task | Fully correct | Most common wrong answer |
|---|---|---|
| T01_strict_spf_alignment | 6/8 | {"spf": "pass", "dmarc": "none", "action": "accept"} |
| T02_include_softfail_not_propagated | 10/10 | - |
| T03_redirect_ignored_when_all_present | 3/9 | {"spf": "pass", "dmarc": "pass", "action": "accept"} |
| T04_too_many_dns_lookups | 9/9 | - |
| T05_duplicate_spf_records | 9/9 | - |
| T06_subdomain_policy_sp_none | 5/8 | {"spf": "fail", "dmarc": "none", "action": "accept"} |
| T07_third_party_sender_unaligned | 9/9 | - |
| T08_relaxed_alignment_pass | 7/8 | {"spf": "pass", "dmarc": "fail", "action": "reject"} |
| T09_cidr_boundary_and_strict_dkim | 6/6 | - |
| T10_include_target_has_no_spf | 1/7 | {"spf": "pass", "dmarc": "pass", "action": "accept"} |
| H01_lookup_limit_hit_before_match | 2/12 | {"spf": "pass", "dmarc": "pass", "action": "accept"} |
| H02_lookup_limit_not_reached | 12/12 | - |
| H03_redirect_neutral_inside_include_and_sp | 7/12 | {"spf": "neutral", "dmarc": "pass", "action": "accept"} |
| H04_a_mechanism_with_cidr | 7/12 | {"spf": "fail", "dmarc": "fail", "action": "reject"} |
| H05_two_dmarc_records | 11/12 | {"spf": "fail", "dmarc": "fail", "action": "reject"} |
| H06_no_walk_to_intermediate_domain | 3/12 | {"spf": "none", "dmarc": "fail", "action": "quarantine"} |
| H07_multiple_dkim_strict | 12/12 | - |
| H08_ipv6_sender_via_a_mechanism | 12/12 | - |
| H09_void_lookups_never_reached | 12/12 | - |
| H10_exactly_ten_lookups | 12/12 | - |
