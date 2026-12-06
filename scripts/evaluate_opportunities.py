"""One-shot frozen M5 pilot. --execute authorizes four serial no-tools calls.

Default is offline preparation. Output must be new; never resume/retry this pilot.
Uses the existing M4 eligibility/identity replay and existing all-history accounting.
"""
import argparse
import json
import sqlite3
from pathlib import Path

from evaluate_contact_refinement import evaluate, load, sha, ROOT
from nonprofit_leadgen.config import load_project_env
from nonprofit_leadgen.opportunity_analysis import OpportunityAnalyzer, reservation, prepare_input, VERSION
from nonprofit_leadgen.research_continuation import cumulative_spend, stored_scope, semantic_spend
from nonprofit_leadgen.verification import write_json

DATABASE = ROOT / 'm325-naz/isolated.db'
BASE_SPEND = .82879365
REMAINING = .72709885
CEILING = .10
CHECKPOINT = ROOT / 'm5-opportunity-pilot-dispatch.json'


def reconcile():
    with sqlite3.connect(DATABASE.resolve().as_uri() + '?mode=ro', uri=True) as db:
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA query_only=ON')
        scope = stored_scope(db)
        if scope['mode'] != 'shared' or scope['budget'] != 1.5558925:
            raise ValueError('unexpected_all_history_scope')
        total = cumulative_spend(db, billing_directories=scope['directories'])
    if abs(total - BASE_SPEND) > 1e-9:
        raise ValueError('all_history_spending_changed')
    return dict(spent=total, remaining=REMAINING, scope=scope)


def bundles(directory):
    # Fresh local M4 evaluation replays eligibility and Naz adjudication read-only.
    evaluate(directory / 'm4-recheck')
    audit_path = ROOT / 'm326-final-two/combined-claim-audit.json'
    audit = load(audit_path)['claims']
    output = []
    for run in (10, 11, 12, 15):
        context = load(directory / 'm4-recheck' / f'run-{run}.json')
        if context['restrictions'] or not context['research_provenance']['eligibility']['allowed']:
            raise ValueError('organization_held')
        provenance = context['research_provenance']
        receipt = load(Path(provenance['receipt']))
        documents = {d['document_id']:d for d in receipt['sources']}
        rows, excluded = [], []
        for claim in audit:
            if not claim['claim_id'].startswith(f'run{run}-'):
                continue
            if claim['receipt_sha256'] != sha(provenance['receipt']):
                raise ValueError('stale_audit_receipt')
            for ref in claim['citations']:
                doc = documents[ref['document_id']]
                if (doc['excerpts'][ref['excerpt_index']] != ref['quote'] or doc['url'] != ref['source_url']):
                    raise ValueError('stale_audit_citation')
            if claim['disposition'] != 'retain_source_reported':
                excluded.append(claim['claim_id'] + ': ' + claim['disposition'] + '; ' + claim['rationale'])
            elif not any(x in claim['claim_id'] for x in ('leadership[','professional_contacts[')):
                rows.append(claim)
        restrictions = [
            'Source-reported publication only; currentness, internal systems, budgets and buying intent unestablished.',
            'No contact accepted, no purchasing authority established, no outreach authorized.',
            *provenance.get('retained_restrictions', []), *context['evidence_gaps'],
            *excluded]
        bundle = prepare_input(dict(organization=context['organization_name'], claims=rows,
                                    restrictions=restrictions))
        write_json(directory / f'input-{run}.json', dict(public_input=bundle, provenance=provenance,
                   omitted_person_claims=True, audit_sha256=sha(audit_path)))
        output.append((run, bundle))
    return output


def pilot(directory, execute=False):
    if execute and CHECKPOINT.exists():
        raise ValueError('pilot_already_dispatched_do_not_retry')
    directory.mkdir(mode=0o700, parents=False, exist_ok=False)
    accounting = reconcile()
    inputs = bundles(directory)
    reservations = [reservation(b) for _, b in inputs]
    if sum(reservations) > min(CEILING, REMAINING):
        raise ValueError('four_call_reservations_exceed_ceiling')
    manifest = dict(version=VERSION, baseline=accounting, incremental_ceiling=CEILING,
        reservations=reservations, max_calls=4, execute=execute,
        implementation={str(p):sha(p) for p in [Path(__file__),
            Path('src/nonprofit_leadgen/opportunity_analysis.py'),
            Path('src/nonprofit_leadgen/verification_openrouter.py')]})
    write_json(directory / 'manifest.json', manifest)
    if not execute:
        return manifest
    load_project_env()
    write_json(CHECKPOINT, dict(output=str(directory.resolve()), manifest_sha256=sha(directory / 'manifest.json')))
    analyzer = OpportunityAnalyzer(directory, CEILING)
    # The exclusive output directory is the no-restart checkpoint, including crashes.
    for run, bundle in inputs:
        reconcile()
        preserved = load(directory / 'm4-recheck/manifest.json')['inputs']
        if any(sha(path) != fingerprint for path, fingerprint in preserved.items()):
            raise ValueError('retained_evidence_changed')
        if (directory / 'billing').exists():
            spent = semantic_spend(directory / 'billing', set(), []) if (directory / 'billing/allowance.json').exists() else 0
            if spent + reservation(bundle) > min(CEILING, REMAINING):
                raise ValueError('incremental_budget_stopped')
        result = analyzer.analyze(bundle)
        write_json(directory / f'result-{run}.json', result)
    spent = semantic_spend(directory / 'billing', set(), [])
    write_json(directory / 'summary.json', dict(actual_cost=spent,
        all_history_spent=BASE_SPEND+spent, all_history_remaining=REMAINING-spent,
        calls=4, retries=0, acquisition_calls=0))
    return load(directory / 'summary.json')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--execute', action='store_true')
    args = parser.parse_args()
    print(json.dumps(pilot(args.output, args.execute), indent=2))
