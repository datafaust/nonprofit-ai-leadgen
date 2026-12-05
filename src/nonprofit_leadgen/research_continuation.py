"""Fail-closed serial batch isolation; no retry, repair, or reservation release."""
import json
import math
from pathlib import Path
from datetime import datetime

from .research_diagnostics import revalidate, parse_original
from .research_identity import classify_names
from .research_schema import safe_url
from .website_check import research_source_restricted

RECORD_ERRORS = {'identity_name_differs', 'identity_domain_differs', 'identity_uncertain',
                 'identity_conflicting', 'unknown_evidence_reference'}


def known_cost(value):
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


def quarantinable(db, row):
    if row['status'] != 'incomplete' or row['error_code'] not in (None, 'dossier_validation_failed'):
        return False
    try:
        d = json.loads(row['diagnostics_json'])
        if (d['completion_status'] != 'completed' or not d['output_complete']
                or not d['output_retained'] or d['text_origin'] != 'model'
                or d['artifact_truncated'] or d['citations_truncated']
                or d.get('systemic') or d.get('security_signal')):
            return False
        replay = revalidate(db, row['run_id'])
        errors = replay['errors']
        if not errors or any(e['code'] not in RECORD_ERRORS for e in errors):
            return False
        if d['errors'] != errors:
            return False  # Receipt and replay must agree.
        candidate = parse_original(d['output_text'])
        relation = classify_names(d['identity_claims'].get('name'), candidate['organization_identity']['name'])
        if relation['classification'] == 'unclassifiable':
            return False
        # The validator returns its first error. A dangling ref must not mask later
        # unsafe pages, invalid contacts, or explicit source restrictions.
        urls = ([e['url'] for e in candidate['evidence']] + [c['url'] for c in d['citations']]
                + [p['url'] for p in candidate['investigated_pages']])
        if candidate['organization_identity']['website']:
            urls.append(candidate['organization_identity']['website'])
        if any(not safe_url(u) or research_source_restricted(u) for u in urls):
            return False
        from .contacts import email_address
        if any((not c['name'].strip() and not c['email'].strip()) or
               (c['email'] and not email_address(c['email'])) for c in candidate['professional_contacts']):
            return False
        from .research_schema import SECTIONS
        findings = [candidate['organization_identity'], candidate['organization_summary']]
        for section in ('professional_contacts', 'investigated_pages', *SECTIONS):
            findings.extend(candidate[section])
        if any(not f['evidence_ids'] and f.get('kind') not in ('hypothesis', 'unknown')
               and f.get('status') not in ('inaccessible', 'missing') for f in findings):
            return False
        return True
    except (ValueError, TypeError, KeyError, RecursionError):
        return False


def cumulative_spend(db, billing_directory=None):
    """Reconcile existing SQLite research intents and optional semantic journal.

    The opt-in budget is cumulative for the entire research database, plus all
    supplied semantic journal costs. Missing settlements never free reservations.
    """
    total = 0.0
    for row in db.execute('SELECT * FROM research_runs'):
        metrics = json.loads(row['metrics_json'])
        if not isinstance(metrics, dict):
            raise ValueError('invalid_research_metrics')
        diagnostic = json.loads(row['diagnostics_json'] or 'null')
        if (not isinstance(diagnostic, dict) or diagnostic.get('completion_status') != 'completed'
                or diagnostic.get('systemic') or diagnostic.get('security_signal')):
            raise ValueError('incomplete_or_unsafe_provider_output')
        cost = metrics.get('actual_cost')
        if (metrics.get('cost_kind') != 'actual' or not known_cost(cost) or not known_cost(row['reserved_cost'])
                or cost > row['reserved_cost'] or not row['completed_at']
                or metrics.get('retry_count', 0) != 0
                or row['status'] not in ('completed', 'incomplete')):
            raise ValueError('unsettled_or_inconsistent_research_journal')
        if row['status'] == 'incomplete' and not quarantinable(db, row):
            raise ValueError('prior_systemic_or_unknown_failure')
        total += cost
    if billing_directory is not None:
        from .verification import load_json
        directory = Path(billing_directory)
        if not directory.is_dir():
            raise ValueError('missing_semantic_journal')
        reserved = {p.name.removesuffix('-reserved.json'): p for p in directory.glob('*-reserved.json')}
        settled = {p.name.removesuffix('-settled.json'): p for p in directory.glob('*-settled.json')}
        if reserved.keys() != settled.keys():
            raise ValueError('unsettled_or_unmatched_semantic_journal')
        allowance = load_json(directory / 'allowance.json')['budget']
        if not known_cost(allowance) or not 0 < allowance <= .25:
            raise ValueError('invalid_semantic_allowance')
        semantic = 0.0
        # Reconcile spent_before chain in reservation timestamp order.
        entries = [(load_json(path), load_json(settled[key])) for key, path in reserved.items()]
        for intent, final in sorted(entries, key=lambda pair: pair[0]['reserved_at']):
            cost = final['metrics']['actual_cost']
            reservation = intent['reservation']
            reserved_at = datetime.fromisoformat(intent['reserved_at'])
            settled_at = datetime.fromisoformat(final['settled_at'])
            if (reserved_at.tzinfo is None or settled_at.tzinfo is None or reserved_at > settled_at
                    or final['metrics']['input_sha256'] != intent['input_sha256']
                    or not isinstance(intent['input_sha256'], str) or len(intent['input_sha256']) != 64):
                raise ValueError('inconsistent_semantic_binding')
            if (final['stop'] is not False or not known_cost(cost) or not known_cost(reservation)
                    or cost > reservation or not known_cost(intent['spent_before'])
                    or abs(intent['spent_before'] - semantic) > 1e-9
                    or semantic + reservation > allowance + 1e-9):
                raise ValueError('inconsistent_semantic_journal')
            semantic += cost
        total += semantic
    if not known_cost(total):
        raise ValueError('invalid_cumulative_spend')
    return total
