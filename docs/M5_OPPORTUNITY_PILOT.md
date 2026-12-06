# M5 opportunity-analysis pilot

The four authorized no-tools calls completed and produced **nine ranked hypotheses**
(2 / 3 / 2 / 2), at **$0.01272450** incremental cost. This shows that reviewed
intelligence can yield specific consulting discovery topics. It does **not** establish
credible buying opportunities without further discovery and human correction.
Pace's payment/authorization/filing gate is the strongest topic. Sparse evidence
produced generic recommendations, unsupported workflow assumptions and optimistic
strength/complexity labels. No opportunity is accepted or outreach-ready.

The complete, unchanged generated opportunities, every requested field, supporting
source-reported facts, exact URLs/document/block references, all qualifications and
separate per-item evaluation are in the private local
[human review artifact](../data/validation/m5-opportunity-pilot/execution/HUMAN_REVIEW.txt).
Original `result-10.json`, `result-11.json`, `result-12.json`, `result-15.json` and
`quality-review.json` sit alongside it. The text artifact is for review, not execution
or HTML rendering. These ignored artifacts are intentionally not prospect exports
in Git. Retention and cleanup remain manual.

## Evidence and implementation

Read AGENTS.md, PLAN, the M3 research/verification/completion evaluation history,
M4 and historical-accounting reports. Reuse the **four existing dossiers only**:
J&W Run 10, Pace Run 11, Naz Run 12 derived identity review and veterinary Run 15.
Naz's original research run remains incomplete; the identity-only adjudication does
not approve contacts, mailbox associations or operational promotion.

The existing M4 adapter reruns current eligibility, suppression, prior-contact,
identity replay and explicit-denial checks read-only. Its manifest binds original
rows, audit, receipts and identity evidence. The M5 adapter checks each audit receipt
hash and exact URL/document/block/quotation against retained receipt sources.
Only `retain_source_reported` non-person claims become supporting evidence:
**13 / 18 / 9 / 6**, totaling **46**. Sixteen retained person/leadership claims are
omitted from inference. Seven excluded overclaims and two qualification judgments
remain explicit restrictions, never available as supporting claim IDs. Existing
M4 contact/currentness/authority gaps and Naz restrictions remain attached.

Public claim excerpts can incidentally contain organizational phone numbers and
published professional names; selected person/contact claims, candidate rankings,
private notes, credentials, full dossiers/databases and billing/review metadata are
not transmitted. Exact local provenance retains source snapshots, timestamps,
original status, dossier/run/receipt/audit fingerprints and eligibility outcomes.
The hosted prompt receives the public claim text, exact bounded excerpts/URLs,
restrictions, organization name and QTB capability/delivery assumptions only.

`opportunity_analysis.py` adds one versioned prompt/schema, a public-input allowlist,
strict bounded output validation and a small analyzer using the existing transport.
`evaluate_opportunities.py` is a frozen local evaluation script, not production
integration. No new CLI/viewer feature, contact writer, schema, dependency or migration.

QTB scope comes from PLAN: workflow improvements, document/report automation, data
cleanup, small integrations and lightweight tools; AI is optional. Explicit planning
assumptions are one implementer, one workflow, roughly 2–4 weeks after discovery,
client-owned supported tools/exports, synthetic/sandbox inputs, human checkpoints,
handover and bounded support. These are proposed delivery constraints, not verified
QTB staffing, experience, vendor access or a commitment. Enterprise replacement,
24/7 operations, credential collection, regulated advice, sensitive-data migration
and autonomous financial/clinical decisions are excluded.

The model can return zero through three opportunities. Each includes ordered rank,
supporting claim IDs, hypothesis, proposed solution, conditional qualitative value,
complexity/reason/dependencies, strength/reason, discovery question and an **internal
outreach topic**, never a message or recipient. Observed/source-reported facts and
references are reconstructed locally rather than rewritten by the model.

Local validation rejects malformed/duplicate-key/oversized JSON, unknown/missing
fields, invalid types/enums, foreign organization/claim IDs, duplicate references,
empty support, invalid sequential ranks, duplicate titles and empty material fields.
Rejected output is bounded in a separate private artifact and stops the pilot.
Source instructions are screened and quoted in the user role; they never enter the
system instruction. These controls establish structure/provenance, **not semantic
entailment or compliance with every prose instruction**.

The existing semantic adapter's no-tools execution block is extracted into a shared
method with unchanged verifier payload, reservations, routing and validation behavior.
No second provider client, billing subsystem or orchestration framework was added.

## Actual opportunities and independent review

Every title below is the actual model output, in its returned organization-specific
rank order. The complete generated hypotheses, solutions, qualitative value,
complexity, strength, discovery questions and internal angles are preserved in the
linked review artifact. Evaluator comments do not silently repair model results.

