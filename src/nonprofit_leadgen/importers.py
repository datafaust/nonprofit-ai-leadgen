"""Two local source adapters. No fetching, enrichment, inference, or sending."""
import csv
import hashlib
import json
import re
import sqlite3
import time
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from .campaigns import enroll
from .contacts import email_address, observe_contact
from .migrations import read_only
from .normalize import clean, identity_key, phone, website, zip_code, borough
from .storage import persist_organization

TRACKER_MAPPING = {
    'name': 'business', 'organization_type': 'type', 'contact_name': 'name',
    'role': 'title', 'email': 'email', 'phone': 'phone',
    'contacted': 'contacted when', 'responded': 'responded', 'notes': 'notes',
}
MAX_ROWS = 100_000
MAX_FIELD = 8000


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=True).encode()).hexdigest()


def _bounded(row):
    if len(row)>100 or any(not isinstance(k,str) or len(k)>200 for k in row):
        raise ValueError('invalid source fields')
    return {k: str(v) if v is not None else '' for k,v in row.items()}


def yelp_zip(value):
    # This US-only legacy source serialized ZIPs as decimal text, losing leading zeroes.
    if re.fullmatch(r'[0-9]{4,5}\.0', value):
        return value[:-2].zfill(5)
    return zip_code(value)


def yelp_records(path):
    if Path(path).stat().st_size > 256 * 1024 * 1024:
        raise ValueError('business source exceeds 256 MiB')
    with closing(read_only(path)) as db:
        db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 1_000_000)
        deadline=time.monotonic()+60
        db.set_progress_handler(lambda: int(time.monotonic()>deadline),10000)
        if not any(r[1]=='businesses' and r[2]=='table' for r in db.execute('PRAGMA table_list')):
            raise ValueError('businesses must be an ordinary SQLite table')
        required = {'yelp_id','name','address1','zip_code','city','website','real_website','phone_number','email','category_term'}
        if not required <= {r[1] for r in db.execute('PRAGMA table_info(businesses)')}:
            raise ValueError('unsupported businesses schema')
        for index, row in enumerate(db.execute('SELECT * FROM businesses')):
            if index >= MAX_ROWS:
                raise ValueError('source row limit exceeded')
            payload = _bounded({k:row[k] for k in row.keys() if k not in ('image_url','latitude','longitude','form_only')})
            value = lambda key: payload.get(key,'')
            official = website(value('real_website'))
            # Listing URLs never become organization websites, even if mislabeled real_website.
            if official and (urlsplit(official).hostname or '').lower().removeprefix('www.').endswith('yelp.com'):
                official = None
            yield dict(source='yelp', source_id=value('yelp_id').strip(), payload=payload,
                       name=clean(value('name'),300), street_address=clean(value('address1'),300),
                       zip_code=yelp_zip(value('zip_code')) if value('country') in ('','US') else zip_code(value('zip_code')),city=clean(value('city'),100),
                       borough=borough(value('city')), website=official,
                       phone=phone(value('phone_number')),email=email_address(value('email')),
                       category=clean(value('category_term'),300), organization_type='private_business',
                       source_url=website(value('website')) or '',campaign='business_paid',
                       contact_name=None,role=None,contacted=False)


def reported_prior_contact(*values):
    negatives={'','no','none','n/a','not contacted','never','untouched','pending','not yet','false'}
    return any(value.casefold() not in negatives for value in values)


