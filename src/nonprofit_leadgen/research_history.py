"""Operator-reviewed historical dispatch holds, separate from dossier acceptance.

No writer, remote access, run mutation, accounting exclusion or content promotion.
Only trusted local operators may supply these records, never models/source text.
"""
import hashlib
import json
import os
import stat
from datetime import datetime, timezone
from pathlib import Path

from .research_identity import digest


def local_json(path, limit):
    """Bounded regular local files; do not follow final-component symlinks."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise ValueError('invalid_historical_evidence_file')
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise ValueError('oversized_historical_evidence')
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError('duplicate_historical_key')
            result[key] = value
        return result
    return json.loads(raw, object_pairs_hook=unique), hashlib.sha256(raw).hexdigest()


def billing_evidence(record, metrics):
    """Corroborate normalized cost with independently retained response billing.

    The pointer is a bounded list of JSON keys/indices, never executable code.
    A human must establish that the evidence is independent and billing settled;
    a matching copy of a database row alone is not a settlement.
    """
    from .research_continuation import known_cost
    path = Path(record['path'])
    if not path.is_absolute():
        raise ValueError('absolute_billing_evidence_path_required')
    value, fingerprint = local_json(path, 1_000_000)
    pointer = record['metrics_pointer']
    if (fingerprint != record['sha256'] or not isinstance(pointer, list) or len(pointer) > 10
            or any(type(k) not in (str, int) for k in pointer)):
        raise ValueError('invalid_historical_billing_binding')
    for key in pointer:
        if not ((isinstance(value, dict) and type(key) is str)
                or (isinstance(value, list) and type(key) is int and 0 <= key < len(value))):
            raise ValueError('invalid_historical_billing_pointer')
        value = value[key]
    if (not isinstance(value, dict) or value.get('request_id') != metrics['request_id']
            or value.get('cost_kind') != 'actual' or not known_cost(value.get('actual_cost'))
            or value['actual_cost'] != metrics['actual_cost']
            or not isinstance(metrics.get('usage'), dict)
            or not known_cost(metrics['usage'].get('cost'))
            or metrics['usage']['cost'] != metrics['actual_cost']
            or not isinstance(value.get('usage'), dict)
            or not known_cost(value['usage'].get('cost'))
            or value['usage']['cost'] != value['actual_cost']):
        raise ValueError('inconsistent_historical_billing_evidence')


def resolved_history(db, row, metrics):
    """Require exact historical bindings and explicit settled-billing/safety review.

    Missing records retain existing stops. Invalid or stale records fail closed.
    This does not alter current-batch quarantine or any positive-use validator.
    """
    from .research_continuation import scope_path, stored_scope, timestamp
    path = scope_path(db)
    if path is None:
        return False
    path = Path(str(path).removesuffix('.continuation-scope.json') + '.historical-resolutions.json')
    try:
        record, _ = local_json(path, 64_000)
    except FileNotFoundError:
        return False
    if (not isinstance(record, dict) or type(record.get('version')) is not int or record['version'] != 1
            or record.get('database') != str(path).removesuffix('.historical-resolutions.json')
            or record.get('scope_sha256') != digest(stored_scope(db))
            or not isinstance(record.get('runs'), dict)):
        raise ValueError('invalid_historical_resolution_binding')
    resolution = record['runs'].get(str(row['run_id']))
    if resolution is None:
        return False
    if (not isinstance(resolution, dict) or row['status'] not in ('incomplete', 'failed')
            or row['error_code'] not in ('dossier_validation_failed', 'provider_incomplete')
            or resolution.get('row_sha256') != digest(dict(row))
            or resolution.get('disposition') != 'historical_dispatch_only'
            or resolution.get('billing_settled') is not True
            or resolution.get('systemic_security_review') != 'resolved'
            or resolution.get('unresolved_concerns') != []
            or any(not isinstance(resolution.get(k), str) or not 1 <= len(resolution[k].strip()) <= 4000
                   for k in ('reviewer', 'billing_basis', 'concerns_and_resolution'))
            or not timestamp(row['completed_at']) <= timestamp(resolution['reviewed_at']) <= datetime.now(timezone.utc)):
        raise ValueError('unresolved_or_inconsistent_historical_review')
    billing_evidence(resolution['billing_evidence'], metrics)
    return True


def resolved_semantic(directory, attempt, intent, final):
    """Hash-bound content-only historical clearance; all financial checks still run.

    Reuses the historical review/billing evidence contract. Never clears a journal
    for reuse by the transport or promotes its rejected output.
    """
    from .research_continuation import timestamp
    directory = Path(directory).resolve()
    try:
        record, _ = local_json(directory / 'historical-resolutions.json', 64_000)
    except FileNotFoundError:
        return False
    if (record.get('version') != 1 or record.get('journal') != str(directory)
            or not isinstance(record.get('attempts'), dict)):
        raise ValueError('invalid_semantic_resolution_binding')
    review = record['attempts'].get(attempt)
    if review is None:
        return False
    if (not isinstance(review, dict) or final['stop'] is not True
            or final['diagnostic'] != dict(stage='openrouter_semantic',
                code='invalid_provider_response', systemic=True)
            or review.get('intent_sha256') != digest(intent)
            or review.get('settlement_sha256') != digest(final)
            or review.get('disposition') != 'historical_dispatch_only'
            or review.get('failure_class') != 'content_only'
            or review.get('billing_settled') is not True
            or review.get('systemic_security_review') != 'resolved'
            or review.get('unresolved_concerns') != []
            or any(not isinstance(review.get(k), str) or not 1 <= len(review[k].strip()) <= 4000
                   for k in ('reviewer', 'billing_basis', 'concerns_and_resolution'))
            or not timestamp(final['settled_at']) <= timestamp(review['reviewed_at']) <= datetime.now(timezone.utc)):
        raise ValueError('unresolved_or_inconsistent_semantic_review')
    billing_evidence(review['billing_evidence'], final['metrics'])
    return True
