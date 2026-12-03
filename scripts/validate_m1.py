"""Authorized local validation only: originals are read-only, results are aggregate."""
import hashlib,json,sqlite3,time
from contextlib import closing
from pathlib import Path
from datetime import datetime,timezone
from nonprofit_leadgen.migrations import backup_database,read_only,migrate
from nonprofit_leadgen.importers import import_yelp,import_tracker

paths=[Path('data/nonprofits.db'),Path('data/imports/businesses.db'),Path('data/imports/outreach_tracker.csv')]
def filehash(p):
    with p.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()
def tablehash(db,table,columns='*'):
    h=hashlib.sha256()
    for row in db.execute(f'SELECT {columns} FROM {table} ORDER BY rowid'):
        h.update(json.dumps(tuple(row)).encode())
    return h.hexdigest()
def counts(db):
    tables=['organizations','source_records','website_checks','website_email_scans','website_emails','outreach_drafts','email_contacts','contacts','campaign_memberships','lead_observations','import_issues']
    existing={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    return {t:db.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0] for t in tables if t in existing}
start=time.monotonic(); fingerprints={str(p):filehash(p) for p in paths}
with closing(read_only(paths[0])) as original_db:
    original_counts=counts(original_db)
    original_hashes={t:tablehash(original_db,t) for t in original_counts}
ts=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
backup=backup_database(paths[0],f'data/backups/nonprofits-m1-{ts}.db')
work=backup_database(backup,f'data/validation/unified-{ts}.db')
print('Verified backup and isolated restore created',flush=True)
with sqlite3.connect(work) as db:
    db.row_factory=sqlite3.Row;db.execute('PRAGMA foreign_keys=ON')
    before=counts(db)
    assert before==original_counts
    assert {t:tablehash(db,t) for t in before}==original_hashes
    org_columns=','.join(r[1] for r in db.execute('PRAGMA table_info(organizations)') if r[1]!='match_key')
    original={t:tablehash(db,t,org_columns if t=='organizations' else '*') for t in before}
    migrate(db)
    assert original=={t:tablehash(db,t,org_columns if t=='organizations' else '*') for t in before}
    print('Migration preserves all legacy rows except explicitly rebuilt keys',flush=True)
    after_migration=counts(db)
    dry={}
    for label,fn,path in [('yelp',import_yelp,paths[1]),('tracker',import_tracker,paths[2])]:
        before_dry=counts(db); dry[label]=fn(db,path,True); assert counts(db)==before_dry
        print(label,'dry-run',json.dumps(dry[label]),flush=True)
    first={}
    for label,fn,path in [('yelp',import_yelp,paths[1]),('tracker',import_tracker,paths[2])]:
        first[label]=fn(db,path);print(label,'import',json.dumps(first[label]),flush=True)
    after=counts(db)
    repeated={}
    for label,fn,path in [('yelp',import_yelp,paths[1]),('tracker',import_tracker,paths[2])]:
        repeated[label]=fn(db,path);print(label,'repeat',json.dumps(repeated[label]),flush=True)
    assert counts(db)==after
    # Existing sources/histories stay byte-for-byte logically identical, even after both imports.
    for t in ('website_checks','website_email_scans','website_emails','outreach_drafts','email_contacts'):
        assert tablehash(db,t)==original[t]
    # Check every original organization column; imports may fill missing facts, so use original records comparison separately.
    with closing(read_only(paths[0])) as old:
        preserved=0
        for row in old.execute('SELECT * FROM organizations'):
            new=db.execute('SELECT * FROM organizations WHERE organization_id=?',(row['organization_id'],)).fetchone()
            assert new is not None
            for key in row.keys():
                if key!='match_key' and row[key] is not None:
                    assert new[key]==row[key],key
            preserved+=1
        source_preserved=all(tuple(db.execute('SELECT '+','.join(row.keys())+' FROM source_records WHERE source=? AND source_record_id=?',(row['source'],row['source_record_id'])).fetchone())==tuple(row) for row in old.execute('SELECT * FROM source_records'))
    integrity=db.execute('PRAGMA integrity_check').fetchone()[0];fk=len(db.execute('PRAGMA foreign_key_check').fetchall());assert integrity=='ok' and fk==0 and source_preserved
    report=dict(before=before,after_migration=after_migration,first=first,repeated=repeated,final=counts(db),dry_run=dry,
        campaigns=dict(db.execute('SELECT campaign_id,COUNT(*) FROM campaign_memberships GROUP BY campaign_id')),
        organization_types=dict(db.execute('SELECT organization_type,COUNT(*) FROM organizations GROUP BY organization_type')),
        issues=dict(db.execute('SELECT reason,COUNT(*) FROM import_issues GROUP BY reason')),
        source_counts=dict(db.execute('SELECT source,COUNT(*) FROM source_records GROUP BY source')),
        contacts_unverified=db.execute("SELECT COUNT(*) FROM contact_observations WHERE verification_status='unverified'").fetchone()[0],
        preserved_organization_ids=preserved,legacy_source_records_preserved=source_preserved,integrity=integrity,foreign_key_errors=fk)
report['original_files_unchanged']=fingerprints=={str(p):filehash(p) for p in paths};assert report['original_files_unchanged']
report['seconds']=round(time.monotonic()-start,2)
Path('data/validation/m1-results.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report,indent=2),flush=True)
