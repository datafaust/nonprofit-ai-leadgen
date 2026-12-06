"""M6 refinement: default offline, --execute permits Pace and Naz once only.

Permanent exclusive checkpoint prevents restarts, including new-directory retries.
"""
import argparse
import json
import sqlite3
from pathlib import Path

from evaluate_contact_refinement import ROOT, load, sha
from evaluate_opportunities import bundles as reviewed_bundles, DATABASE
from nonprofit_leadgen.config import load_project_env
from nonprofit_leadgen.outreach_generation import OutreachGenerator, reservation, VERSION
from nonprofit_leadgen.research_continuation import cumulative_spend, semantic_spend, stored_scope
from nonprofit_leadgen.verification import write_json
from nonprofit_leadgen.verification import SemanticFailure

M5 = ROOT / 'm5-opportunity-pilot/execution'
PREVIOUS_M6 = ROOT / 'm6-outreach-pilot/execution'
CHECKPOINT = ROOT / 'm6-outreach-refinement-dispatch.json'
CEILING = .02
BASE_SPEND = .84226165
ALLOWANCE = 1.5558925
TOPICS = {
    10: 'Published ADP-certified in-house payroll and reporting. Explore whether existing payroll reports cover the team\'s reporting needs; no reporting burden, exports or need established. Do not propose another tool before discovery; CTO ownership unknown.',
    11: 'TaxDome invoice payments and published payment, signed e-file authorization and engagement prerequisites before filing. Ask whether existing tools cover visibility of these prerequisites. No manual checks, API/export access or integration feasibility established; M5 low complexity was optimistic.',
    12: 'Published Contact Us for a Free Assessment offer only. Ask how requests reach the appropriate team and whether existing tools suffice. reCAPTCHA does not establish a form or intake workflow; no routing burden, missed leads or automation need established.'}
READINESS = {10: 'requires_contact_discovery', 11: 'email_ready_candidate_pending_human_review',
             12: 'requires_contact_discovery', 15: 'inappropriate_channel_abstain'}


def reconcile(directory):
    with sqlite3.connect(DATABASE.resolve().as_uri() + '?mode=ro', uri=True) as db:
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA query_only=ON')
        scope = stored_scope(db)
        if scope['mode'] != 'shared' or scope['budget'] != ALLOWANCE:
            raise ValueError('unexpected_all_history_scope')
        paths = [*scope['directories'], M5 / 'billing']
        if PREVIOUS_M6 is not None:
            paths.append(PREVIOUS_M6 / 'billing')
        baseline = cumulative_spend(db, billing_directories=paths)
        if abs(baseline - BASE_SPEND) > 1e-9:
            raise ValueError('all_history_spending_changed')
        journal = directory / 'billing'
        if journal.exists() and any(p.name != 'lock' for p in journal.iterdir()):
            paths.append(journal)
        total = cumulative_spend(db, billing_directories=paths)
    incremental = total - baseline
    if incremental > CEILING + 1e-9 or total > ALLOWANCE:
        raise ValueError('budget_exceeded')
    return dict(spent=total, remaining=ALLOWANCE-total, incremental=incremental,
                journals=[str(p) for p in paths], operational_scope_unchanged=True)


