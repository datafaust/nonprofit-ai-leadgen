"""Durable pre-dispatch declarations; real semantic writer, synthetic transports."""
import json
import os
import sqlite3
import subprocess
import sys
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock

import pytest

from nonprofit_leadgen import research
from nonprofit_leadgen import research_continuation as continuation
from nonprofit_leadgen.verification_openrouter import OpenRouterVerifier
from nonprofit_leadgen.verification import load_json
from test_research import db, authorized, SETTINGS
from test_research_completion import backend_sequence
from test_verification_openrouter import transport
from test_evidence_verification import target, source


def semantic_journal(tmp_path, monkeypatch, kind):
    monkeypatch.setenv('OPENROUTER_API_KEY', 'synthetic-scope-test-key')
    backend = transport(lambda b: b['usage'].update(cost=.01))
    verifier = OpenRouterVerifier(tmp_path, .25, transport=backend)
    # Real conservative reservation must cover the original reproduction's $0.01.
    document = source('Our Staff Ava Test Director ava@example.org ' + '界'*1500)
    document['excerpts'] *= 4
    verifier.verify([target()], [document], '2026-12-05')
    directory = tmp_path/'billing'
    assert load_json(next(directory.glob('*-settled.json')))['metrics']['actual_cost'] == .01
    if kind == 'pending':
        next(directory.glob('*-settled.json')).unlink()
    if kind == 'malformed':
        next(directory.glob('*-settled.json')).write_text('{broken')
    return directory


def attempt(db, oid, **kwargs):
    backend = backend_sequence(['good'])
    backend.research = Mock(wraps=backend.research)
    result = research.run_batch(db, 'business_paid', replace(SETTINGS, batch_budget=.25),
        organization_id=oid, backend=backend, continue_record_failures=True, **kwargs)
    backend.research.assert_not_called()
    assert not research.history(db)
    return result


@pytest.mark.parametrize('kind', ['settled', 'pending', 'malformed'])
@pytest.mark.parametrize('restart', ['connection', 'process'])
def test_scope_survives_pre_dispatch_stop_and_reopening(db, tmp_path, monkeypatch, kind, restart):
    journal = semantic_journal(tmp_path, monkeypatch, kind)
    oid = authorized(db)
    first = attempt(db, oid, accounting_mode='shared', billing_directory=journal)
    assert first[0]['status'] == ('budget_stopped' if kind == 'settled' else 'safety_stopped')
    sidecar = continuation.scope_path(db)
    saved = sidecar.read_bytes()
    assert sidecar.stat().st_mode & 0o777 == 0o600
    assert continuation.stored_scope(db) == dict(mode='shared', directories=[str(journal.resolve())], budget=.25)
    dbpath = db.execute('PRAGMA database_list').fetchone()[2]
    before = list(db.iterdump())
    if restart == 'connection':
        reopened = sqlite3.connect(dbpath); reopened.row_factory = sqlite3.Row
        try:
            assert attempt(reopened, oid, accounting_mode='research-only')[0]['status'] == 'safety_stopped'
            assert attempt(reopened, oid, accounting_mode='shared', billing_directories=[])[0]['status'] == 'safety_stopped'
            # The default path cannot omit an already-bound scope either.
            with pytest.raises(ValueError, match='bound continuation'):
                research.execute(reopened, oid, 'business_paid', SETTINGS, backend=Mock())
        finally:
            reopened.close()
    else:
        script = '''
import json, socket, sqlite3, sys
from dataclasses import replace
from unittest.mock import Mock
from nonprofit_leadgen import research
from nonprofit_leadgen.research_types import ResearchSettings

def forbidden(*a, **k): raise AssertionError('network forbidden')
socket.socket.connect = forbidden
socket.socket.connect_ex = forbidden
socket.create_connection = forbidden
with sqlite3.connect(sys.argv[1]) as db:
    db.row_factory = sqlite3.Row
    backend = Mock()
    result = research.run_batch(db, 'business_paid', ResearchSettings(model='openai/gpt-4.1-mini', batch_budget=.25),
        organization_id=sys.argv[2], backend=backend, continue_record_failures=True, accounting_mode='research-only')
    backend.research.assert_not_called()
    assert not research.history(db)
    print(json.dumps(result))
'''
        result = subprocess.run([sys.executable, '-c', script, dbpath, oid],
                                capture_output=True, text=True, check=True, timeout=30)
        assert json.loads(result.stdout)[0]['status'] == 'safety_stopped'
    assert sidecar.read_bytes() == saved and list(db.iterdump()) == before
    # Same declaration still stops for the original reason, without freezing the wrong mode.
    assert attempt(db, oid, accounting_mode='shared', billing_directory=journal)[0]['status'] == first[0]['status']


@pytest.mark.parametrize('mode,paths,budget', [
    ('unknown', [], .25), ('shared', [], .25), ('research-only', ['journal'], .25),
    ('shared', ['missing'], .25), ('shared', ['journal', 'journal'], .25),
    ('research-only', [], True), ('research-only', [], float('nan')),
    ('research-only', [], 0), ('research-only', [], 21),
])
def test_invalid_declaration_does_not_establish_scope(db, tmp_path, mode, paths, budget):
    directory = tmp_path/'journal'; directory.mkdir()
    directories = [str(tmp_path/p) for p in paths]
    with pytest.raises((ValueError, TypeError)):
        continuation.persist_scope(db, mode, directories, budget)
    assert not continuation.scope_path(db).exists()
    continuation.persist_scope(db, 'research-only', [], .25)
    assert continuation.stored_scope(db)['mode'] == 'research-only'