def tracker_records(path, mapping=None):
    mapping = TRACKER_MAPPING if mapping is None else mapping
    allowed = set(TRACKER_MAPPING) | {'source_id','website','street_address','zip_code','city','source','campaign','opportunity'}
    if not isinstance(mapping,dict) or not {'name','email'} <= set(mapping) or set(mapping)-allowed or any(not isinstance(v,str) or len(v)>200 for v in mapping.values()):
        raise ValueError('invalid tracker column mapping')
    if Path(path).stat().st_size > 10 * 1024 * 1024:
        raise ValueError('tracker exceeds 10 MiB')
    with open(path,encoding='utf-8-sig',newline='') as stream:
        reader=csv.reader(stream,strict=True)
        header=next(reader,[])
        if not header or len(header)>100 or any(not h or len(h)>200 for h in header) or len(set(header)) != len(header):
            raise ValueError('missing or duplicate CSV headers')
        if not set(mapping.values()) <= set(header):
            raise ValueError('mapped tracker columns missing')
        for index, cells in enumerate(reader):
            if index >= MAX_ROWS:
                raise ValueError('source row limit exceeded')
            if not cells:
                continue
            payload=dict(zip(header,cells))
            if len(cells)!=len(header):
                yield dict(source='tracker', source_id=digest(cells),payload={'cells':json.dumps(cells)[:MAX_FIELD]},error='malformed_row')
                continue
            get=lambda field: payload.get(mapping.get(field,''),'').strip()
            name=clean(get('name'),300)
            email=email_address(get('email'))
            source_id=get('source_id') if 'source_id' in mapping else digest([(name or '').casefold(),get('email').casefold()])
            kind=get('organization_type').casefold()
            campaign=get('campaign') or {'business':'business_paid','subcontract':'subcontracting','warm':'warm_referrals','referral':'warm_referrals'}.get(kind)
            yield dict(source='tracker',source_id=source_id,payload=payload,name=name,
                       organization_type={'nonprofit':'nonprofit','business':'private_business'}.get(kind,'unknown'),
                       email=email, phone=phone(get('phone')),website=website(get('website')),
                       street_address=clean(get('street_address'),300),zip_code=zip_code(get('zip_code')),
                       city=clean(get('city'),100), source_url='',campaign=campaign,
                       contact_name=clean(get('contact_name'),300),role=clean(get('role'),300),
                       contacted=reported_prior_contact(get('contacted'),get('responded')))


def _find(db, record):
    existing=db.execute('SELECT organization_id FROM source_records WHERE source=? AND source_record_id=?',(record['source'],record['source_id'])).fetchone()
    if existing:
        return existing[0], 'existing_source', []
    candidates=set()
    key=identity_key(record['name'],record.get('street_address'),record.get('zip_code'))
    if key:
        candidates.update(r[0] for r in db.execute('SELECT organization_id FROM organizations WHERE match_key=?',(key,)))
        # Also include collision records deliberately left without keys during migration.
        for r in db.execute('SELECT organization_id,name,street_address,zip_code FROM organizations WHERE name=? COLLATE NOCASE',(record['name'],)):
            if identity_key(r[1],r[2],r[3])==key:
                candidates.add(r[0])
    if record.get('email'):
        email_candidates = db.execute('''SELECT DISTINCT o.organization_id,o.name,o.street_address,o.zip_code FROM organizations o
            LEFT JOIN contact_observations obs USING(organization_id) LEFT JOIN contacts c USING(contact_id)
            WHERE o.name=? COLLATE NOCASE AND (lower(o.email)=? OR c.email=?)''',(record['name'],record['email'],record['email'])).fetchall()
        for row in email_candidates:
            other_key=identity_key(row[1],row[2],row[3])
            if not key or not other_key or key==other_key:
                candidates.add(row[0])
    if len(candidates)>1:
        return None, 'ambiguous_identity', sorted(candidates)
    if candidates:
        return next(iter(candidates)), 'matched', []
    weak=[r[0] for r in db.execute('SELECT organization_id FROM organizations WHERE name=? COLLATE NOCASE',(record['name'],))]
    return None, 'weak_name_overlap' if weak else 'new', weak


