"""Aggregate-only Census rehearsal. All writes go to a verified isolated restore."""
import copy
import json
import sqlite3
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from statistics import median
from time import perf_counter

from nonprofit_leadgen.economics import RELEASES, NAICS, context, import_release, load_reference, zip5
from nonprofit_leadgen.migrations import backup_database, read_only
from nonprofit_leadgen.qualification import load_config, rank_campaign, select_batch, summarize
from nonprofit_leadgen.storage import connect
from nonprofit_leadgen.web import create_app
from validate_m2 import fingerprint


def med(values):
    values=[v for v in values if v is not None]
    return round(median(values),3) if values else None


def main(source='data/nonprofits.db', directory='data/census', evaluation='2026-12-04'):
    source=Path(source).resolve()
    dest=Path('data/validation')/('m21-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'))
    dest.mkdir(parents=True,mode=0o700)
    inputs={str(p):fingerprint(p) for p in Path(directory).iterdir() if p.is_file()}
    inputs.update({str(p):fingerprint(p) for p in Path('data/imports').iterdir() if p.is_file()})
    operational=fingerprint(source)
    backup=backup_database(source,dest/'backup.db')
    isolated=backup_database(backup,dest/'isolated.db')
    with closing(read_only(backup)) as original:
        # Every original column/row must survive except explicitly derived membership results/profile adoption.
        baseline={}
        for (table,) in original.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"):
            baseline[table]=([r[1] for r in original.execute(f'PRAGMA table_info({table})')],[tuple(r) for r in original.execute(f'SELECT * FROM {table}')])
    report={'evaluation':evaluation,'operational_sha256':operational,'source_file_fingerprints':inputs,'imports':{},'comparisons':{}}
    base_config=load_config()
    with closing(connect(isolated,migrate_existing=True)) as db:
        start_size=isolated.stat().st_size
        for release in RELEASES:
            start=perf_counter()
            with db:
                result=import_release(db,release,directory)
            result['seconds']=round(perf_counter()-start,4)
            changes=db.total_changes
            start=perf_counter()
            with db:
                repeated=import_release(db,release,directory)
            result['repeat_seconds']=round(perf_counter()-start,4)
            assert repeated['changed']==0 and db.total_changes==changes
            result['repeat_writes']=0
            report['imports'][release]=result
        report['reference_storage_bytes']=isolated.stat().st_size-start_size
        refs=load_reference(db)
        report['quartile_thresholds']=refs['thresholds']
        orgs={r['organization_id']:dict(r) for r in db.execute('SELECT * FROM organizations')}
        coverage=Counter();missing=Counter()
        for org in orgs.values():
            code=zip5(org.get('zip_code'))
            c=context(org,refs)
            coverage['organizations']+=1
            coverage['postal_zip_present']+=bool((org.get('zip_code') or '').strip())
            coverage['zip5_valid']+=bool(code)
            coverage['coordinates']+=org.get('latitude') is not None and org.get('longitude') is not None
            for k in ('acs_match','zbp_match'):
                coverage[k]+=bool(c[k])
            for k in ('income','income_moe','households','per_capita','pct_150k','pct_200k','employment','establishments','payroll_dollars','payroll_per_employee','income_quartile','establishments_quartile'):
                coverage[k]+=c[k] is not None
            coverage['reliable_income_tier']+=c['income_quartile'] is not None
            coverage['income_top_coded']+=c['income_status'].startswith('top_coded')
            if not code:missing['missing_or_invalid_zip']+=1
            elif not c['zbp_match']:missing['valid_zip_without_zbp']+=1
            if code and not c['acs_match']:missing['valid_zip_without_zcta']+=1
            if c['acs_match'] and c['income'] is None:missing['acs_unpublished_income']+=1
        coordinate_source=Path('data/imports/businesses.db')
        if coordinate_source.exists():
            with closing(sqlite3.connect(coordinate_source.resolve().as_uri()+'?mode=ro',uri=True)) as src:
                ids={str(r[0]) for r in src.execute('SELECT yelp_id FROM businesses WHERE latitude BETWEEN -90 AND 90 AND longitude BETWEEN -180 AND 180')}
            coverage['source_linked_coordinates']=len({r[1] for r in db.execute("SELECT source_record_id,organization_id FROM source_records WHERE source='yelp'") if r[0] in ids})
        report['coverage']=dict(coverage);report['missingness']=dict(missing)
        originals,_=rank_campaign(db,'business_paid',base_config,evaluation)
        # Attach context for fair metrics without changing baseline ordering.
        for r in originals:r['economic_context']=context(orgs[r['organization_id']],refs,r['selected_category'])
        original_positions={r['organization_id']:r['rank'] for r in originals}
        def queue_metrics(batch, baseline_ids):
            ids={r['organization_id'] for r in batch}
            metrics={'count':len(batch),'geography':dict(Counter(r['geography'] for r in batch)), 'industry':dict(Counter(r['industry'] for r in batch)),
                     'overlap_original':len(ids & baseline_ids),'new_candidates':len(ids-baseline_ids),
                     'median_absolute_rank_change':med(abs(r['rank']-original_positions[r['organization_id']]) for r in batch)}
            for k in ('income','establishments','employment','employees_per_establishment','payroll_per_employee','pct_5plus'):
                metrics['median_'+k]=med(r['economic_context'][k] for r in batch)
                metrics['missing_'+k]=sum(r['economic_context'][k] is None for r in batch)
            return metrics
        modes=[('original',None),('geography','disabled'),('residential','residential'),('commercial','commercial'),('industry','industry')]
        for version,(name,mode) in enumerate(modes,1):
            config=copy.deepcopy(base_config);config['version']=version
            if mode is not None:config['economics']={'geography':True,'mode':mode}
            start=perf_counter()
            with db:
                rows,changed=rank_campaign(db,'business_paid',config,evaluation,persist=True,adopt=True)
            elapsed=perf_counter()-start
            changes=db.total_changes;start=perf_counter()
            with db:
                again,writes=rank_campaign(db,'business_paid',config,evaluation,persist=True,adopt=True)
            assert writes==0 and rows==again and db.total_changes==changes
            if mode is None:
                assert [r['organization_id'] for r in rows]==[r['organization_id'] for r in originals]
                for r in rows:r['economic_context']=context(orgs[r['organization_id']],refs,r['selected_category'])
            metrics={'seconds':round(elapsed,4),'repeat_seconds':round(perf_counter()-start,4),'writes':changed,'repeat_writes':0,
                     'geography':summarize(rows)['geography'],'eligibility':summarize(rows)['eligibility'],
                     'conflicts':sum('geography_conflict' in r['warnings'] for r in rows),'queues':{},'industry_coverage':{}}
            for category in NAICS:
                group=[r for r in rows if r['selected_category']==category]
                metrics['industry_coverage'][category]={'organizations':len(group),'industry_match':sum(r['economic_context']['industry_establishments'] is not None for r in group),'size_5plus':sum(r['economic_context']['pct_5plus'] is not None for r in group)}
            if name=='geography':
                geography_rows=rows
            for size in (30,100,500):
                groups=('Accounting and financial services','Insurance','Legal services','Construction and trades','Healthcare','Veterinary services')
                allocations={g:size//6+(i<size%6) for i,g in enumerate(groups)}
                selections=[('ranked',{}),('diversified',{'diversify':True,'minimum':'B-'}),('allocated',{'allocations':allocations,'minimum':'B-'})]
                selections += [(category,{'category':category}) for category in ('accounting firm','insurance agency','law office','dental office','veterinarian','construction company')]
                # Exactly the same category constraints and allocations across configurations.
                for label,options in selections:
                    batch=select_batch(rows,limit=size,**options)
                    old=select_batch(originals,limit=size,**options)
                    q=queue_metrics(batch,{r['organization_id'] for r in old})
                    geo_batch=select_batch(geography_rows if name!='original' else originals,limit=size,**options)
                    overlap=len({r['organization_id'] for r in batch}&{r['organization_id'] for r in geo_batch})
                    q.update(overlap_geography=overlap,new_vs_geography=len(batch)-overlap)
                    metrics['queues'][f'{label}_{size}']=q
                    # Local anonymized preview: position and area indicators only; no names, IDs or contacts.
                    preview=[{'position':index,'original_position':original_positions[r['organization_id']],'current_position':r['rank'],'category':r['selected_category'],'geography':r['geography'],**{k:r['economic_context'][k] for k in ('income','establishments','pct_5plus')}} for index,r in enumerate(batch,1)]
                    (dest/f'{name}-{label.replace(" ","_")}-{size}.json').write_text(json.dumps(preview,indent=2)+'\n')
            report['comparisons'][name]=metrics
        # Validate every original fact/history field, including all source records and human decisions.
        for table,(columns,rows) in baseline.items():
            if table=='campaigns':
                assert set(rows)<=set(tuple(r) for r in db.execute('SELECT * FROM campaigns'))
            elif table=='campaign_memberships':
                keep=[i for i,c in enumerate(columns) if c not in ('profile_version','ranking','ranking_json')]
                actual=[tuple(r) for r in db.execute('SELECT '+','.join(columns)+' FROM '+table)]
                assert [tuple(r[i] for i in keep) for r in rows]==[tuple(r[i] for i in keep) for r in actual]
            else:
                assert rows==[tuple(r) for r in db.execute('SELECT '+','.join(columns)+' FROM '+table)],table
        assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
        assert not db.execute('PRAGMA foreign_key_check').fetchall()
        report['all_original_facts_history_and_manual_decisions_preserved']=True
        report['isolated_database_bytes']=isolated.stat().st_size
    client=create_app(isolated).test_client()
    urls=['/research?date='+evaluation+'&zip_geography=yes&economics='+m for m in ('disabled','residential','commercial','industry')]
    urls += ['/research?income_min=100000&income_tier=4&sort=income','/research?commercial_tier=4&sort=establishments','/research?zip_geography=yes&geography=Nassau&batch=yes&limit=100']
    for url in urls:assert client.get(url).status_code==200
    report['viewer_http_checks']=len(urls)
    assert operational==fingerprint(source)
    assert all(fingerprint(p)==digest for p,digest in inputs.items())
    report['operational_and_source_fingerprints_unchanged']=True
    (dest/'aggregate-report.json').write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
    print(dest/'aggregate-report.json')
    print(json.dumps({k:v for k,v in report.items() if k not in ('comparisons','source_file_fingerprints')},indent=2))


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db',default='data/nonprofits.db')
    parser.add_argument('--directory',default='data/census')
    parser.add_argument('--date',default='2026-12-04')
    args=parser.parse_args()
    main(args.db,args.directory,args.date)