def bundles(directory):
    fresh = dict(reviewed_bundles(directory))
    review = load(M5 / 'quality-review.json')
    # All evaluator corrections, not only the selected opportunity's comments.
    reviews = review['items']
    inputs = {}
    for p in M5.rglob('*'):
        if p.is_file():
            inputs[str(p)] = sha(p)
    inputs.update(load(directory / 'm4-recheck/manifest.json')['inputs'])
    output = []
    for run, evidence in fresh.items():
        if run == 10:
            continue  # Original J&W rejection is preserved; no retry authorization.
        prior = load(M5 / f'result-{run}.json')
        if evidence != load(M5 / f'input-{run}.json')['public_input']:
            raise ValueError('retained_evidence_changed_since_m5')
        if run == 15:
            write_json(directory / 'result-15.json', dict(version=VERSION,
                organization=evidence['organization'], opportunity_reference=None, evidence_ids=[],
                subject='', body='', contact_readiness=READINESS[run],
                abstention_reason='Only a sensitive client-care phone is established; no suitable business inquiry channel. Both M5 topics deferred.',
                contact_accepted=False, deliverability='untested', human_review_required=True,
                status='abstained', inference_calls=0, restrictions=evidence['restrictions'],
                m5_opportunities_considered=prior['answer']['opportunities']))
            continue
        selected = prior['answer']['opportunities'][0]
        ids = selected['evidence_ids']
        selected_evidence = dict(evidence, claims=[c for c in evidence['claims'] if c['claim_id'] in ids])
        corrections = [r['rationale'] for r in reviews if r['run_id'] == run]
        if not corrections or set(ids) != {c['claim_id'] for c in selected_evidence['claims']}:
            raise ValueError('missing_m5_support_or_corrections')
        b = dict(evidence=selected_evidence, topic=TOPICS[run], corrections=corrections,
                 opportunity_reference=f'run{run}:opportunity:{selected["rank"]}',
                 contact_readiness=READINESS[run])
        write_json(directory / f'draft-input-{run}.json', b)
        output.append((run, b))
    return output, inputs


def pilot(directory, execute=False):
    if execute and CHECKPOINT.exists():
        raise ValueError('pilot_already_dispatched_do_not_retry')
    directory.mkdir(mode=0o700, parents=False, exist_ok=False)
    accounting = reconcile(directory)
    prepared, inputs = bundles(directory)
    reservations = [reservation(b) for _, b in prepared]
    if sum(reservations) > min(CEILING, accounting['remaining']):
        raise ValueError('reservations_exceed_ceiling')
    implementation = {str(p):sha(p) for p in (Path(__file__),
        Path('src/nonprofit_leadgen/outreach_generation.py'),
        Path('src/nonprofit_leadgen/verification_openrouter.py'))}
    inputs.update(implementation)
    manifest = dict(version=VERSION, baseline=accounting, incremental_ceiling=CEILING,
                    reservations=reservations, max_calls=len(prepared), execute=execute, inputs=inputs)
    write_json(directory / 'manifest.json', manifest)
    if not execute:
        return manifest
    load_project_env()
    write_json(CHECKPOINT, dict(output=str(directory.resolve()), manifest_sha256=sha(directory/'manifest.json')))
    generator = OutreachGenerator(directory, CEILING)
    failures = 0
    calls = 0
    for run, bundle in prepared:
        current = reconcile(directory)
        if any(sha(p) != fingerprint for p, fingerprint in inputs.items()):
            raise ValueError('bound_inputs_changed')
        if reservation(bundle) > min(CEILING-current['incremental'], current['remaining']):
            raise ValueError('serial_budget_stopped')
        try:
            result = generator.generate(bundle)
        except SemanticFailure as exc:
            if exc.diagnostic != dict(stage='local_semantic', code='draft_quality_rejected', systemic=False):
                raise
            # Settlement and full-history reconciliation must pass before continuation.
            reconcile(directory)
            result = dict(status='rejected', diagnostic=exc.diagnostic, metrics=exc.metrics,
                          human_review_required=True, contact_accepted=False)
            failures += 1
        else:
            failures = 0
        calls += 1
        write_json(directory / f'result-{run}.json', result)
        if failures >= 2:
            raise ValueError('repeated_draft_quality_failures')
    final = reconcile(directory)
    write_json(directory / 'summary.json', dict(final, calls=calls, retries=0,
        acquisition_calls=0, actual_cost=semantic_spend(directory/'billing', set(), [])))
    return load(directory/'summary.json')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--execute', action='store_true')
    args = parser.parse_args()
    print(json.dumps(pilot(args.output, args.execute), indent=2))
