"""Frozen four-dossier M4 pilot. Local retained evidence only; no database writes.

Run from the repository root with --output NEW_DIRECTORY (private, exclusive).
Review annotations below are pilot source-publication judgments, not human approval.
No model, acquisition, acceptance, research-history promotion or operational wiring.
"""
import argparse
import hashlib
import json
import sqlite3
from pathlib import Path

from nonprofit_leadgen.contact_refinement import rank_candidates
from nonprofit_leadgen.research_history import local_json
from nonprofit_leadgen.research import check_authorization
from nonprofit_leadgen.research_diagnostics import revalidate
from nonprofit_leadgen.verification import write_json

ROOT = Path('data/validation')


def load(path):
    return local_json(path, 4_000_000)[0]


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def candidate(cid, name='', role='', role_refs=None, channel=None, channel_refs=None):
    return dict(candidate_id=cid, name=name, role=role, role_refs=role_refs or [],
                role_review='source_verified' if role_refs else 'unverified',
                channel=channel, channel_refs=channel_refs or [],
                channel_review='source_verified' if channel_refs else 'unverified',
                association_refs=[], association_review='unverified')


def evaluate(output):
    audit_path = ROOT / 'm326-final-two/combined-claim-audit.json'
    audit = load(audit_path)['claims']
    configs = [
        (10, 'J&W Accounting', 'confirmed', ROOT / 'm323/result-10.json',
         [('leadership[5]', 'Miguel Vargas', 'Chief Technology Officer (CTO)'),
          ('leadership[0]', 'Diego M. Velasquez', 'Co-Owner'),
          ('leadership[4]', 'Nathalie Velasquez', 'Administrative Manager')],
         [('office-phone', 0, 61, 'phone', '(718) 672-2270', 'general_inquiry')]),
        (11, 'Pace Accounting & Tax Services', 'confirmed', ROOT / 'm323/result-11.json', [],
         [('general-email', 2, 16, 'email', 'info@paceaccounting.com', 'general_inquiry'),
          ('support-email', 2, 17, 'email', 'support@paceaccounting.com', 'client_service')]),
        (12, 'Naz Insurance Agency', 'reviewed_alias',
         ROOT / 'm325-naz/hosted-verification/81f68c2997d649da92473cb651c73cb8.json',
         [('leadership[0]', 'Nel Rahimzada', 'principal and owner')],
         [('a-office-phone', 1, 14, 'phone', '(718) 204-8970', 'general_inquiry'),
          ('published-mailbox', 1, 11, 'email', 'nrahimzada@nazinsurance.com', 'general_inquiry')]),
        (15, 'Here To Eternity Veterinary Services', 'confirmed',
         ROOT / 'm326-final-two/source-reviewed-run15.json',
         [('leadership[0]', 'Dr. Aliza Fisse', 'veterinarian')],
         [('practice-phone', 0, 2, 'phone', '(516) 268-7333', 'client_service')]),
    ]
    output.mkdir(mode=0o700, parents=False, exist_ok=False)
    results = []
    inputs = {str(audit_path): sha(audit_path)}
    database = ROOT / 'm325-naz/isolated.db'
    inputs[str(database)] = sha(database)
    for run, name, identity, pointer, roles, channels in configs:
        linked = load(pointer)
        receipt_path = Path(linked.get('receipt', linked.get('original_receipt', pointer)))
        receipt = load(receipt_path)
        inputs.update({str(pointer): sha(pointer), str(receipt_path): sha(receipt_path)})
        docs = receipt['sources']
        rows = []
        for path, person, role in roles:
            claim = next(r for r in audit if r['claim_id'] == f'run{run}-{path}')
            if claim['disposition'] != 'retain_source_reported' or claim['receipt_sha256'] != sha(receipt_path):
                raise ValueError('unreviewed_or_stale_role')
            refs = [{k: c[k] for k in ('document_id', 'excerpt_index', 'quote')} for c in claim['citations']]
            rows.append(candidate(path, person, role, refs))
        for cid, di, bi, kind, value, purpose in channels:
            d = docs[di]
            # Explicit source-publication review of frozen first-party contact blocks.
            # No association with any named person is declared.
            refs = [dict(document_id=d['document_id'], excerpt_index=bi, quote=d['excerpts'][bi])]
            rows.append(candidate(cid, channel=dict(kind=kind, value=value, purpose=purpose), channel_refs=refs))
        provenance = dict(receipt=str(receipt_path), receipt_sha256=sha(receipt_path),
                          dossier_sha256=receipt['dossier_sha256'],
                          research_run_fingerprint=receipt['research_run_fingerprint'],
                          original_status='incomplete' if run == 12 else 'completed',
                          original_audit=str(audit_path), original_audit_sha256=sha(audit_path),
                          channel_review_method='Explicit frozen first-party publication annotations in evaluate_contact_refinement.py; exact block/value validation; no human acceptance.',
                          human_contact_approval='absent')
        # Reuse current eligibility/suppression/prior-contact/source-denial logic.
        # This gate is read only and makes no research or inference request.
        with sqlite3.connect(database.resolve().as_uri() + '?mode=ro', uri=True) as db:
            db.row_factory = sqlite3.Row
            db.execute('PRAGMA query_only=ON')
            original_run = db.execute('SELECT * FROM research_runs WHERE run_id=?', (run,)).fetchone()
            run_fingerprint = hashlib.sha256(json.dumps(dict(original_run), sort_keys=True).encode()).hexdigest()
            if (original_run['organization_id'] != receipt['organization_id'] or receipt['research_run_id'] != run
                    or run_fingerprint != receipt['research_run_fingerprint']):
                raise ValueError('cross_organization_receipt')
            gate = check_authorization(db, receipt['organization_id'], original_run['campaign_id'])
        db.close()
        provenance.update(database=str(database), database_sha256=inputs[str(database)], eligibility=gate)
        if run == 12:
            adjudication = ROOT / 'm325-naz/human-identity-adjudication.json'
            decision = load(adjudication)
            if (decision['disposition'] != 'approved' or decision['scope'] != 'identity_name_only'
                    or decision['run_id'] != run or decision['organization_id'] != receipt['organization_id']):
                raise ValueError('identity_review_mismatch')
            inputs[str(adjudication)] = sha(adjudication)
            identity_sources = ROOT / 'm325-naz/sources.json'
            inputs[str(identity_sources)] = sha(identity_sources)
            with sqlite3.connect(database.resolve().as_uri() + '?mode=ro', uri=True) as db:
                db.row_factory = sqlite3.Row
                db.execute('PRAGMA query_only=ON')
                replay = revalidate(db, run, adjudication=decision, sources=load(identity_sources))
            db.close()
            if replay['outcome'] != 'passed' or not replay['adjudication_applied']:
                raise ValueError('identity_adjudication_not_applicable')
            provenance.update(identity_adjudication=str(adjudication), identity_sha256=sha(adjudication),
                              retained_restrictions=['Original Run 12 remains incomplete; identity-name review only.',
                                                     'Person-role-mailbox association remains unaccepted.',
                                                     'Directory publisher contact details excluded.'])
        original_dossier = (json.loads(original_run['dossier_json']) if original_run['dossier_json'] else
                            json.loads(original_run['diagnostics_json'])['candidate_json'])
        bundle = dict(version=1, organization_id=receipt['organization_id'], organization_name=name,
                      verified_website=original_dossier['organization_identity']['website'],
                      run_id=run, identity_status=identity, restrictions=gate['blockers'],
                      research_provenance=provenance,
                      documents=docs, candidates=rows)
        result = rank_candidates(bundle)
        if run == 11:
            result['evidence_gaps'].append('Christopher Pace association appears; President title and other team roles lack verified support.')
        if run == 12:
            result['evidence_gaps'].append('Named mailbox is an organizational inquiry channel only; owner association remains held.')
        if run == 15:
            result['evidence_gaps'].append('Published phone serves sensitive client care; no general business inquiry route established. Veterinarian does not establish ownership.')
        write_json(output / f'run-{run}.json', result)
        results.append(dict(run_id=run, organization=name, outcome=result['outcome'],
                            recommendation=result['recommended_candidate_id'], accepted=result['accepted']))
    if any(sha(p) != h for p, h in inputs.items()):
        raise ValueError('retained_input_changed')
    implementation = [Path(__file__), Path(__file__).resolve().parents[1] / 'src/nonprofit_leadgen/contact_refinement.py']
    write_json(output / 'manifest.json', dict(inputs=inputs, implementation={str(p): sha(p) for p in implementation}, results=results, paid_calls=0,
                                             acquisition_calls=0, database_writes=0))
    return results


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    print(json.dumps(evaluate(parser.parse_args().output), indent=2))
