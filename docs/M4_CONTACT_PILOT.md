# M3 conclusion and M4 contact-refinement pilot

## Seven retained-state failures: diagnosis before implementation

Baseline: **899 passed, seven failed**, one existing pytest parametrization warning
(46.06 s). No existing test, assertion, fixture or production accounting code was
changed. These tests inspect mutable ignored evaluation artifacts, rather than a
frozen distributed fixture. The retained state has advanced since their expectations
were written. All seven failures are stale-state expectations; no actual accounting
regression was identified by this investigation.

| Test in `tests/` | Stale expectation | Retained evidence and explanation |
| --- | --- | --- |
| `test_historical_accounting.py::test_all_77_actual_settlements_reconcile_read_only` | Naz billing directory contributes zero | Original 77 settlements still reconcile to $0.05605425. The later shared directory now contributes $0.024408: Naz $0.01249125 and final-two semantics $0.01191675. The assertion fails on the latter directory, not the original 77. |
| `test_historical_accounting.py::test_actual_missing_and_incomplete_history_remains_blocked` | Runs 1/7 remain unresolved, raising retention errors | The database-adjacent historical-resolutions sidecar now contains settled billing and resolved safety reviews for Runs 1/2/7. Reconciliation honors these bound dispatch-only reviews; original missing diagnostics and incomplete outputs remain unchanged. |
| `test_historical_accounting.py::test_frozen_cohort_cost_evidence_does_not_rebind_dispatch_scope` | Final all-history reconciliation must raise | Frozen Runs 9–13 still total $0.30402675 with original semantics; scope-change rejection still passes. The final expected exception is stale because historical reviews now exist. No cohort-cost accounting replaces all-history accounting. |
| `test_historical_resolution.py::test_actual_independent_billing_without_inventing_review[1-…]` | Billing evidence exists but review does not | Run 1 now has an installed, separately bound review. The test creates no review, but its retained database already has one. |
| Same test, `[2-…]` | Same assumption for Run 2 | Run 2 now has a dispatch-only review; its schema failure is not repaired or promoted. |
| Same test, `[7-…]` | Same assumption for Run 7 | Run 7 now has a dispatch-only review; provider noncompletion remains historical fact. |
| `test_historical_resolution.py::test_all_actual_history_with_simulated_review_preserves_full_scope` | Thirteen research runs plus 77 settlements total $0.72366025 | Database now contains 15 research runs. Reconciliation returns $0.82879365. Extra cost is $0.10513340: later semantics $0.024408 plus Runs 14/15 research $0.08072540. Final-two semantics $0.01191675 are included in the current shared journal; no extra charge is added again. |

To distinguish stale approvals from a permissive regression, a read-only diagnostic
hid **only** historical-resolution loading in memory. Runs 1 and 7 again raised
`unsafe_or_inconsistent_retention`; Run 2 raised
`prior_systemic_or_unknown_failure`. No sidecar was renamed, removed or edited.
Synthetic missing/stale/billing/security review regressions also ran in the full
suite. This conclusion is bounded to these failures, not a blanket security claim.
Future fixture isolation is separate work; this task neither weakens tests nor
modifies retained history to satisfy old expectations.

## M3 evaluation conclusion

The retained final evaluation contains three originally completed dossiers (Runs
10, 11, 15) and one separately identity-adjudicated derived review (Naz Run 12).
Naz's original run remains incomplete. Across their 71 machine-supported claims,
the existing exact-source audit retains 62 source-reported claims, excludes seven
overclaims and requires qualification of two. These are publication assessments,
not independent truth, human contact acceptance or outreach readiness.

Frozen ten-record coverage remains three completed, four incomplete and three
identity/site holds, with no eligible unattempted records. Current all-history
spending remains **$0.82879365**, arithmetic allowance **$0.72709885**; this task
incurred zero cost. No failed record was retried or promoted. M3 evaluation is
concluded at this evidence boundary; autonomous factual reliability, purchasing
authority and general cross-sector readiness remain unproved. No further research
or framework experiment is justified by this pilot.