@pytest.mark.parametrize('failure', ['create', 'write', 'file_sync', 'directory_sync'])
def test_persistence_failure_stops_before_reconciliation_or_dispatch(db, monkeypatch, failure):
    oid = authorized(db)
    original_open, original_fsync, original_fdopen = os.open, os.fsync, os.fdopen
    def fail_open(path, flags, *args, **kwargs):
        if str(path).endswith('.continuation-scope.json') and flags & os.O_CREAT:
            raise OSError('synthetic persistence failure')
        return original_open(path, flags, *args, **kwargs)
    def fail_sync(fd):
        import stat
        is_directory = stat.S_ISDIR(os.fstat(fd).st_mode)
        if (failure == 'directory_sync') == is_directory:
            raise OSError('synthetic sync failure')
        original_fsync(fd)
    def fail_fdopen(fd, mode, *args, **kwargs):
        stream = original_fdopen(fd, mode, *args, **kwargs)
        if mode == 'wb':
            stream.write = Mock(side_effect=OSError('synthetic write failure'))
        return stream
    if failure == 'create': monkeypatch.setattr(continuation.os, 'open', fail_open)
    elif failure == 'write': monkeypatch.setattr(continuation.os, 'fdopen', fail_fdopen)
    else: monkeypatch.setattr(continuation.os, 'fsync', fail_sync)
    reconciler = Mock(side_effect=AssertionError('must persist before reconciliation'))
    monkeypatch.setattr(continuation, 'cumulative_spend', reconciler)
    assert attempt(db, oid, accounting_mode='research-only')[0]['status'] == 'safety_stopped'
    reconciler.assert_not_called()


def test_bound_scope_rejects_changed_ceiling_or_journal_before_dispatch(db, tmp_path, monkeypatch):
    journal = semantic_journal(tmp_path, monkeypatch, 'settled'); oid = authorized(db)
    attempt(db, oid, accounting_mode='shared', billing_directory=journal)
    saved = continuation.scope_path(db).read_bytes()
    other = tmp_path/'other'; other.mkdir()
    for paths, budget in [([journal], .5), ([other], .25), ([journal, other], .25)]:
        with pytest.raises(ValueError): continuation.persist_scope(db, 'shared', paths, budget)
        assert continuation.scope_path(db).read_bytes() == saved


@pytest.mark.parametrize('content', ['{broken', '{}', '{"version":2}', '[]'])
def test_corrupt_sidecar_stops_without_overwrite(db, content):
    oid = authorized(db); path = continuation.scope_path(db); path.write_text(content)
    assert attempt(db, oid, accounting_mode='research-only')[0]['status'] == 'safety_stopped'
    assert path.read_text() == content


def test_sidecar_symlink_is_rejected_without_touching_target(db, tmp_path):
    oid = authorized(db); target = tmp_path/'unrelated'; target.write_text('private-local-data')
    continuation.scope_path(db).symlink_to(target)
    assert attempt(db, oid, accounting_mode='research-only')[0]['status'] == 'safety_stopped'
    assert target.read_text() == 'private-local-data'


def test_default_and_preview_do_not_create_scope_sidecars(db):
    oid = authorized(db)
    preview = research.run_batch(db, 'business_paid', SETTINGS, organization_id=oid,
        preview=True, continue_record_failures=True, accounting_mode='research-only')
    assert preview and not continuation.scope_path(db).exists()
    result = research.run_batch(db, 'business_paid', SETTINGS, organization_id=oid, backend=backend_sequence(['good']))
    assert result[0]['status'] == 'completed' and not continuation.scope_path(db).exists()


def test_direct_continuation_binds_before_budget_stop(db, tmp_path, monkeypatch):
    journal = semantic_journal(tmp_path, monkeypatch, 'settled'); oid = authorized(db)
    binding = continuation.accounting_scope(db, 'shared', [journal], .25)
    assert not continuation.scope_path(db).exists()
    backend = Mock()
    with pytest.raises(ValueError, match='exhausted continuation'):
        research.execute(db, oid, 'business_paid', replace(SETTINGS, batch_budget=.25),
                         backend=backend, continuation_accounting=binding)
    backend.research.assert_not_called()
    assert continuation.stored_scope(db)['mode'] == 'shared'
    assert attempt(db, oid, accounting_mode='research-only')[0]['status'] == 'safety_stopped'


def test_existing_scope_read_failure_stops_dispatch(db, monkeypatch):
    oid = authorized(db)
    continuation.persist_scope(db, 'research-only', [], .25)
    path = continuation.scope_path(db); saved = path.read_bytes()
    original_open = os.open
    def failed_read(filename, flags, *args, **kwargs):
        if str(filename).endswith('.continuation-scope.json'):
            raise PermissionError('synthetic scope read failure')
        return original_open(filename, flags, *args, **kwargs)
    monkeypatch.setattr(continuation.os, 'open', failed_read)
    assert attempt(db, oid, accounting_mode='research-only')[0]['status'] == 'safety_stopped'
    assert path.read_bytes() == saved
