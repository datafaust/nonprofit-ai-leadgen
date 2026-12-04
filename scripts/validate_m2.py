"""Aggregate-only M2 rehearsal on a verified, isolated SQLite backup.

Never migrates/writes the operational database. Local snapshots remain ignored.
"""
import hashlib
import json
import sys
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter

from nonprofit_leadgen.categories import category_counts_by_type
from nonprofit_leadgen.migrations import backup_database, read_only
from nonprofit_leadgen.qualification import load_config, rank_campaign, select_batch, summarize
from nonprofit_leadgen.storage import connect
from nonprofit_leadgen.web import create_app


def fingerprint(path):
    digest=hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda:stream.read(1024*1024),b''):
            digest.update(block)
    return digest.hexdigest()


def main(source='data/nonprofits.db', evaluation='2026-12-04'):
    source=Path(source).resolve()
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    directory=Path('data/validation')/('m2-'+stamp)
    directory.mkdir(parents=True,mode=0o700)
    before=fingerprint(source)
    backup=backup_database(source,directory/'backup.db')
    isolated=backup_database(backup,directory/'isolated.db')
    config=load_config()
    report={'evaluation_date':evaluation,'config_version':config['version'],'operational_sha256_before':before}
    with closing(read_only(backup)) as original:
        baseline={table:[tuple(row) for row in original.execute(f'SELECT * FROM {table}')] for table in ('source_records','lead_observations','email_contacts','contacts','contact_observations','website_checks','website_email_scans','website_emails','outreach_drafts')}
        organizations={r['organization_id']:dict(r) for r in original.execute('SELECT * FROM organizations')}
        memberships={tuple(r)[:2]:dict(r) for r in original.execute('SELECT * FROM campaign_memberships')}
        profiles=[tuple(r) for r in original.execute('SELECT * FROM campaigns')]
    with closing(connect(isolated,migrate_existing=True)) as db:
        report['organizations']=len(organizations)
        report['memberships']=len(memberships)
        report['inventory_coverage']=dict(db.execute('''SELECT 'websites',COUNT(*) FROM organizations WHERE trim(COALESCE(website,''))<>''
            UNION ALL SELECT 'descriptions',COUNT(*) FROM organizations WHERE trim(COALESCE(description,''))<>''
            UNION ALL SELECT 'zips',COUNT(*) FROM organizations WHERE trim(COALESCE(zip_code,''))<>''
            UNION ALL SELECT 'email_linked',COUNT(*) FROM organizations o WHERE trim(COALESCE(o.email,''))<>'' OR EXISTS(SELECT 1 FROM contact_observations obs JOIN contacts c USING(contact_id) WHERE obs.organization_id=o.organization_id AND c.email IS NOT NULL) OR EXISTS(SELECT 1 FROM website_emails e WHERE e.organization_id=o.organization_id)
            UNION ALL SELECT 'prior_contact',COUNT(*) FROM organizations o WHERE EXISTS(SELECT 1 FROM email_contacts c WHERE c.organization_id=o.organization_id) OR EXISTS(SELECT 1 FROM lead_observations h WHERE h.organization_id=o.organization_id AND h.reported_contacted=1)'''))
        report['unassigned_organizations']=db.execute('SELECT COUNT(*) FROM organizations o WHERE NOT EXISTS(SELECT 1 FROM campaign_memberships m WHERE m.organization_id=o.organization_id)').fetchone()[0]
        report['organizations_evaluated']=report['organizations']-report['unassigned_organizations']
        counts=category_counts_by_type(db)['']
        report['category_labels']=len([c for c in counts if c is not None])
        report['campaigns']={}
        for campaign in config['campaigns']:
            started=perf_counter()
            with db:
                results,changed=rank_campaign(db,campaign,config,evaluation,persist=True,adopt=True)
            elapsed=perf_counter()-started
            db_changes=db.total_changes
            started=perf_counter()
            with db:
                again,repeated=rank_campaign(db,campaign,config,evaluation,persist=True,adopt=True)
            repeat_elapsed=perf_counter()-started
            assert results==again and repeated==0 and db.total_changes==db_changes
            metrics=summarize(results)
            metrics.update(seconds=round(elapsed,4),repeat_seconds=round(repeat_elapsed,4),writes=changed,repeat_writes=repeated)
            queues={}
            for size in (30,100):
                for mode,options in [('ranked',{}),('focused',{'category':'accounting firm'}),('diversified',{'diversify':True}),('commercial_diversified',{'diversify':True,'minimum':'B-'}),('allocated',{'allocations':{'Accounting and financial services':5,'Insurance':5,'Legal services':5,'Construction and trades':5,'Logistics and warehousing':5,'Veterinary services':5},'diversify':True})]:
                    batch=select_batch(results,limit=size,**options)
                    queues[f'{mode}_{size}']=summarize(batch)
                    assert len(batch)==len({r['organization_id'] for r in batch})<=size
                    assert all(r['eligibility']=='eligible' for r in batch)
            metrics['queues']=queues
            report['campaigns'][campaign]=metrics
        for table,rows in baseline.items():
            assert [tuple(row) for row in db.execute(f'SELECT * FROM {table}')]==rows,table
        for row in db.execute('SELECT * FROM organizations'):
            assert all(row[key]==value for key,value in organizations[row['organization_id']].items())
        for row in db.execute('SELECT * FROM campaign_memberships'):
            old=memberships[(row['organization_id'],row['campaign_id'])]
            assert all(row[key]==value for key,value in old.items() if key not in ('profile_version','ranking'))
        assert set(profiles)<=set(tuple(r) for r in db.execute('SELECT * FROM campaigns'))
        assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
        assert not db.execute('PRAGMA foreign_key_check').fetchall()
        report['integrity']='ok'
        report['foreign_key_errors']=0
    client=create_app(isolated).test_client()
    for url in ('/','/?category=accounting+firm','/research?date='+evaluation,'/research?date='+evaluation+'&batch=yes&diversify=yes&limit=100','/research?campaign=subcontracting&date='+evaluation):
        response=client.get(url)
        assert response.status_code==200,(url,response.status_code)
    report['viewer_http_checks']=5
    report['operational_sha256_after']=fingerprint(source)
    assert before==report['operational_sha256_after']
    report['unchanged_source_and_outreach_history']=True
    report['unchanged_operational_database']=True
    target=directory/'aggregate-report.json'
    target.write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
    print(target)
    # Aggregate metrics only. No real organization names/IDs or contact details.
    print(json.dumps({k:v for k,v in report.items() if k!='campaigns'},sort_keys=True))
    for campaign,metrics in report['campaigns'].items():
        print(campaign,json.dumps({k:v for k,v in metrics.items() if k!='queues'},sort_keys=True))
        for key in ('ranked_30','ranked_100','focused_30','focused_100','diversified_30','diversified_100','allocated_30','allocated_100','commercial_diversified_30','commercial_diversified_100'):
            q=metrics['queues'][key]
            print(key,json.dumps({k:q[k] for k in ('evaluated','priority','industry','geography')},sort_keys=True))


if __name__=='__main__':
    main(*sys.argv[1:])
