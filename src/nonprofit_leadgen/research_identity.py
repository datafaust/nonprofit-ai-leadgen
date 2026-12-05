"""Descriptive name relationships and explicit local human replay decisions.

These functions never accept an identity into canonical storage. Source text is
untrusted data; only an operator-supplied adjudication can authorize a narrow replay.
"""
import hashlib
import json
import re
from difflib import SequenceMatcher
from urllib.parse import urlsplit
from datetime import datetime, timezone

NAME_VERSION = 'name-relationship-2'
# No transliteration, fuzzy matching, general punctuation stripping or Unicode folding.
SUFFIX = re.compile(r'^(?P<base>.+?)(?:, *| +)(?P<suffix>inc\.?|incorporated|llc|l\.l\.c\.|pllc|p\.l\.l\.c\.)$', re.I)
DESIGNATOR = re.compile(r'(?:inc\.?|incorporated|llc|l\.l\.c\.|pllc|p\.l\.l\.c\.)', re.I)
SPACE = re.compile(r'[ \t\r\n]+')


def sha256(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True, allow_nan=False))


def classify_names(claimed, reported):
    result = dict(version=NAME_VERSION, claimed=claimed, reported=reported,
                  classification='unclassifiable', acceptance='unresolved', differing_tokens={})
    def normalize(value):
        if (not isinstance(value, str) or not 0 < len(value) <= 300
                or any(ord(c) < 32 and c not in '\t\r\n' for c in value)
                or any(ord(c) > 126 for c in value)):
            return None
        normalized = SPACE.sub(' ', value).strip().lower()
        return normalized if any(c.isalnum() for c in normalized) else None
    left, right = normalize(claimed), normalize(reported)
    if left is None or right is None:
        return result
    def split(value):
        match = SUFFIX.fullmatch(value)
        if match:
            base = match['base']
            suffix = match['suffix']
            # Empty/designator-only bases and stacked legal forms are ambiguous.
            if not any(c.isalnum() for c in base) or DESIGNATOR.fullmatch(base.strip(', ')) or SUFFIX.fullmatch(base):
                return None, suffix
            return base, suffix
        if DESIGNATOR.fullmatch(value):
            return None, value
        return value, None
    lb, ls = split(left); rb, rs = split(right)
    differing = dict(claimed=[], reported=[])
    left_tokens, right_tokens = left.split(), right.split()
    for tag, i, j, k, end in SequenceMatcher(None, left_tokens, right_tokens, autojunk=False).get_opcodes():
        if tag != 'equal':
            differing['claimed'].extend(left_tokens[i:j])
            differing['reported'].extend(right_tokens[k:end])
    result.update(normalized_claimed=left, normalized_reported=right,
                  claimed_suffix=ls, reported_suffix=rs,
                  differing_tokens=differing)
    if not lb or not rb:
        return result
    if left == right:
        result['classification'] = 'normalized_equal'
    elif lb == rb and ((ls is None) != (rs is None) or
            (ls and rs and ls.replace('.', '').replace('incorporated', 'inc') ==
             rs.replace('.', '').replace('incorporated', 'inc'))):
        result['classification'] = 'legal_suffix_variant'
    else:
        result['classification'] = 'material_difference'
    return result