## Narrow M4 implementation and trust boundaries

`src/nonprofit_leadgen/contact_refinement.py` is a pure deterministic advisory
function. `scripts/evaluate_contact_refinement.py` evaluates exactly the four
retained organizations. There is no new dependency, migration, CLI/viewer change,
acceptance writer, network client, inference call or deployment integration.

Input annotations must come from trusted local verification/review, never from a
model declaring its own claims verified. The frozen adapter admits role facts only
from the existing `retain_source_reported` audit and checks the original receipt
hash. New channel annotations explicitly identify exact already-acquired first-party
blocks and their publication purpose. These are agent source-publication reviews;
they do **not** claim human approval. The pure ranker checks bounds, allowed review
states, exact block references, quoted name/title/value and first-party host attribution.
Directory publisher details cannot become organizational channels.

The adapter opens the latest isolated database with `mode=ro` and `query_only`,
checks organization/run/retained-row fingerprints and reuses existing eligibility,
suppression, prior-contact, identity and explicit-denial gates. Active blockers
prevent recommendations. Naz's original identity decision is revalidated through
the existing hash-bound adjudication replay and original source snapshot; it does
not approve contacts. Identity-only and person-mailbox restrictions are copied into
provenance and explicit gaps. No source grants, holds or data are rewritten.

Separate output fields report:

- **Confirmed role:** confirmed retained source publication, not current employment
  or legal verification. Unknown or unsupported roles stay unconfirmed.
- **Inferred suitability:** a small exact-title map for technology/operations routing.
  CTO 40, administrative manager/co-owner/principal 30, operations assistant 20,
  veterinarian 10; unknown 0. Scores are ordering rules, not probabilities.
- **Verified contact association:** separately verified or explicitly human-reviewed
  evidence must link the person and published channel in one retained block.
  Separate blocks, similar mailbox spelling and page-wide co-occurrence cannot join
  a person to a mailbox. Both role and channel verification remain necessary.
- **Published inquiry channel:** organization-level general inquiry, client service,
  and person channels stay distinct. Client-service channels alone are insufficient
  for the pilot's business inquiry remit.

A verified person/channel association receives 100 plus title priority; a reviewed
general inquiry channel receives 80; role-only candidates retain title priority but
cannot become actionable recipients. Equal scores use candidate ID for stable
ordering. The pilot records three J&W routing candidates, Naz's principal and the
veterinarian; it does not promote every staff member or unsupported leadership claim.
This is a bounded candidate study, not exhaustive contact discovery.

Outputs retain source documents, exact references, timestamps, receipt/dossier/run
hashes, audit references, original research status, eligibility results, uncertainty
and an input digest. They always state `accepted=false`, explicit human approval
required and purchasing authority `not_established`. No email is generated.

## Four-organization evaluation

| Organization | Contact quality and recommendation for human review | Evidence gaps and human review requirements |
| --- | --- | --- |
| J&W Accounting, Run 10 | Published office phone is a usable general routing candidate. Miguel Vargas's CTO title, Diego M. Velasquez's co-owner role and Nathalie Velasquez's administrative-manager role have retained source support. CTO ranks highest among role-only candidates; office phone is the recommended channel. | No verified direct person-channel association or email. Human must confirm current roles, office routing and the intended recipient. No purchasing authority established. |
| Pace Accounting & Tax Services, Run 11 | Contact page explicitly labels `info@paceaccounting.com` **General Information**; recommended organizational inquiry channel. Customer-support mailbox remains separately classified client service. | Christopher Pace's name appears, but President title lacks verified support; other reported team roles remain unsupported. Do not present him as a confirmed decision-maker. Human must review routing/currentness and explicitly approve acceptance. |
| Naz Insurance Agency, Run 12 derived review | Retained first-party contact page supports office phone and published mailbox as organizational inquiry channels. Phone is the conservative preferred route. Nel Rahimzada's principal/owner role is source-reported and separately ranked. | No verified Nel-to-mailbox association, despite suggestive address spelling. No uniqueness, deliverability or buying-authority claim. Directory publisher footer excluded. Human must preserve identity-only adjudication scope, review the association hold and approve any channel acceptance separately. |
| Here To Eternity Veterinary Services, Run 15 | Dr. Aliza Fisse's veterinarian association is supported. Published phone is a client-care channel. **Insufficient evidence** for a suitable business inquiry recipient/channel. | No ownership, managerial/purchasing role, direct professional email or general business inquiry channel established. Sensitive end-of-life client context requires operator judgment about channel appropriateness. No contact should be accepted from this recommendation. |

