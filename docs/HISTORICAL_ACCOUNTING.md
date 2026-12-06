# Historical accounting compatibility after Naz Run 12

Offline implementation and read-only evaluation, 2026-12-05. Original evidence is
the ignored/local `data/validation/m325-naz/report.md`, its accounting reconciliation
and scope snapshot, the unchanged isolated database, and `m323/billing`. No paid
inference, acquisition, cohort continuation, operational writes or deployment.
Original reports and journals remain historical records; this report supersedes
only their description of the semantic compatibility rejection.

## Finding and minimal correction

All **77** original semantic reservation/settlement pairs use the unversioned
`OpenRouterVerifier` journal contract introduced at `5af35aa`. Every completion has
endpoint `chat/completions`, normalized finish `stop`, native finish `completed`.
All report OpenAI / `openai/gpt-5-mini`, actual known cost, integer zero retries,
matching input hashes/reservations, `stop=false` and `diagnostic=null`. The retained
numeric `usage.cost` agrees with each normalized actual cost. Reservations are
paired, bounded by the original $0.25 semantic allowance, with matching serial
`spent_before` chains and aware ordered timestamps. Request IDs are unique; no
reservation intervals overlap each other or frozen-cohort research.

The original `research_openrouter.parse_chat_response` at `5af35aa` derives successful
completion from normalized `finish_reason == 'stop'` and no outstanding tool calls.
It copies the native reason into metadata without requiring it to equal `stop`.
The original semantic writer parses that response, validates the answer, and writes
the completion metadata and billing result. Thus native `completed`, in this
surrounding successful contract, is a legitimate completion label. It is not an
incomplete response or a new journal version. The later reconciler at `529188a`
introduced an incompatible native-reason allowlist (`stop`/null).

A shared local predicate now accepts explicit native `completed`, `stop` or null
only alongside the required Chat endpoint and normalized `stop`. It is used by
semantic reconciliation and research retention validation. Native `completed`
alone never establishes success. No parser, provider request, reservation, cost,
duplicate-charge, serial-chain, systemic-stop, accounting-scope or adjudication
behavior is waived or reset.

## Research retention inventory

The database contains thirteen research runs. The retained diagnostic writer at
`085d4d4` emits artifact version 1, full byte/candidate/truncation fields and explicit
completion status/termination reason. Responses artifacts can legitimately lack
the later Chat-specific `provider_completion` object. This is different from an
explicitly present null/malformed object or a Chat object missing its native key.
Those contradictory/incomplete objects now reject; no missing values are filled in.
The legacy absence branch requires the writer's explicit null termination reason;
a `stop` termination without its Chat metadata or a missing termination key rejects.
Present Chat metadata requires the writer's matching outer `stop` termination.

| Runs | Actual retained format and result |
|---|---|
| 1 | `diagnostics_json` is SQL NULL; predates original-output retention. Cost is known, but the original response and validation cannot be reconstructed. Still blocked. |
| 2 | Complete version-1 Responses artifact, completion `completed`, termination null, no Chat metadata. Retention validates without fabrication; original schema failure remains nonallowlisted and blocks continuation. |
| 3–6, 8 | Complete version-1 Chat artifacts, normalized/native `stop`, accepted stage, original unadjudicated replay and stored dossier/evidence/citations reconcile. |
| 7 | Version-1 artifact explicitly says provider incomplete, finish `length`, native `max_output_tokens`, no retained text/candidate, zero retained bytes. Status failed / `provider_incomplete`. This is a real systemic stop, not a legacy-format omission. Still blocked. |
| 9–13 | Complete version-1 Chat artifacts with normalized/native `stop`. Runs 10/11 reconcile as completed; 9/12/13 retain their allowlisted original reference/name errors and pass only the existing accounting quarantine checks. No acceptance or promotion. |

There is no evidence supporting a permissive retention fallback for Runs 1 or 7.
No historical diagnostic, timestamp, candidate or other missing metadata was created.

## Allowance reconciliation and remaining blocker

Read-only tests exercise the production validator on original retained rows. A
test-only SQL projection also exercises the validator on the documented frozen
cohort Runs 9–13 plus all 77 semantic settlements, preserving every selected row
and all cross-charge/chronology checks. This projection is **not** a production
scope/exclusion API, a new database, or a dispatch-eligibility decision.

