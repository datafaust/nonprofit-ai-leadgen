"""Synthetic one-shot runner tests. Retained data is never a test fixture."""
import importlib.util
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest

from nonprofit_leadgen.verification import write_json
from test_opportunity_analysis import bundle

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import evaluate_opportunities as pilot


@pytest.fixture
def harness(tmp_path, monkeypatch):
    checkpoint = tmp_path / 'dispatch.json'
    monkeypatch.setattr(pilot, 'CHECKPOINT', checkpoint)
    monkeypatch.setattr(pilot, 'reconcile', Mock(return_value=dict(spent=pilot.BASE_SPEND, remaining=pilot.REMAINING)))
    def bundles(directory):
        (directory/'m4-recheck').mkdir()
        write_json(directory/'m4-recheck/manifest.json', dict(inputs={}))
        return [(i,bundle()) for i in (10,11,12,15)]
    monkeypatch.setattr(pilot, 'bundles', bundles)
    monkeypatch.setattr(pilot, 'load_project_env', Mock())
    return tmp_path


def test_dry_run_never_instantiates_provider(harness, monkeypatch):
    factory = Mock(); monkeypatch.setattr(pilot, 'OpportunityAnalyzer', factory)
    result = pilot.pilot(harness/'preview')
    assert sum(result['reservations']) < .10
    factory.assert_not_called(); pilot.load_project_env.assert_not_called()
    assert not pilot.CHECKPOINT.exists()


def test_reservations_exceed_ceiling_stop_before_provider(harness, monkeypatch):
    factory = Mock(); monkeypatch.setattr(pilot, 'OpportunityAnalyzer', factory)
    monkeypatch.setattr(pilot, 'reservation', lambda b:.026)
    with pytest.raises(ValueError, match='reservations_exceed'):
        pilot.pilot(harness/'over', True)
    factory.assert_not_called()
    assert not pilot.CHECKPOINT.exists()


def test_failure_is_not_retried_and_blocks_new_directory(harness, monkeypatch):
    client = Mock(); client.analyze.side_effect = ValueError('incomplete')
    factory = Mock(return_value=client); monkeypatch.setattr(pilot, 'OpportunityAnalyzer', factory)
    with pytest.raises(ValueError, match='incomplete'):
        pilot.pilot(harness/'first', True)
    assert client.analyze.call_count == 1
    assert pilot.CHECKPOINT.exists()
    with pytest.raises(ValueError, match='already_dispatched'):
        pilot.pilot(harness/'second', True)
    assert not (harness/'second').exists()
    assert client.analyze.call_count == 1


def test_four_serial_calls_and_accounting_before_each(harness, monkeypatch):
    client = Mock(); client.analyze.return_value = dict(accepted=False)
    monkeypatch.setattr(pilot, 'OpportunityAnalyzer', Mock(return_value=client))
    monkeypatch.setattr(pilot, 'semantic_spend', Mock(return_value=.004))
    summary = pilot.pilot(harness/'complete', True)
    assert client.analyze.call_count == 4
    assert pilot.reconcile.call_count == 5
    assert summary['actual_cost'] == .004 and summary['calls'] == 4
    assert abs(summary['all_history_remaining'] - (.72709885-.004)) < 1e-9