Results: **three general-channel recommendations, one insufficient-evidence outcome,
zero verified person-channel associations, zero accepted contacts**. Human review
is still required for every proposed channel/recipient and each eventual message.
No LLM assistance was necessary. No new evidence or research was acquired.

## Reproduction, tests and preservation

Run from the project root, selecting a new private local directory:

```sh
.venv/bin/python scripts/evaluate_contact_refinement.py --output data/validation/m4-new-pilot
.venv/bin/pytest -q tests/test_contact_refinement.py
```

The final evaluation artifacts are ignored/local under
`data/validation/m4-contact-pilot-delivery/`: four detailed results and a manifest
binding inputs and implementation hashes. Writes use exclusive creation, private
directory/file modes and the existing bounded JSON writer. Original artifacts are
never overwritten. Intermediate pilot outputs are separate isolated artifacts.
Retention/cleanup remains manual; do not commit or upload these evidence snapshots.

Validation:

- **33 synthetic tests passed**: verified and unverified roles/channels, separate
  association review, co-occurrence rejection, inquiry versus client service,
  suppression/prior-contact/identity/source/operator holds, malformed/missing/oversized
  input, fabricated addresses/references, wrong publisher, source instructions,
  stable ordering, provenance preservation and mandatory pending approval.
- Full suite with socket `connect`, `connect_ex` and `create_connection` blocked:
  **930 passed, seven existing stale-state failures, one existing warning**, 43.58 s.
  Two final independent role/channel verification regressions were then added and
  included in the final 33-test focused pass; the full suite had collected 31 pilot
  cases. No claim that the full suite is green.
- Frozen four-organization final evaluation ran with those socket calls blocked,
  reused existing gates/adjudication, and produced the outcomes above. No inference,
  HTTP acquisition, contact acceptance or canonical database write occurred.
- All **1,104 pre-existing data files** match the preservation SHA-256 inventory.
  Existing `.gitignore`, PLAN content and untracked M3.1b.1 report were preserved.
  Existing tests and accounting implementation are unchanged. No vulnerability
  advisory scan or deployment validation is claimed.

## Security review

- **Data in/out:** retained local dossiers, source excerpts, receipts, identity review
  and isolated SQLite read locally. Private isolated JSON outputs remain under ignored
  `data/validation/`. No remote transmission, paid inference or new research.
- **Threats reviewed:** prompt injection and fabricated verification, publisher
  misattribution, unsafe parsing, SSRF/exfiltration, SQL injection, XSS, path/file
  overwrite and privacy. Content remains data; trusted review annotations stay separate
  from model claims; exact bounded citations and same-host attribution are checked.
  No URL fetch, shell execution, HTML/CSV export, new listener or dependency. SQLite is
  read only, parameterized and query-only; outputs are private/exclusive.
- **Approval needed:** None for this offline pilot. Explicit human approval remains
  required before any contact acceptance and for each outbound message. Operational
  deployment/database modification is separately authorized; none was attempted.
- **Residual risk:** hashes bind local snapshots, not real-world truth. A trusted local
  reviewer can mislabel evidence; source publication may be stale or false. Lexical
  validation does not independently establish semantic association, ownership,
  deliverability or authority. Upstream receipt errors remain possible. Future runtime
  use must recheck live holds and require human review; no production safety claim.