| Original frozen-cohort accounting | USD |
|---|---:|
| Original allowance | 1.55589250 |
| Research Runs 9–13 | 0.24797250 |
| All 77 semantic settlements | 0.05605425 |
| Cumulative cost | 0.30402675 |
| Remaining | **1.25186575** |

These costs now reconcile under the production record validators without changing
historical records or resetting spending. However, **the Naz database's persisted
all-history dispatch scope still cannot reconcile safely**. The existing scope binds
the database, shared mode, both original journal directories and cumulative ceiling;
it has no run-range or allowance-baseline field. The current production contract
counts/checks every research run in that database, including pre-cohort Runs 1–8.
It still fails at Run 1's unavailable diagnostics; independently Run 7's explicit
incomplete provider output and Run 2's schema failure remain stops.

The prior reports establish that Runs 1–8 predate the frozen-cohort allowance, but
that historical fact does not authorize changing the persisted scope or silently
excluding rows from the all-history validator. No scope was rewritten, narrowed,
rebound, or replaced. The original scope snapshot still hash-matches every journal.
Accordingly the **documented allowance balance is reconciled; hosted dispatch is
still blocked**. Resolving dispatch would require separately scoped accounting
boundary work with explicit historical-baseline evidence and preserved systemic
holds, not an inferred successful completion or permissive compatibility fallback.
This change stops here; it does not continue the cohort or retry the Naz evaluation.

## Validation

`tests/test_historical_accounting.py` adds 40 regressions. Actual-artifact checks
open the retained database with `mode=ro` and `query_only`, read all 77 pairs, compare
the original accounting snapshot and hash all read artifacts before/after. They
exercise completed history and original quarantine replay, legitimate Responses
absence, and real missing/incomplete/nonallowlisted history. Local artifacts remain
ignored, are not copied into committed fixtures, and tests explicitly skip if those
artifacts are not distributed. All actual-artifact checks ran here without skips.

Synthetic tests use the real semantic writer with fake transport for all three
successful native labels. Negatives with native `completed` retain rejection for
unknown/missing/contradictory completion, unknown/estimated/over-reservation costs,
hash/reservation mismatch, retries, unexpected tools, stop/diagnostic signals,
future chronology, pending/unmatched reservations, broken chains and duplicate
charges. Retention negatives cover null/malformed Chat metadata, byte/candidate
inconsistency, incomplete output, security/systemic flags and unknown versions.
Existing tests cover overlapping serial reservations, scope persistence/omission,
journal tampering and adjudication safety vetoes.

Focused completion/remediation/scope/historical tests: **283 passed**.
Full offline suite: **862 passed**. Both invocations replaced socket
`connect`, `connect_ex` and `create_connection` with failing guards before invoking
pytest. Both reported only the existing iterable-parametrization deprecation
warning in `test_completion_remediation.py`. No dependency or environment
configuration changed; no package installation or vulnerability scan was performed.

Preservation scan: all **951** baseline data/user-file hashes unchanged before the
scoped PLAN addition; zero new data files. This includes the original databases,
journals, Naz decision/receipts/scope sidecar, prior reports, `.gitignore`, the
pre-existing PLAN content and untracked `docs/M3.1b.1.md`. Only this new PLAN entry
is included in the commit; unrelated user edits remain outside it. PR #7 remains
open and unmerged.

## Security review

- **Data in/out:** local accounting, original research diagnostics and retained
  public-source bindings read locally. Tests write only synthetic temporary state.
  No external data transmission; no real artifacts included in the commit.
- **Threats reviewed:** untrusted provider/model/source content remains data, parsed
  through bounded JSON and existing validation. No source instructions, URLs or
  commands execute. Parameterized read-only SQLite, original hashes and scope
  bindings, billing guards and existing adjudication vetoes remain in force.
- **Approval needed:** None for this offline fix and requested commit/push. No paid
  dispatch or operational deployment is performed or unlocked.
- **Residual risk:** local historical files/hashes are not authenticated provider
  signatures and cannot establish factual claim truth or detect every coherent
  fabrication. Missing original Run 1 evidence and actual Run 7 noncompletion
  remain unresolved. Human review and outbound approval requirements remain.
