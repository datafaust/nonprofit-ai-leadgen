# QTB business development roadmap

M0 architecture audit: complete. M0.1 repository baseline and database inventory: complete (PR #2). M1 unified business lead foundation: complete, deployed locally 2026-12-03. M1.1 dynamic category filtering: merged in PR #4 on 2026-12-04; runtime deployment unverified (no running viewer). Main matches origin/main at 5fe9e31. M1 merged in PR #3; operational schema and inventory confirmed read-only.

Retain Python, SQLite at data/nonprofits.db, Flask/Jinja, the existing CLI and Ollama. Use simple independently testable functions and plain Python orchestration; design incremental resumable processing when implemented. Future scheduling uses systemd. Keep Procurement Guru and Job Miner separate. No new frameworks, external services, or sending in M1. Human review of outbound communications persists.

| Milestone | Deliverable |
|---|---|
| M0 | Architecture audit — complete |
| M0.1 | Repository baseline and database inventory — complete |
| M1 | Unified business lead foundation — complete, deployed locally |
| M1.1 | Dynamic organization category filtering — merged; runtime deployment unverified |
| M2 | Deterministic qualification, category prioritization and research queue — implemented, PR #5 open; deployment pending |
| M2.1 | Census economic and geographic enrichment, optional economic prioritization |
| M3 | Organization research and evidence gathering |
| M4 | AI business fit assessment and contact discovery |
| M4.1 | Conditional LangGraph evaluation against plain Python |
| M5 | Technical opportunity identification and ranking |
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

Historical M1 recommendation is superseded by the revised M2 plan below. Deterministic qualification precedes research (M3), then AI fit assessment (M4). Sending, schedules, external sync and framework decisions remain deferred. See [M1 report](docs/M1.md) for complete inventory, validation evidence, usage and deployment/rollback instructions.


## M1.1 — Dynamic organization category filtering

Implementation: database-driven dropdown labels and per-organization counts, scoped only by selected organization type; case-insensitive ordering; an explicit uncategorized option; complete-label filtering; and shared dynamic validation for CLI CSV export. Existing nonprofit multi-category values, combined filters, pagination/navigation state and raw source values remain unchanged. A selection unavailable in a newly chosen type remains explicit at zero matches. Newly imported labels appear on the next request; only request-local metadata is reused, with no cross-request cache or invalidation machinery.

Architecture: one grouped read of organization type/category/count per request, parsing the existing comma-space list format over the small set of grouped values. Reuse the existing parameterized membership predicate and CSV formula escaping. Keep the eight original nonprofit selections valid for old URLs/CLI commands even when absent from data; they do not populate the dropdown. No new tables, migrations, dependencies, classification or industry normalization.

Read-only performance validation on 38,065 organizations found 65 labels and 455 uncategorized organizations. Ten discovery samples: median 19.63 ms, max 20.58 ms. Five Flask test-client requests per scenario: list medians 24.97–38.33 ms, combined business/source/campaign/borough 27.52 ms, existing tracker/prior-contact combination 195.73 ms. These are local warm-process timings, not a concurrency/load guarantee. SHA-256 confirmed the operational database unchanged. No per-category SQL queries or persistent cache were needed.

Validation: focused tests cover dynamic business/nonprofit labels, exact membership, repeated labels, uncategorized fields, type scope, incompatible retained selections, new-label discovery, combined filters, pagination/detail/write navigation, hostile text escaping/parameterization, CSV formula protection and one discovery query per request. Focused category/viewer/export tests: 74 passed. Full suite: 136 passed (126 existing plus 10 new regressions). Dependency compatibility, lock-file and whitespace checks passed; no advisory vulnerability scan was run. M1.1 is merged; runtime deployment remains unverified. M2 remains deterministic membership qualification/ranking; category normalization is deferred.


## Revised commercial strategy and coverage audit — M2 plan before implementation

Supplied audit: approximately 38,065 organizations; 36,806 private businesses, none with descriptions; 65 category labels (57 business/eight nonprofit); 19,615 website claims; 4,315 organizations with known/linked emails; 915 descriptions (758 at least 26 words); 31 prior-contact histories; 37,800 postal ZIPs. Approximate geography: 19,280 NYC; 16,758 Nassau/Suffolk; remainder outside/unresolved. These audit figures do not establish precise counties for ambiguous locality/ZIP strings. Broad semantic assessment of information-poor leads is no longer a prerequisite to research; optional earlier assessment of information-rich leads can be evaluated later.

QTB sells measurable cost reduction, productivity, document/report automation, integrations and workflow improvements. AI is an implementation option. Future paid-services outreach will experiment with researched technical opportunities and complimentary efficiency/automation assessments. Prospects need not already have an identifiable technical project. Neither offer nor outreach is implemented in M2.

Implementation sequence: baseline tests and operational fingerprint/verified backup; small versioned JSON category/campaign configuration; shared deterministic qualification/ranking with distinct source authorization, original evidence freshness and conservative geography; additive transactional membership results/overrides and explicit configuration adoption through new immutable campaign profiles; CLI and existing Jinja viewer for preview, persistence, bounded focused/diversified queues and manual decisions; synthetic/full-inventory validation on an isolated copy; simplicity review and unmerged PR. Preserve existing user changes. No external research, inference, downloads, Census, scheduling or dependencies. Baseline: 150 tests passed in 6.84 seconds.

Trust boundaries: source fields, JSON payloads, notes and operator/web inputs are untrusted data. Use bounded JSON, parameterized SQL, autoescaped templates and existing CSRF controls; never follow source URLs/instructions. Technical eligibility does not grant research or outreach permission. Preserve source categories, manual decisions, cross-campaign prior-contact holds and immutable historical profiles. Best single category resolves multiple labels without duplicate benefits; category precedes geography and readiness; deterministic ID ties. Manual priority operates within category.

Completed public dataset research (supplied findings): ACS ZCTA income and ZIP Business Patterns could provide context for approximately 97–99% without paid APIs or individual geocoding. M2.1 initially covers ACS median household income, income distributions and margins of error; ZBP establishments, employment and payroll; limited justified category-to-NAICS mappings for industry establishment-size statistics; shared geographic reference tables with release provenance; optional configurable economic context after geography and before readiness. Area context is not an organization's budget/revenue. Defer tract, block group, NTA, IRS and HUD data. No economic scoring, geographic tables or placeholder subsystem in M2.


## M2 implementation results — 2026-12-04

Implemented configurable category aliases/groups and campaign hypotheses; separate deterministic eligibility/ranking/readiness/confidence; explicit evaluation dates and original collection freshness; conservative geography; immutable configuration adoption through new campaign profile versions; membership ranking snapshots/manual decisions/global suppression; CLI read-only previews/persistence and focused/diversified/allocated batches; existing Jinja viewer filters, reasons, warnings and overrides. Schema 3 is additive/transactional; no dependencies, workflow runner, economic subsystem, research, inference or integrations. Source permissions never authorize external activity in M2.

Verified isolated inventory: 38,065 organizations; 36,811 memberships evaluated; 1,254 organizations remain unassigned. Paid-business outcomes: 36,792 eligible, 12 prior-contact holds, two identity reviews. Five subcontracting memberships are all prior-contact holds; other campaigns remain empty. All source permissions unresolved. Category distribution A+ 2,768; A 4,759; B+ 9,124; B 5,141; B- 1,724; C 5,923; D 345; Unclassified 7,022. Conservative geography leaves 25,133 paid-business records unresolved; do not substitute approximate audit geography for verified county assignments. All original organization/source/outreach/contact history and human fields were preserved; operational SHA-256 unchanged. Repeat runs made zero result/database changes.

Ranked top 100 contains only accounting/insurance. Minimum B- industry diversification yields 11 industries at 9–10 candidates each; a six-industry reserved 30 yields five each in accounting, insurance, legal, construction, logistics and veterinary. Unrestricted diversity includes low-priority/unclassified records, so filters/allocations matter. These are exploratory hypotheses, not commercial predictions. See [M2 report](docs/M2.md) for exact execution times, distributions, tests, commands, security review and rollback.

Validation: focused 30 passed (1.59 s); full suite 180 passed (8.50 s); dependency compatibility, lock and whitespace checks passed. M2 implementation is committed on `feature/m2-qualification-research-queue` (`0a7632c`) and open in unmerged [PR #5](https://github.com/datafaust/nonprofit-ai-leadgen/pull/5); operational deployment remains pending review/merge and a fresh verified rehearsal/backup. M1/M1.1 are merged; M1 data deployment is documented/confirmed, M1.1 runtime deployment is unverified. M2.1 should prioritize release-provenance geographic ZIP/ZCTA/county coverage and ACS/ZBP context, limited justified NAICS mappings and optional secondary economic ranking after geography. Defer tract/block-group/NTA/IRS/HUD. Resolve source permissions, campaign intent and identity/prior-contact review before future operational research.