def import_records(db, records, source, dry_run=False):
    """One savepoint covers data, review issues and summary; dry-run rolls it all back."""
    if db.in_transaction:
        raise ValueError('commit or rollback before importing')
    summary=Counter({k:0 for k in ('source_records','created_organizations','matched_organizations','existing_sources','created_contacts','created_memberships','history_observations','reported_contacted','issues','rejected','duplicate_prevented')})
    now=datetime.now(timezone.utc).isoformat()
    db.execute('SAVEPOINT lead_import')
    try:
        for record in records:
            summary['source_records']+=1
            payload=record['payload']
            revision=digest(payload)
            source_id=record.get('source_id') or digest(payload)
            record['source_id']=source_id
            def issue(reason, details=None):
                summary['issues']+=1
                # Retain bounded rejected data locally, never in console output or logs.
                details = details if details is not None else payload
                db.execute('INSERT OR IGNORE INTO import_issues VALUES (?,?,?,?,?,?)',(source,source_id,revision,reason,json.dumps(details,ensure_ascii=True),now))
            if any(len(v)>MAX_FIELD or '\x00' in v for v in payload.values()) or len(source_id)>300 or len(payload.get('business',payload.get('name','')))>300 or len(payload.get('address1',''))>300:
                issue('oversized_or_invalid_field',{'revision':revision})
                summary['rejected']+=1
                continue
            if record.get('error') or not record.get('name') or len(record['name'])<2 or (source=='yelp' and not record.get('payload',{}).get('yelp_id','').strip()):
                issue(record.get('error','missing_identity'))
                summary['rejected']+=1
                continue
            org_id, match, candidates=_find(db,record)
            if match=='ambiguous_identity':
                issue(match,{'candidate_ids':candidates,'source_reported':payload})
                summary['rejected']+=1
                continue
            if match=='weak_name_overlap':
                issue(match,{'candidate_ids':candidates})
            if not identity_key(record['name'],record.get('street_address'),record.get('zip_code')) and match!='existing_source':
                issue('incomplete_address_identity',{'review':'source identity retained; no address-based merge'})
            if org_id:
                old=db.execute('SELECT * FROM organizations WHERE organization_id=?',(org_id,)).fetchone()
                if (old['name'].casefold()!=record['name'].casefold() or any(old[field] and record.get(field) and old[field].casefold()!=record[field].casefold() for field in ('street_address','zip_code'))):
                    issue('source_identity_changed',{'organization_id':org_id,'review':'stable source ID retained; canonical identity preserved'})
                if record['organization_type']!='unknown' and old['organization_type'] not in ('unknown',record['organization_type']):
                    issue('organization_type_conflict',{'organization_id':org_id})
                    summary['rejected']+=1
                    continue
                summary['existing_sources' if match=='existing_source' else 'matched_organizations']+=1
                summary['duplicate_prevented']+=1
            else:
                summary['created_organizations']+=1
            org_id=persist_organization(db,record,org_id)
            db.execute('''INSERT OR IGNORE INTO source_records
                (source,source_record_id,organization_id,source_url,claimed_website,extracted_at,extraction_method)
                VALUES (?,?,?,?,?,?,?)''',(source,source_id,org_id,record['source_url'],record.get('website'),now,'local_sqlite' if source=='yelp' else 'curated_csv'))
            summary['created_contacts']+=observe_contact(db,org_id,record.get('email'),record.get('contact_name'),record.get('role'),source,source_id,record['source_url'],now,'local_import')
            if payload.get('email','').strip() and not record.get('email'):
                issue('invalid_email',{'review':'original value retained in source observation'})
            campaign=record.get('campaign')
            if campaign:
                if db.execute('SELECT 1 FROM campaigns WHERE campaign_id=?',(campaign,)).fetchone():
                    summary['created_memberships']+=enroll(db,org_id,campaign,source)
                else:
                    issue('unknown_campaign',{'campaign':campaign})
            elif source=='tracker':
                issue('campaign_unassigned',{'review':'paid/pro bono or relationship intent requires operator decision'})
            inserted=db.execute('INSERT OR IGNORE INTO lead_observations VALUES (?,?,?,?,?,?,?)',(source,source_id,revision,org_id,now,int(record['contacted']),json.dumps(payload,ensure_ascii=True))).rowcount
            summary['history_observations']+=inserted
            summary['reported_contacted']+=int(record['contacted']) * inserted
        if not dry_run:
            db.execute('INSERT INTO import_runs (source,imported_at,summary_json) VALUES (?,?,?)',(source,now,json.dumps(dict(summary))))
        else:
            db.execute('ROLLBACK TO lead_import')
        db.execute('RELEASE lead_import')
    except BaseException:
        db.execute('ROLLBACK TO lead_import')
        db.execute('RELEASE lead_import')
        raise
    return dict(summary)


def import_yelp(db,path,dry_run=False):
    return import_records(db,yelp_records(path),'yelp',dry_run)


def import_tracker(db,path,dry_run=False,mapping=None):
    return import_records(db,tracker_records(path,mapping),'tracker',dry_run)