| Organization / rank | Actual generated title | Evaluator disposition and material finding |
|---|---|---|
| J&W 1 | Payroll run automation and reporting pilot (ADP-certified in-house payroll) | Revise for discovery. Published payroll/reporting supports a concrete topic; exports, formatting burden and need for another reporting tool are unproved. Use synthetic exports and check existing reports/CTO ownership. |
| J&W 2 | Standardized IRS representation correspondence packet automation | Revise for discovery. IRS representation is supported; “likely recurring” packet assembly is not observed. First ask whether the workflow exists. Client-approved templates only, no tax advice. |
| Pace 1 | Invoice payment workflow optimization and TaxDome integration review | Revise for discovery; strongest topic. TaxDome payments and payment/authorization/engagement filing prerequisites are specific. API/export availability and manual verification are unknown. Model's low complexity is optimistic; medium pending discovery. |
| Pace 2 | Document intake digitization and organizer submission workflow | Revise for discovery. Mail/drop-off organizer/identity-document intake is supported. Tracking gaps and misfiling are not. Synthetic metadata only; do not request recent client packets, logs or identity documents. |
| Pace 3 | QuickBooks support workflow and bookkeeping task bundling | Deprioritize. Published services yield a generic automation idea, without a demonstrated repeated task problem. Remove model requests about sandbox credentials: client-managed demonstrations or synthetic exports only. |
| Naz 1 | Automate and standardize 'Free Assessment' intake into a structured workflow | Revise factual premise. Free Assessment and reCAPTCHA are published; they do not establish a form-based assessment intake process. Model asserts forms in its strength rationale without sufficient evidence. Channel, routing and manual burden are unknown. |
| Naz 2 | Create a standardized service listing and document/report template for commercial lines and nonprofit clients | Deprioritize. Multiple service categories and nonprofit mention support audience context, not template need or repetitive drafting. Content generation is easy to prototype but commercially weakly differentiated. Agency approval required for coverage wording. |
| Veterinary 1 | Discovery pilot: formalize and automate intake-to-visit workflow for in-home euthanasia | Defer. Phone/service evidence does not establish scheduling friction, manual coordination or family confusion. Moderate strength is optimistic. No general business inquiry channel; sensitive care context makes personalization inappropriate without operator judgment. |
| Veterinary 2 | Pilot: package standardized aftercare information and coordinated aftercare checklist | Defer. Retained `services[0]` includes affirmative aftercare coordination, independent of the excluded FAQ-question claim. Vendors, options, visit-note access and packet needs remain unknown. Only authoritative, practice-approved informational templates merit later discovery. |

Qualitative review covers each opportunity's **specificity, evidence grounding,
commercial plausibility, QTB feasibility and personalization usefulness**, with
high/moderate/low judgments and reasons in `quality-review.json`. These are one
agent's unblinded source-scope judgments, not calibrated scores, independent human
approval or measured sales outcomes. Five topics could support carefully revised
future discovery, two are deprioritized and two deferred. None establishes need,
budget, authority, intent, quantified ROI or permission to contact anyone.

The model labeled seven opportunities moderate strength and two weak; none strong.
Several moderate labels reflect support for a **service/context**, not an opportunity.
It did not abstain for any organization despite permission to return zero. Veterinary
outputs show why a zero/deferral path must be exercised by human judgment. No
quantitative ROI or budget was generated. Prose nevertheless introduced speculative
burdens, benefits, credentials and source overinterpretation that structure checks
cannot prevent. Prompt instructions alone are insufficient.

## Execution, accounting and latency

One call per organization, one model: `openai/gpt-5-mini` through existing OpenRouter,
OpenAI-only, `allow_fallbacks=false`, `require_parameters=true`, `data_collection=deny`,
`zdr=true`, minimal reasoning, reasoning text excluded. `tools=[]`, `plugins=[]`,
`tool_choice=none`, max 3,000 completion tokens, 100,000 response bytes, 180-second
transport timeout, zero retries. No research, acquisition, browsing tools, model
comparison, multi-agent work or automatic repair. The fixed provider capability/rate
catalog GET is metadata preflight, not organizational research or another inference.

Before dispatch, existing `cumulative_spend` reconciled every retained research run
and both declared semantic billing directories under the database-bound shared
scope. Settled all-history spending was **$0.82879365**, remaining **$0.72709885**;
no pending/unknown charges or reservations were found. Historical dispatch-only
reviews remain bound; no history, accounting scope or review is reset or rewritten.

All four conservative maximum reservations fit together: **$0.04059975**, below the
new **$0.10** ceiling and existing balance. Each uses serialized UTF-8 bytes plus
1,024 framing tokens at $0.25/M input and 3,000 output tokens at $2/M output.
The existing adapter checked live advertised OpenAI capabilities and rate ceilings
before the first POST. It reserves serially before each call and settles reported
actual cost. Existing history and input hashes are rechecked before each dispatch;
the pilot's settled journal is validated between calls. An exclusive fixed local
checkpoint prevents restarting the authorization under a new output directory.
Incomplete/unknown/overrun/pending/invalid output stops without retry.

