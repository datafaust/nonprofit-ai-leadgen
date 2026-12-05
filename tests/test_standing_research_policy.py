"""Standing authorization boundaries; synthetic data and isolated SQLite only."""
import json
from dataclasses import replace
from unittest.mock import Mock

import pytest

from test_research import db, SETTINGS, fake, authorized
from test_qualification import add
from nonprofit_leadgen import research as r, verification as v
from nonprofit_leadgen.research_openrouter import OpenRouterBackend


def approve_dataset(monkeypatch, db):
    config = r.current_config(db, 'business_paid')
    config['source_permissions']['yelp'] = 'approved'
    monkeypatch.setattr(r, 'current_config', lambda *args: config)
    return config


@pytest.mark.parametrize('permission', ['unresolved', 'approved', 'missing'])
def test_imported_dataset_covers_multiple_records_without_grants(db, monkeypatch, permission):
    for i in range(2):
        add(db, website='https://example.org', street_address=f'{i} Example St',
            description='Public organizational description')
    db.commit()
    config = approve_dataset(monkeypatch, db)
    if permission == 'missing':
        config['source_permissions'].pop('yelp')
    else:
        config['source_permissions']['yelp'] = permission
    backend = fake()
    reports = r.run_batch(db, 'business_paid', SETTINGS, limit=2, backend=backend)
    assert [x['status'] for x in reports] == ['completed', 'completed']
    assert db.execute('select count(*) from research_authorizations').fetchone()[0] == 0
    assert db.execute('select count(*) from contacts').fetchone()[0] == 0
    assert db.execute('select count(*) from email_contacts').fetchone()[0] == 0
    assert not any(x['preferred'] for x in r.history(db))
    for call in backend.research.call_args_list:
        assert set(call.args[0]) <= set(r.INPUT_FIELDS)
        assert call.args[0]['description'] == 'Public organizational description'
        assert 'notes' not in json.dumps(call.args[0])


def test_restricted_import_can_use_independent_public_facts_without_fallback(db, monkeypatch):
    oid = add(db, website='https://example.org', description='Restricted import description')
    db.commit()
    config = approve_dataset(monkeypatch, db)
    config['source_permissions']['yelp'] = 'denied'
    assert not r.check_authorization(db, oid, 'business_paid')['allowed']
    public = dict(fields={'name':'Synthetic organization','website':'https://example.org'},
        source_url='https://example.org/about', retrieved_at='2026-12-04T12:00:00+00:00')
    backend = fake()
    assert r.execute(db, oid, 'business_paid', SETTINGS, backend=backend, public_input=public)['status'] == 'completed'
    assert backend.research.call_args.args[0] == public['fields']
    assert json.loads(r.history(db)[0]['configuration_json'])['public_input_provenance'] == public
    public['fields']['notes'] = 'private'
    with pytest.raises(ValueError):
        r.execute(db, oid, 'business_paid', SETTINGS, backend=backend, public_input=public, force=True)


@pytest.mark.parametrize('changes', [dict(provider='Other'), dict(search_engine='parallel'), dict(fetch_engine='openrouter')])
def test_legacy_grants_cannot_expand_standing_destinations(db, changes):
    oid = authorized(db)
    settings = replace(SETTINGS, **changes)
    r.authorize(db, oid, 'business_paid', 'approved', True, 'Historical destination exception', settings=settings)
    backend = fake()
    assert r.execute(db, oid, 'business_paid', settings, backend=backend)['status'] == 'blocked'
    backend.research.assert_not_called()
    with pytest.raises(r.ResearchError, match='destination_authorization'):
        OpenRouterBackend().research({'name':'Synthetic'}, settings)


def test_direct_backend_rejects_private_fields_before_network():
    with pytest.raises(r.ResearchError, match='unapproved_research_fields'):
        OpenRouterBackend().research({'name':'Synthetic','notes':'Private'}, SETTINGS)


def test_standing_acquisition_needs_no_url_grant_and_honors_prohibitions(monkeypatch):
    url = 'https://example.org/about'
    fetch = Mock(return_value=(b'<p>Published services</p>', url))
    monkeypatch.setattr(v, '_fetch_html', fetch)
    docs, receipts, _ = v.acquire([url], None, [])
    assert receipts[0]['status'] == 'retrieved' and docs
    docs, receipts, _ = v.acquire([url], None, docs, [url])
    assert not docs and receipts[0]['status'] == 'disallowed'
    _, receipts, _ = v.acquire(['https://www.yelp.com/biz/synthetic'], None, [])
    assert receipts[0]['status'] == 'disallowed' and fetch.call_count == 1


