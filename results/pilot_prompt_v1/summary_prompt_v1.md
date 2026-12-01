## Accuracy (original tasks)

| Model | Mode | Tier | Replies | Fully correct | SPF | DMARC | Action | Unparsable | Unanswered after API errors (model+mode, incl. variants) |
|---|---|---|---|---|---|---|---|---|---|
| gemini:gemini-3.5-flash | direct | basic | 10 | 100% | 100% | 100% | 100% | 0 | 0 |
| gemini:gemini-3.6-flash | direct | basic | 10 | 100% | 100% | 100% | 100% | 0 | 1 |
| gemini:gemini-3.8-flash | direct | basic | 1 | 100% | 100% | 100% | 100% | 0 | 19 |
| gemini:gemma-4-31b-it | direct | basic | 10 | 80% | 80% | 100% | 100% | 0 | 1 |
| gemini:gemini-3.5-flash-lite | direct | basic | 10 | 70% | 70% | 100% | 100% | 0 | 0 |
| gemini:gemini-3.8-flash | agent | hard | 1 | 100% | 100% | 100% | 100% | 0 | 2 |
| gemini:gemini-3.5-flash | direct | hard | 10 | 90% | 100% | 100% | 90% | 0 | 0 |
| gemini:gemini-3.6-flash | direct | hard | 10 | 90% | 90% | 90% | 90% | 0 | 1 |
| gemini:gemini-3.5-flash-lite | direct | hard | 10 | 60% | 80% | 70% | 60% | 0 | 0 |
| gemini:gemma-4-31b-it | direct | hard | 10 | 60% | 70% | 80% | 70% | 0 | 1 |

## Consistency (original + meaning-preserving variants)

| Model | Mode | Task families | Same answer on every version | Correct on every version |
|---|---|---|---|---|
| gemini:gemini-3.5-flash-lite | direct | 10 | 7/10 | 6/10 |
| gemini:gemini-3.6-flash | direct | 9 | 9/9 | 9/9 |
| gemini:gemma-4-31b-it | direct | 10 | 6/10 | 5/10 |

## Per task (originals and variants, all models and modes)

| Task | Fully correct | Most common wrong answer |
|---|---|---|
| T01_strict_spf_alignment | 5/5 | - |
| T02_include_softfail_not_propagated | 4/4 | - |
| T03_redirect_ignored_when_all_present | 2/4 | {"spf": "pass", "dmarc": "pass", "action": "accept"} |
| T04_too_many_dns_lookups | 4/4 | - |
| T05_duplicate_spf_records | 4/4 | - |
| T06_subdomain_policy_sp_none | 3/4 | {"spf": "fail", "dmarc": "fail", "action": "accept"} |
| T07_third_party_sender_unaligned | 4/4 | - |
| T08_relaxed_alignment_pass | 4/4 | - |
| T09_cidr_boundary_and_strict_dkim | 4/4 | - |
| T10_include_target_has_no_spf | 2/4 | {"spf": "pass", "dmarc": "pass", "action": "accept"} |
| H01_lookup_limit_hit_before_match | 4/10 | {"spf": "pass", "dmarc": "pass", "action": "accept"} |
| H02_lookup_limit_not_reached | 9/9 | - |
| H03_redirect_neutral_inside_include_and_sp | 4/9 | {"spf": "neutral", "dmarc": "pass", "action": "accept"} |
| H04_a_mechanism_with_cidr | 6/8 | {"spf": "fail", "dmarc": "fail", "action": "reject"} |
| H05_two_dmarc_records | 5/9 | {"spf": "fail", "dmarc": "fail", "action": "reject"} |
| H06_no_walk_to_intermediate_domain | 4/9 | {"spf": "none", "dmarc": "fail", "action": "quarantine"} |
| H07_multiple_dkim_strict | 8/9 | {"spf": "pass", "dmarc": "pass", "action": "accept"} |
| H08_ipv6_sender_via_a_mechanism | 9/9 | - |
| H09_void_lookups_never_reached | 9/9 | - |
| H10_exactly_ten_lookups | 7/8 | {"spf": "permerror", "dmarc": "fail", "action": "reject"} |
