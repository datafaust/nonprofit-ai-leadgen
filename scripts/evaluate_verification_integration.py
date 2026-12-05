"""Offline legacy-answer regression with final production support gates.

Only --directory output is written. Inputs are the M3.1c.1 experiment inventory
and saved local answers, never reviewer labels. No fetching, inference or DB writes.
"""
import argparse
from pathlib import Path
from collections import Counter

from nonprofit_leadgen.verification import load_json, write_json, support_gates
from nonprofit_leadgen.verification_checks import validate_individually


def replay(source, directory, as_of):
    source, directory = Path(source), Path(directory)
    documents = load_json(source/'sources.json')
    targets = {t['claim_id']:t for t in load_json(source/'targets.json')}
    semantic = []
    for i in range(9):
        request = load_json(source/f'local-{i}-input.json')
        import json
        data = json.loads(request['messages'][1]['content'].split('\n',1)[1])
        semantic.extend(validate_individually(load_json(source/f'local-{i}-answer.json'),data['claims'],data['sources']))
    byid = {r['claim_id']:r for r in semantic}
    rows = [support_gates(targets[r['claim_id']],byid.get(r['claim_id'],r),documents,as_of)
            for r in load_json(source/'deterministic.json')['results']]
    directory.mkdir(mode=0o700,parents=True,exist_ok=True)
    report = dict(as_of=as_of,mode='saved-answer replay, no inference',results=rows,
        statuses=dict(Counter(r['status'] for r in rows)),
        invalid_semantic_results=sum(r.get('local_validation')=='rejected' for r in semantic))
    write_json(directory/'legacy-regression.json',report)
    return {k:v for k,v in report.items() if k!='results'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',required=True)
    parser.add_argument('--directory',required=True)
    parser.add_argument('--as-of',required=True)
    args = parser.parse_args()
    print(replay(args.source,args.directory,args.as_of))


if __name__ == '__main__':
    main()
