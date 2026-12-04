# QTB business development roadmap

M0 architecture audit: complete. M0.1 repository baseline and database inventory: complete (PR #2). M1 unified business lead foundation: complete, deployed locally 2026-12-03. M1.1 dynamic organization category filtering: implemented, PR review/deployment pending.

Retain Python, SQLite at data/nonprofits.db, Flask/Jinja, the existing CLI and Ollama. Use simple independently testable functions and plain Python orchestration; design incremental resumable processing when implemented. Future scheduling uses systemd. Keep Procurement Guru and Job Miner separate. No new frameworks, external services, or sending in M1. Human review of outbound communications persists.

| Milestone | Deliverable |
|---|---|
| M0 | Architecture audit — complete |
| M0.1 | Repository baseline and database inventory — complete |
| M1 | Unified business lead foundation — complete, deployed locally |
| M1.1 | Dynamic organization category filtering — implemented; review/deployment pending |
| M2 | Deterministic lead qualification and ranking |
| M3 | AI assessment and semantic reranking |
| M4 | Evidence-backed research and contact identification |
| M4.1 | Conditional LangGraph evaluation against plain Python |
| M5 | Project opportunity identification and ranking |
| M6 | Personalized outreach generation and independent QA |
| M7 | Gmail integration and human review queue |
| M8 | Nightly automation, scheduling, failure recovery |
| M9 | Google Sheets synchronization and outreach tracking |
| M10 | Automated campaign-driven discovery |
| M11 | Reply tracking, follow-ups, conversion analytics |
| M12 | Secure remote access and conversational management — future |

This is a living plan, not a commitment to unnecessary features. M1 uses additive ordered transactional migrations, canonical contacts with provenance, configurable versioned campaigns and memberships, and two local source-specific importers. Validate on a verified backup restored to an isolated database; never auto-migrate operational data. Local imports and human-entered values are untrusted data; no network or inference during imports.

## Completed nonprofit functionality (preserved)

Phase 1: CLI → fixed NYC Open Data CSV adapters → bounded HTTPS download → pandas parsing and source-specific normalization → conservative identity matching → SQLite organization and source-record tables → safe CSV export. Dataset cells are untrusted; only the two configured Socrata URLs are fetched. Source-reported contacts are not verified.

Local viewer: a Flask/Jinja interface in `leads_web.py` lists organizations with pagination, name/description search, borough, reachable-website and current-site email filtering, and a detail page. List filters and pagination travel through detail and draft URLs; the back link reconstructs only the local list route from validated parameters. It binds only to loopback. Dataset and draft text is rendered through autoescaped templates. The detail page has local draft creation and editing routes, protected by a form token.

Phase 2: manually invoked website reachability checks, followed by a bounded public general-inbox extractor for sites whose latest check is reachable. Each email is stored separately with its source page, extraction time, and unverified status. Scan history supports resume behavior. Further enrichment is deferred.

Phase 3: local Ollama analysis and evidence-backed RAG opportunity scoring. Model output requires schema validation.

Phase 4: local Ollama outreach drafts for individual human review, stored in SQLite. The detail page selects from locally installed generation models. No sending. Source facts are filtered and supplied as quoted data; model JSON is validated. Manual factual and compliance review remains required.

Phase 5: manual email contact tracking implemented in the local viewer: token-protected date/time entry, additive SQLite history with UTC recording timestamps, and latest-contact status on list rows. Sent times are operator-reported local wall times. Reporting and Excel output remain deferred.

Category filtering: the original nonprofit categories and complete-label membership filtering are preserved; M1.1 adds database-discovered labels across all sources, type-scoped options/counts and explicit uncategorized filtering. Validated category state persists through list/detail/draft navigation. Queries use bound parameters; no new network or inference flow is introduced.


## M1 completion and decisions

Implemented ordered transactional schema versions 1–2, explicit legacy migration, verified restrictive SQLite backups, source-indicated organization types with separate unverified legal status, repaired persisted identity keys, canonical contacts/provenance, immutable versioned profiles for five campaigns, membership qualification/rank/workflow state, source-specific Yelp/CSV adapters, dry runs and idempotent source snapshots/history, aggregate import review, viewer filters/details/enrollment, and regression coverage for duplicate headers. Reused normalization, organization persistence, read-only connections, CLI and templates. No new dependencies, integrations, orchestration, automated research or sending.

Actual-source validation on a restored backup: baseline 1,242 organizations; Yelp 36,876 rows; tracker 29 rows. Yelp created 36,797 organizations and matched 67 identities within its source; 12 missing identities were retained as issues. Tracker created 26 and matched 3 Yelp identities. Final isolated database: 38,065 organizations, 3,836 contacts, 36,811 memberships; all 29 tracker histories retained as source-reported prior contact. Repeat imports created zero entities/history/issues. All original UUIDs, source rows, populated facts and website/draft/manual contact history preserved. Integrity `ok`, zero foreign-key errors, original files unchanged by SHA-256. Full suite 126 passed; dependency compatibility, lock and whitespace checks passed. No advisory vulnerability scan was run.

Source-specific ZIP recovery was necessary because Yelp ZIPs were serialized with `.0`; raw values remain available. Exact names/shared domains never merge alone; conflicting addresses prevent name/email merges. Source snapshots preserve ambiguous dates/notes and Procurement Guru references without inventing sent events. Nonprofit type does not establish paid versus pro bono intent: 12 tracker nonprofits remain campaign-unassigned. All memberships begin unreviewed and all contacts remain unverified. Legacy category and qualification fields remain for compatibility; new campaign decisions belong to memberships.

There are 6,726 review issues, including incomplete addresses, weak name overlaps, 12 missing identities, 12 unassigned campaigns, 2 changed source identities and 2 invalid emails. Conservative matching deliberately leaves possible duplicates separate. No automatic merger/conflict resolver was built. Viewer review is capped to the latest 200 issues; all issues remain inspectable locally via SQL. Yelp permissions and collection provenance require review before operational use. M1 was subsequently deployed locally at the user’s request on 2026-12-03, using a verified backup, additive migration and both imports; 126 tests and 12 HTTP checks passed. Source permission and identity/campaign review remain operator responsibilities. Backup retention is manual.

Recommended M2: deterministic, explainable qualification and ranking on versioned campaign memberships; preserve prior-contact holds and operator decisions, handle unknown evidence explicitly, and resolve campaign intent/data review policy first. Defer AI assessment, research, sending, schedules, external sync and framework decisions to their planned milestones. See [M1 report](docs/M1.md) for complete inventory, validation evidence, usage and deployment/rollback instructions.


## M1.1 — Dynamic organization category filtering

Implementation: database-driven dropdown labels and per-organization counts, scoped only by selected organization type; case-insensitive ordering; an explicit uncategorized option; complete-label filtering; and shared dynamic validation for CLI CSV export. Existing nonprofit multi-category values, combined filters, pagination/navigation state and raw source values remain unchanged. A selection unavailable in a newly chosen type remains explicit at zero matches. Newly imported labels appear on the next request; only request-local metadata is reused, with no cross-request cache or invalidation machinery.

Architecture: one grouped read of organization type/category/count per request, parsing the existing comma-space list format over the small set of grouped values. Reuse the existing parameterized membership predicate and CSV formula escaping. Keep the eight original nonprofit selections valid for old URLs/CLI commands even when absent from data; they do not populate the dropdown. No new tables, migrations, dependencies, classification or industry normalization.

Read-only performance validation on 38,065 organizations found 65 labels and 455 uncategorized organizations. Ten discovery samples: median 19.63 ms, max 20.58 ms. Five Flask test-client requests per scenario: list medians 24.97–38.33 ms, combined business/source/campaign/borough 27.52 ms, existing tracker/prior-contact combination 195.73 ms. These are local warm-process timings, not a concurrency/load guarantee. SHA-256 confirmed the operational database unchanged. No per-category SQL queries or persistent cache were needed.

Validation: focused tests cover dynamic business/nonprofit labels, exact membership, repeated labels, uncategorized fields, type scope, incompatible retained selections, new-label discovery, combined filters, pagination/detail/write navigation, hostile text escaping/parameterization, CSV formula protection and one discovery query per request. Focused category/viewer/export tests: 74 passed. Full suite: 136 passed (126 existing plus 10 new regressions). Dependency compatibility, lock-file and whitespace checks passed; no advisory vulnerability scan was run. M1.1 deployment remains separate from implementation and review. M2 remains deterministic membership qualification/ranking; category normalization is deferred.