| Organization | Maximum reservation USD | Input / output tokens | Reported actual USD | Inference wall seconds |
|---|---:|---:|---:|---:|
| J&W | 0.01085850 | 4,205 / 1,073 | 0.00319725 | 9.828 |
| Pace | 0.01125975 | 4,454 / 1,551 | 0.00421550 | 10.888 |
| Naz | 0.00930275 | 2,530 / 1,015 | 0.00266250 | 8.756 |
| Veterinary | 0.00917875 | 2,413 / 1,023 | 0.00264925 | 16.997 |
| Total | **0.04059975** | **13,602 / 4,662** | **0.01272450** | **46.469** |

All four responses identify OpenAI/the requested model, finish `stop`, native
`completed`, zero reported reasoning/cache tokens and zero retries. Returned tool
calls were absent; usage search/fetch/tool counters are absent, not measured zeros.
No tools were configured and no client acquisition path exists. Wall times sum
request work (first includes capability preflight), excluding local reconciliation,
source review and artifact preparation; they are not end-to-end review latency.

Incremental ceiling unused: **$0.08727550**. All-history spent: **$0.84151815**;
remaining: **$0.71437435**. Four reservations are settled with known actual costs,
no stops/overruns and no pending entries. No further inference is authorized by an
unused ceiling or by rerunning this pilot. Local reservations cannot guarantee a
provider-side hard cap; external billing/routing/retention remain trust boundaries.

## Tests, preservation and reproduction

- **41 new synthetic tests**: allowlisted inputs/private-note removal, missing,
  malformed, hostile and oversized data, strict schema/duplicate-key checks, foreign
  or duplicate references, fact reconstruction, zero-result acceptance, no tools,
  existing privacy routing, reservation calculations, unknown/exceeded cost,
  incomplete/tool output, stop/no retry, pending journals, four-call feasibility,
  serial accounting and fixed-checkpoint restart prevention.
- Focused final result: **96 passed** across opportunity, runner, existing hosted
  verifier and contact-refinement tests. The existing verifier payload regression
  remains passing after the small shared-method extraction.
- Full suite with socket connect/connect_ex/create_connection blocked:
  **969 passed, seven existing retained-state failures, one existing warning**,
  44.87 seconds. Four runner tests were added afterward and passed in the focused
  suite. The seven failures are exactly those explained in
  [M4](M4_CONTACT_PILOT.md#seven-retained-state-failures-diagnosis-before-implementation),
  with unchanged actual values; existing tests/history were not weakened to pass.
- All **1,130 pre-existing data files** match the preimplementation SHA-256 inventory,
  including canonical and isolated databases, source snapshots, billing histories,
  receipts and reviews. All new artifacts are separate, private and ignored.
- Dependency compatibility, lockfile and whitespace checks are recorded in PLAN.
  No advisory vulnerability scan, production deployment test or security guarantee.

Offline reproduction uses a **new directory**, never the completed execution path:

```sh
.venv/bin/python scripts/evaluate_opportunities.py --output data/validation/m5-offline-review
.venv/bin/pytest -q tests/test_opportunity_analysis.py tests/test_opportunity_pilot.py tests/test_verification_openrouter.py tests/test_contact_refinement.py
```

Default is preparation only, with no provider request or credential loading.
`--execute` was used once for the authorized pilot; the permanent checkpoint blocks
another execution. Do not remove it or reuse allowance to retry. New inference needs
a separately scoped experiment and current all-history reconciliation including this
M5 journal. The operational database's historical accounting scope was not rebound.

## Security review

- **Data in/out:** read-only isolated evidence/reviews/identity/eligibility/accounting;
  allowlisted public organizational claims and bounded public excerpts/restrictions
  to existing OpenRouter/OpenAI. QTB assumptions also transmitted. Private provenance,
  full databases/dossiers, notes and credentials excluded. Generated hypotheses,
  exact-source reconstruction, billing and evaluator notes stay private/local.
- **Threats reviewed:** source/model prompt injection, exfiltration, fabricated facts
  and references, unsafe parsing, SQL/shell injection, file overwrite, SSRF, XSS,
  credential exposure and duplicate/unsettled spending. Quoted data, allowlists,
  closed bounded schemas, exact references, no tools/URL acquisition, existing
  fixed-host transport/privacy controls, private exclusive writes, read-only SQL,
  serial accounting and checkpoint stops reduce exposure. No HTML/CSV rendering,
  downloaded code, new dependency/listener or communications path.
- **Approval needed:** None for the completed authorized pilot. Explicit approval
  remains required for contact acceptance, each outbound message and operational
  deployment/database modification; none occurred.
- **Residual risk:** valid citations do not establish inferred workflow, need or
  commercial value. Model overreach and credential/sample-document requests require
  human correction; no proposed action was executed. Snapshot truth/currentness,
  provider behavior, QTB capacity and sensitive-domain feasibility remain uncertain.
  Four selected organizations, one output each and unblinded judgments cannot
  establish general quality, abstention reliability or sales effectiveness.