@pytest.mark.parametrize('url', ['http://127.0.0.1', 'file:///etc/passwd', 'https://user:secret@example.org'])
def test_standing_acquisition_rejects_unsafe_urls(monkeypatch, url):
    fetch = Mock()
    monkeypatch.setattr(v, '_fetch_html', fetch)
    docs, receipts, _ = v.acquire([url], None, [])
    assert not docs and receipts[0]['status'] == 'disallowed'
    fetch.assert_not_called()


def test_standing_batch_still_reserves_before_each_request(db, monkeypatch):
    for i in range(2): add(db, website='https://example.org', street_address=f'{i} Example St')
    db.commit()
    backend = fake(cost=.10)
    reports = r.run_batch(db, 'business_paid', replace(SETTINGS,batch_budget=.25), limit=2, backend=backend)
    assert reports[-1]['status'] == 'budget_stopped' and backend.research.call_count == 1


def test_source_restrictions_apply_to_redirects_before_retrieval(monkeypatch):
    from nonprofit_leadgen.email_grabber import _fetch_html
    calls = []
    def fetch(url, limit):
        calls.append(url)
        if url.endswith('/robots.txt'):
            return v.net.Response(404, None, 'text/plain', b'')
        return v.net.Response(302, '/restricted', 'text/html', b'')
    monkeypatch.setattr(v.net, '_request_once', fetch)
    with pytest.raises(v.net.UnsafeURL, match='source-use'):
        _fetch_html('https://example.org/', 'example.org', {}, {}, lambda _:None,
            restricted_urls=['https://example.org/restricted'])
    assert 'https://example.org/restricted' not in calls


@pytest.mark.parametrize('bad', [{}, {'fields':{}},
    dict(fields={'name':'Synthetic','description':'x'*3001},source_url='https://example.org',retrieved_at='2026-12-04'),
    dict(fields={'name':'Synthetic','city':0},source_url='https://example.org',retrieved_at='2026-12-04'),
    dict(fields={'name':'Synthetic'},source_url='https://www.yelp.com/biz/test',retrieved_at='2026-12-04'),
    dict(fields={'name':'Synthetic'},source_url='https://example.org',retrieved_at='invalid')])
def test_independent_public_input_malformed_or_restricted(db, bad):
    oid = add(db)
    with pytest.raises(ValueError): r.prepare_input(db, oid, bad)


def test_explicit_organization_denial_survives_independent_input(db):
    oid = authorized(db)
    r.authorize(db, oid, 'business_paid', 'denied', True, 'Explicit organization source prohibition')
    public = dict(fields={'name':'Synthetic organization'}, source_url='https://example.org/',
        retrieved_at='2026-12-04T00:00:00+00:00')
    backend = fake()
    assert r.execute(db, oid, 'business_paid', SETTINGS, public_input=public, backend=backend)['status'] == 'blocked'
    backend.research.assert_not_called()


def test_restricted_provider_evidence_is_not_accepted(db):
    from test_research import dossier
    oid = authorized(db)
    data = dossier()
    data['evidence'][0]['url'] = 'https://www.yelp.com/biz/synthetic'
    report = r.execute(db, oid, 'business_paid', SETTINGS, backend=fake(data))
    assert report['status'] == 'failed' and report['metrics']['actual_cost'] == .03
    assert r.history(db)[0]['error_code'] == 'restricted_research_source'
    assert r.history(db)[0]['dossier_json'] is None
    assert db.execute('select count(*) from contacts').fetchone()[0] == 0


def test_local_verification_without_grant_keeps_human_review_pending(db, tmp_path, monkeypatch):
    from test_evidence_verification import source
    oid = add(db, website='https://example.org')
    db.commit()
    run = r.execute(db, oid, 'business_paid', SETTINGS, backend=fake())['run_id']
    before = list(db.iterdump())
    monkeypatch.setattr(v, 'local_runtime', lambda: dict(name=v.MODEL, digest='synthetic'))
    local = Mock(side_effect=lambda targets, docs, as_of: ([dict(
        claim_id=targets[0]['claim_id'], status='insufficient_evidence', citations=[],
        explanation='Synthetic local assessment.', limitations=[])], {}, ''))
    monkeypatch.setattr(v, 'local_semantic', local)
    report = v.verify_research_run(db, run, directory=tmp_path,
        documents=[source('Public site navigation.', url='https://example.org/team')], semantic=True, semantic_backend='ollama')
    assert local.call_count > 0
    assert report['metrics']['local_requests'] == local.call_count
    assert report['supported_factual_subset']['human_review_status'] == 'pending'
    assert list(db.iterdump()) == before
    assert db.execute('select count(*) from research_authorizations').fetchone()[0] == 0