def adjudicated_name(row, diagnostic, candidate, adjudication, sources):
    """Validate explicit human decision, immutable bindings and acquired block refs.

    Reject on any ambiguity. This resolves only identity_name_differs; domain,
    conflict, structural and evidence errors remain independent vetoes.
    """
    from .verification import validate_documents
    from .website_check import research_source_restricted
    required = {'version', 'scope', 'organization_id', 'run_id', 'input_sha256', 'output_sha256',
                'diagnostic_sha256', 'reviewer', 'reviewed_at', 'rationale', 'disposition',
                'context_confirmed', 'contradictions', 'source_refs'}
    a = adjudication
    def reject():
        raise ValueError('invalid, stale or unsupported identity adjudication')
    if not isinstance(a, dict) or set(a) != required or len(json.dumps(a).encode()) > 32000:
        reject()
    if (type(a['version']) is not int or a['version'] != 1 or a['scope'] != 'identity_name_only'
            or type(a['run_id']) is not int or a['run_id'] != row['run_id']
            or a['organization_id'] != row['organization_id']
            or a['input_sha256'] != row['input_fingerprint']
            or a['output_sha256'] != sha256(diagnostic['output_text'])
            or a['diagnostic_sha256'] != digest(diagnostic)):
        reject()
    for field, bound in (('reviewer', 200), ('rationale', 4000), ('reviewed_at', 80)):
        if not isinstance(a[field], str) or not 1 <= len(a[field].strip()) <= bound:
            reject()
    try:
        stamp = datetime.fromisoformat(a['reviewed_at'])
        started = datetime.fromisoformat(row['completed_at'])
        if stamp.tzinfo is None or started.tzinfo is None or not started <= stamp <= datetime.now(timezone.utc):
            reject()
    except (ValueError, TypeError):
        reject()
    if (a['disposition'] not in ('approved', 'rejected', 'unresolved')
            or type(a['context_confirmed']) is not bool or not isinstance(a['contradictions'], list)):
        reject()
    if (row['status'] != 'incomplete' or row['error_code'] not in (None, 'dossier_validation_failed')
            or diagnostic.get('completion_status') != 'completed' or not diagnostic.get('output_complete')
            or diagnostic.get('text_origin') != 'model' or diagnostic.get('artifact_version') != 1
            or row['schema_version'] != 1):
        reject()
    from .research_diagnostics import validate_retention
    validate_retention(diagnostic)
    docs = {d['document_id']: d for d in validate_documents(sources)}
    refs = a['source_refs']
    if not isinstance(refs, list) or not 1 <= len(refs) <= 20:
        reject()
    seen = set()
    urls_to_check = ([e['url'] for e in candidate['evidence']]
                     + [p['url'] for p in candidate['investigated_pages']]
                     + [c['url'] for c in diagnostic['citations']])
    if any(research_source_restricted(u) for u in urls_to_check):
        reject()
    urls = {e['url'] for e in candidate['evidence'] if e['source_type'] == 'first_party'}
    website = diagnostic.get('identity_claims', {}).get('website')
    if not website:
        reject()
    claimed_host = urlsplit(website).hostname
    if not claimed_host:
        reject()
    acquired_blocks = []
    for ref in refs:
        if not isinstance(ref, dict) or set(ref) != {'document_id', 'document_sha256', 'excerpt_index', 'excerpt_sha256'}:
            reject()
        doc = docs.get(ref['document_id'])
        index = ref['excerpt_index']
        if (doc is None or doc['incomplete'] or doc['url'] not in urls
                or research_source_restricted(doc['url']) or research_source_restricted(doc['requested_url'])
                or type(index) is not int or not 0 <= index < len(doc['excerpts'])
                or (ref['document_id'], index) in seen
                or ref['document_sha256'] != digest(doc)
                or ref['excerpt_sha256'] != sha256(doc['excerpts'][index])):
            reject()
        try:
            retrieved = datetime.fromisoformat(doc['retrieved_at'])
            if retrieved.tzinfo is None or retrieved > stamp:
                reject()
        except (ValueError, TypeError):
            reject()
        source_host = urlsplit(doc['url']).hostname
        if not source_host or source_host.removeprefix('www.') != claimed_host.removeprefix('www.'):
            reject()
        acquired_blocks.append(doc['excerpts'][index])
        seen.add((ref['document_id'], index))
    relationship = classify_names(diagnostic.get('identity_claims', {}).get('name'), candidate['organization_identity']['name'])
    # Minimum local corroboration, never a semantic identity decision. Require an
    # acquired first-party block to actually name the reported identity; annotations
    # or a same-domain document containing unrelated text cannot support approval.
    from .verification_checks import normalized
    named = any(' ' + normalized(candidate['organization_identity']['name']) + ' ' in
                ' ' + normalized(block) + ' ' for block in acquired_blocks)
    return (named and a['disposition'] == 'approved' and a['context_confirmed'] and not a['contradictions']
            and relationship['classification'] in ('normalized_equal', 'legal_suffix_variant'))
