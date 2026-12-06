# Historical dispatch resolution

Offline implementation, 2026-12-05. This supplements HISTORICAL_ACCOUNTING.md;
all original reports, runs, diagnostics, dossiers, journals and scope remain intact.
No paid inference, acquisition, operational modification, deployment or PR merge.

## Cause and correction

`cumulative_spend` previously required successful retained output and either an
accepted dossier or a narrow quarantinable identity/reference failure. This coupled
financial reconciliation to research-result acceptance for every historical row:

| Run | Blocking content condition | Independently retained response billing |
|---|---|---:|
| 1 | Predates diagnostics; original validation/output unavailable | $0.01862680 |
| 2 | Wrong schema; missing organization_identity | $0.02576360 |
| 7 | Provider length/max_output_tokens; failed, no retained output | $0.14538985 |

The independent artifacts are the original `execution-result.json` and
`run2-execution-result.json` in `data/validation/m3.1a-20261204T171626Z`, and
`data/validation/m316/result.json`. Their request IDs, actual costs and original
`usage.cost` agree with database billing. Run 1's supplemental generation metadata
reports a separate $0.015 tool-scoped amount; it is not a replacement total or an
additional charge. No missing diagnostics or completion metadata are synthesized.

A small local reader now permits an exact, operator-reviewed historical row to
clear its **dispatch hold only**. Billing must independently reconcile first, and
the review must explicitly establish settlement and resolution of all systemic
and security concerns. Merely having known cost or a failed validation is not an
approval. Without a record, existing fail-closed checks apply.

The explicit review matters here. Run 2's historical hosted-tool counter discrepancy
is documented as unresolved in M3.1a.2; a schema failure is not a reason to dismiss
that concern. A reviewer must assess and document a resolution or continued hold,
including relevance to the current transport. Run 7's exhaustion must be assessed
for ongoing configuration/resource risks. Run 1's missing diagnostics remain missing;
review must assess what can be established independently without reconstructing them.
No real clearance records were created or installed by this implementation.

## Local operator record contract

The optional private file is `DATABASE.historical-resolutions.json`, adjacent to the
resolved database. It is read automatically by existing cumulative reconciliation;
there is no force option, new CLI switch, migration or external service. Only a
trusted local operator may supply it, after reviewing the original records and
independent billing. Models and source documents must never create approvals.
Use mode 0600, keep it with the database, and keep it out of Git along with data.
Installing a record on an operational database remains a separately approved
operational action. The implementation adds only the reader.

Root fields:

- `version`: integer 1.
- `database`: exact absolute resolved database path.
- `scope_sha256`: `research_identity.digest(stored_scope(db))`, including null if
  unbound. A subsequently established/changed scope invalidates this review.
- `runs`: object keyed by decimal run ID; each entry has the fields below.

Each run entry:

- `row_sha256`: `research_identity.digest(dict(original_row))` for the complete
  original `SELECT * FROM research_runs` row. This binds identity, configuration,
  diagnostics, result status and all accounting metadata without changing them.
- `disposition`: exactly `historical_dispatch_only`.
- `billing_settled`: JSON true, after independent settlement review.
- `billing_basis`: nonempty explanation of independent evidence, settlement and any
  billing discrepancy; copying normalized database fields alone is insufficient.
- `systemic_security_review`: exactly `resolved`.
- `unresolved_concerns`: exactly an empty list. Any unresolved concern is a hold.
- `concerns_and_resolution`: nonempty assessment of the historical failure,
  systemic/security findings and their explicit resolution, with supporting
  evidence references. An unexplained blanket waiver is not an adequate review.
- `reviewer`: nonempty human reviewer identifier.
- `reviewed_at`: timezone-aware ISO timestamp, at or after run completion and no
  later than now.
- `billing_evidence`: object containing absolute local `path`, SHA-256 of the
  original file bytes in `sha256`, and `metrics_pointer`, a list of JSON keys/array
  indices locating its independently retained response metrics. Example pointer:
  `["report", 0, "metrics"]`. This is data traversal, never code execution.

