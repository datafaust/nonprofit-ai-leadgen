"""Read-only feasibility driver. Run offline first; --local uses installed Ollama.

Run from the checkout root. Outputs contain public contacts/excerpts: keep ignored.
The verifier never reads the human evaluation ledgers; compare them afterwards.
"""
import argparse
import json
import os
import re
import time
from collections import Counter
from pathlib import Path

import requests

from verify_evidence import (PROMPT, RESULT_SCHEMA, deterministic, fingerprint,
                             source_documents, validate_individually)

ROOT = Path('data/validation')
OUT = ROOT / 'm318'
MODEL = 'qwen3.8-27b-16k:latest'
AS_OF = '2026-12-04'
SOURCE_FILES = [f'{folder}/{name}.json' for folder, name in (
    ('m313', 'source-review-completed'), ('m314', 'source-review-completed'),
    ('m315', 'source-review-completed'), ('m315', 'source-review-operational-bios'),
    ('m317', 'source-review-completed'))]


def load(path):
    if path.stat().st_size > 1_000_000:
        raise ValueError('input file too large')
    return json.loads(path.read_text())


def save(name, value):
    fd = os.open(OUT / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w') as f:
        json.dump(value, f, ensure_ascii=False, indent=2, allow_nan=False)


def targets_for(run, dossier):
    """Fixed purposive population design, using original fields, never review labels.

    Historical IDs permit later joins. Group paths are provenance only: the primary
    exact statement is assessed. Numerical subclauses are split without paraphrase.
    """
    targets = []
    evidence = {e['id']: e for e in dossier['evidence']}

    def add(key, path, category, priority, text=None):
        m = re.fullmatch(r'(\w+)\[(\d+)\]', path)
        item = dossier[m[1]][int(m[2])] if m else dossier[path]
        original = item.get('text') or (' / '.join(item[k] for k in ('name', 'role', 'email'))
                    if category == 'contact' else json.dumps(item, ensure_ascii=False))
        row = dict(claim_id=f'run{run}-{key}', reference_id=key, original_run_id=run,
                   claim_path=path, original_claim=original,
                   claim=text if text is not None else original,
                   category=category, priority=priority, evidence_ids=item['evidence_ids'],
                   candidate_source_urls=[evidence[x]['url'] for x in item['evidence_ids']])
        if category == 'leader':
            name, role = item['text'].rstrip('.').split(' — ', 1)
            row.update(name=name, role=role)
        if category == 'contact':
            row.update({k: item[k] for k in ('name', 'role', 'email')})
        targets.append(row)

    for i, leader in enumerate(dossier['leadership']):
        if 'Katie' not in leader['text']:
            add(f'leader-{i}', f'leadership[{i}]', 'leader', 1)
    for i in range(len(dossier['professional_contacts'])):
        add(f'contact-{i}', f'professional_contacts[{i}]', 'contact', 1)
    for i in range(len(dossier['locations'])):
        add(f'location-{i}', f'locations[{i}]', 'location', 2)
    if run == 6:
        for key, path in [('intake', 'observed_workflows[0]'), ('followup', 'observed_workflows[1]'),
                          ('relationship', 'observed_workflows[2]'), ('service-limits', 'observed_workflows[3]'),
                          ('office-integration', 'operational_signals[1]'), ('general-contact', 'operational_signals[2]'),
                          ('public-resources', 'services[3]')]:
            add(key, path, 'operational', 2)
        add('scale-0', 'scale_indicators[0]', 'context', 3)
        add('scale-1', 'scale_indicators[1]', 'numerical', 3)
        for i, key in enumerate(('appointment', 'federal-laws')):
            add(key, f'recent_activity[{i}]', 'recent_activity', 3)
    else:
        for key, path in [('intake', 'observed_workflows[0]'), ('policy', 'observed_workflows[1]'),
                          ('resources', 'observed_workflows[2]'), ('multi-state', 'operational_signals[2]')]:
            add(key, path, 'operational', 2)
        add('priority-population', 'customer_types[2]', 'context', 3)
        add('student-service', 'customer_types[1]', 'operational', 2)
        add('founded', 'scale_indicators[0]', 'context', 3)
        add('reach', 'scale_indicators[1]', 'numerical', 3)
        for i in range(len(dossier['recent_activity'])):
            add(f'recent-{i}', f'recent_activity[{i}]', 'recent_activity', 3)
    clauses = dossier['scale_indicators'][2]['text'].split(', ')
    for key, clause in zip(('pregnancy-laws', 'family-leave', 'sick-time'), clauses[-3:]):
        add(key, 'scale_indicators[2]', 'numerical', 3, clause)
    assert len(targets) == (31 if run == 6 else 29)
    add('identity', 'organization_identity', 'identity', 1)
    add('core-service', 'services[0]', 'operational', 2)
    for i, page in enumerate(dossier['investigated_pages']):
        row = dict(claim_id=f'run{run}-coverage-{i}', reference_id=f'coverage-{i}',
                   original_run_id=run, claim_path=f'investigated_pages[{i}]',
                   original_claim=page['url'], claim=page['url'], category='coverage', priority=3,
                   evidence_ids=page['evidence_ids'], source_url=page['url'],
                   candidate_source_urls=[evidence[x]['url'] for x in page['evidence_ids']])
        targets.append(row)
    return targets, evidence


def local_batch(targets, documents, index):
    # Only the already-installed local model, fixed loopback, no proxy/redirects/tools.
    useful = {u for t in targets for u in t['candidate_source_urls']}
    docs = [d for d in documents if d['url'] in useful]
    quoted = dict(as_of=AS_OF, recent_window_start='2025-12-04', claims=targets, sources=docs)
    content = json.dumps(quoted, ensure_ascii=False)
    if len(content.encode()) > 90_000:
        raise ValueError('verification input too large')
    request = dict(model=MODEL, stream=False, think=False, keep_alive='10m',
                   options=dict(temperature=0, seed=42, num_ctx=16384, num_predict=3000),
                   format=RESULT_SCHEMA, messages=[dict(role='system', content=PROMPT),
                   dict(role='user', content='QUOTED UNTRUSTED DATA\n' + content)])
    save(f'local-{index}-input.json', request)
    started = time.monotonic()
    with requests.Session() as session:
        session.trust_env = False
        with session.post('http://127.0.0.1:11434/api/chat', json=request,
                          timeout=(3, 180), stream=True, allow_redirects=False) as response:
            response.raise_for_status()
            chunks, total = [], 0
            for chunk in response.iter_content(4096):
                total += len(chunk)
                if total > 100_000 or time.monotonic() - started > 200:
                    raise ValueError('local response limit')
                chunks.append(chunk)
    body = json.loads(b''.join(chunks))
    # Never retain private thinking or an unrestricted HTTP envelope.
    metrics = {k: body.get(k) for k in ('model', 'done', 'done_reason', 'total_duration',
               'load_duration', 'prompt_eval_count', 'eval_count', 'eval_duration')}
    metrics.update(wall_seconds=time.monotonic() - started, input_sha256=fingerprint(content), cost_usd=0)
    save(f'local-{index}-metrics.json', metrics)
    answer = json.loads(body['message']['content'])
    save(f'local-{index}-answer.json', answer)
    if body.get('done_reason') != 'stop':
        raise ValueError('incomplete local inference')
    return validate_individually(answer, targets, docs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--local', action='store_true')
    args = parser.parse_args()
    OUT.mkdir(mode=0o700, exist_ok=True)
    if args.local:
        documents = load(OUT / 'sources.json')
        all_targets = load(OUT / 'targets.json')
        results = load(OUT / 'deterministic.json')['results']
        run_local(all_targets, results, documents)
        return
    documents = []
    for name in SOURCE_FILES:
        documents.extend(source_documents(load(ROOT / name), name))
    all_targets, results, evidence_by_run = [], [], {}
    started = time.monotonic()
    for run, folder in ((6, 'm315'), (8, 'm317')):
        targets, evidence = targets_for(run, load(ROOT / folder / 'candidate-dossier.json'))
        evidence_by_run[run] = evidence
        all_targets.extend(targets)
        results.extend(deterministic(t, evidence, documents, AS_OF) for t in targets)
    save('sources.json', documents)
    save('targets.json', all_targets)
    save('deterministic.json', dict(seconds=time.monotonic() - started, results=results))
    print(json.dumps(dict(targets=len(all_targets), statuses=dict(Counter(r['status'] for r in results)))))


def run_local(all_targets, results, documents):
    lookup = {r['claim_id']: r for r in results}
    pending = [t for t in all_targets if t['category'] != 'coverage' and lookup[t['claim_id']]['status']
               in ('insufficient_evidence', 'partially_supported')]
    # Consecutive batches preserve experiment order; no adaptive prompt/rule tuning.
    semantic = []
    for i in range(0, len(pending), 4):
        batch = pending[i:i + 4]
        try:
            rows = local_batch(batch, documents, i // 4)
            semantic.extend(rows)
            print('local batch', i // 4, dict(Counter(r['status'] for r in rows)), flush=True)
        except (ValueError, KeyError, requests.RequestException) as exc:
            save(f'local-{i // 4}-failure.json', dict(error_type=type(exc).__name__,
                 message='Batch unavailable or rejected by local validation; no automatic retry.',
                 claim_ids=[t['claim_id'] for t in batch]))
            print('local batch', i // 4, 'unavailable/rejected', flush=True)
    save('semantic.json', semantic)


if __name__ == '__main__':
    main()