The corroborating metrics must match the original request ID and known actual cost,
have `cost_kind=actual`, and contain matching original `usage.cost`. The database's
own `usage.cost` must also agree. File fingerprints are checked on every read.
The sidecar is bounded to 64,000 bytes, evidence to 1,000,000 bytes, pointers to ten
components, and review text fields to 4,000 characters. Nonregular files, final
symlinks, duplicate JSON keys, malformed/oversized files and stale bindings reject.
Missing evidence stops; no network retrieval or automatic reconstruction occurs.

Only `incomplete`/`failed` rows with `dossier_validation_failed` or
`provider_incomplete` qualify. Completed rows still require their original full
consistency checks. Unknown/interrupted/running billing, missing completion time,
unknown/estimated/negative/nonfinite/over-reservation costs, retries, configuration
inconsistency, duplicate charge IDs and overlapping reservation intervals still
stop **before or independently of** any historical clearance. Every declared
semantic journal retains all existing settlement, serial-chain and safety checks.
The persisted scope, journal snapshots, ceiling and cumulative charge inclusion
are unchanged. Current-batch noncompletion still stops under the existing rules;
this is not automatic quarantine, retry or continuation of an evaluated cohort.

Clearance does not change revalidation, preferred selection, contact acceptance,
eligibility, suppression, prior-contact holds, source restrictions, acquisition,
semantic verification, adjudication or mandatory outbound human approval.

## Actual-artifact validation and accounting

Tests open original retained SQLite read-only with query-only enabled, hash the
original artifacts before/after and corroborate all three charges above. A separate
test simulates hypothetical reviews **only in memory**, with an explicitly synthetic
reviewer, to exercise the production all-history reconciler. This is not a real
approval and writes no file beside the actual database.

All 13 original research runs total **$0.66760600**. All 77 original semantic
settlements total **$0.05605425**. Combined all-history spending is **$0.72366025**;
against the persisted $1.55589250 ceiling, arithmetic remaining is **$0.83223225**.
The separately documented frozen-cohort $0.30402675/$1.25186575 balance remains a
historical accounting description; it does not replace or narrow dispatch scope.
Actual dispatch remains held until legitimate historical reviews are installed.

Synthetic regressions exercise clearance for absent diagnostics, schema failures
and output exhaustion; no promotion; new-request dispatch with retained spending;
unresolved/stale/invalid reviews; missing/tampered/contradictory billing; unsettled,
overrun and retry states; scope changes; malicious pointers and local-file bounds.
The full offline suite blocks socket connect/connect_ex/create_connection.

Final validation: **906 passed in 41.73 seconds**, including all **44 new
regressions** and the actual-artifact checks, with no skips. The focused check
before the final seven regressions passed **320 tests**. The only warning is the
existing iterable-parametrization deprecation in `test_completion_remediation.py`.
`uv pip check`, `uv lock --check --offline` and whitespace checks pass; no dependency
installation or vulnerability advisory scan. Preservation scan: all **956** baseline
data/user-file hashes unchanged, zero new data files, including original databases,
journals, sidecars and unrelated `.gitignore`, PLAN and M3.1b.1 edits. Only the scoped
code, tests, README and this report are included in the requested commit/push.

## Security review

- **Data in/out:** original local billing, run rows and operator reviews read locally.
  Tests write synthetic temporary files only; no real approvals, remote transmission
  or prospect artifacts in Git. Requested push includes code/tests/documentation.
- **Threats reviewed:** untrusted source/model text never becomes authority; explicit
  operator trust, exact row/database/scope/evidence bindings, bounded JSON traversal,
  duplicate-key rejection, regular-file/symlink guards and existing accounting checks
  prevent implicit content acceptance or accounting exclusions. No URL fetching,
  shell execution, SQL interpolation, HTML rendering or new dependencies.
- **Approval needed:** None for offline implementation and requested commit/push.
  Operational installation, paid execution and outbound messages remain separate.
- **Residual risk:** local hashes are not provider signatures. Settlement and
  systemic/security resolution require substantive human review; matching retained
  usage alone cannot establish final provider billing or resolve a tool-limit concern.
  A malicious local operator with write access can forge local review/evidence.
  Final-component symlink checks do not protect against a compromised parent
  directory. Use trusted private directories and human review for deployment.
