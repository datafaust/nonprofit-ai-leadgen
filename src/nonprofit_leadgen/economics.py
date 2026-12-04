"""Pinned public Census reference data. Dataset cells are data, never instructions."""
import csv
import hashlib
import io
import ipaddress
import json
import math
import os
from pathlib import Path
import re
import socket
import time
import zipfile
from contextlib import contextmanager
from datetime import datetime, timezone

import requests

ACS_BASE = 'https://www2.census.gov/programs-surveys/acs/summary_file/2024/table-based-SF/data/5YRData/'
FILES = {f'acs-{table}': ACS_BASE + f'acsdt5y2024-{table}.dat' for table in ('b19001','b19013','b19301')}
FILES.update({f'zbp-{kind}': f'https://www2.census.gov/programs-surveys/cbp/datasets/2023/zbp23{kind}.zip' for kind in ('totals','detail')})
# SHA-256 observed from pinned official HTTPS downloads on 2026-12-04.
# Revisions require explicit review and a new release identity/parser update.
SOURCE_SHA256 = {
    "acsdt5y2024-b19301.dat": "9fc107e98fee7fa49bb8314560205569184fad65fb64b80adb5c5bdd83ccc409",
    "zbp23totals.zip": "109c181205bef49a972935fa059d8b067754cb4a0c2fceff7280b4b3c665e6e8",
    "acsdt5y2024-b19013.dat": "b25a176b0e6c339b6f3a2a0d3d8446bf06f5f080b4395993ec9a8313efb1c229",
    "acsdt5y2024-b19001.dat": "1af421b3b9d0f85dbd938cd518ad5d01c693fa2870f24e1089552ea5c1e6683f",
    "zbp23detail.zip": "bbed2edd444e8b35c36a100e4dd846ce18e7c36660d6ba8f1f14743a67596809"
}
RELEASES = {'acs-2024': ('acs_zcta_economics', tuple(k for k in FILES if k.startswith('acs-')), '2020-2024'),
            'zbp-2023': ('zbp_zip_economics', ('zbp-totals',), '2023'),
            'industry-2023': ('zbp_zip_industries', ('zbp-detail',), '2023; NAICS 2017')}
# Broad source labels imply only these comparison industries, never verified business activities.
NAICS = {'accounting firm':'5412//', 'insurance agency':'524210', 'law office':'541110',
         'construction company':'23----', 'consulting firm':'5416//', 'warehouse':'493///',
         'trucking company':'484///', 'veterinarian':'541940', 'dental office':'621210',
         'it services':'5415//'}
COUNTIES = {'QUEENS':'Queens','KINGS':'Brooklyn','NEW YORK':'Manhattan','BRONX':'Bronx',
            'RICHMOND':'Staten Island','NASSAU':'Nassau','SUFFOLK':'Suffolk'}
REGION = tuple(COUNTIES.values())
OTHER_NY_COUNTIES = set('ALBANY|ALLEGANY|BROOME|CATTARAUGUS|CAYUGA|CHAUTAUQUA|CHEMUNG|CHENANGO|CLINTON|COLUMBIA|CORTLAND|DELAWARE|DUTCHESS|ERIE|ESSEX|FRANKLIN|FULTON|GENESEE|GREENE|HAMILTON|HERKIMER|JEFFERSON|LEWIS|LIVINGSTON|MADISON|MONROE|MONTGOMERY|NIAGARA|ONEIDA|ONONDAGA|ONTARIO|ORANGE|ORLEANS|OSWEGO|OTSEGO|PUTNAM|RENSSELAER|ROCKLAND|ST LAWRENCE|ST. LAWRENCE|SARATOGA|SCHENECTADY|SCHOHARIE|SCHUYLER|SENECA|STEUBEN|SULLIVAN|TIOGA|TOMPKINS|ULSTER|WARREN|WASHINGTON|WAYNE|WESTCHESTER|WYOMING|YATES'.split('|'))
SIZES = ('n<5','n5_9','n10_19','n20_49','n50_99','n100_249','n250_499','n500_999','n1000')
MAX_DOWNLOAD = 256 * 1024 * 1024
MAX_EXPANDED = 600 * 1024 * 1024


def zip5(value):
    """Preserve ZIP leading zeroes. No numeric coercion or edits to original facts."""
    value = str(value or '').strip()
    return value[:5] if re.fullmatch(r'[0-9]{5}(?:-[0-9]{4})?', value) else None


def number(value):
    """Raw cells survive separately, including ACS special codes and ZBP N flags."""
    if value in ('', 'N', 'D', 'S', None):
        return None
    if not re.fullmatch(r'-?[0-9]{1,12}', str(value)):
        raise ValueError('unexpected numeric cell')
    result = int(value)
    return result if result >= 0 else None


def ratio(numerator, denominator, factor=1):
    return factor*numerator/denominator if numerator is not None and denominator is not None and denominator > 0 else None


def download(key, directory, session=None):
    """Only fixed public URLs; reject all redirects. Atomic cache creation, bounded I/O."""
    if key not in FILES:
        raise ValueError('unknown pinned file')
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    target = directory / FILES[key].rsplit('/',1)[1]
    if target.exists():
        return {'file':str(target), 'bytes':target.stat().st_size, 'cached':True}
    addresses = socket.getaddrinfo('www2.census.gov',443,type=socket.SOCK_STREAM)
    if not addresses or any(not ipaddress.ip_address(a[4][0]).is_global for a in addresses):
        raise ValueError('non-public Census destination')
    client = session or requests.Session()
    # Do not use environment proxy/netrc credentials for public dataset acquisition.
    if session is None:
        client.trust_env = False
    partial = target.with_suffix(target.suffix+'.partial')
    start = time.monotonic()
    created = False
    try:
        with client.get(FILES[key], stream=True, allow_redirects=False, timeout=(10,45),
                        headers={'User-Agent':'QTB-local-leadgen/0.1 (manual public Census reference download)'}) as response:
            if response.status_code != 200:
                raise ValueError('Census download failed or redirected')
            mime = response.headers.get('Content-Type','').split(';')[0].lower()
            if mime not in ('','text/plain','text/csv','application/octet-stream','application/zip','application/x-zip-compressed'):
                raise ValueError('unexpected dataset MIME')
            if int(response.headers.get('Content-Length','0')) not in range(MAX_DOWNLOAD+1):
                raise ValueError('oversized response')
            total = 0
            with partial.open('xb') as stream:
                created = True
                os.chmod(partial,0o600)
                for chunk in response.iter_content(65536):
                    total += len(chunk)
                    if total > MAX_DOWNLOAD or time.monotonic()-start > 300:
                        raise ValueError('download budget exceeded')
                    stream.write(chunk)
            if not total:
                raise ValueError('empty dataset')
            partial.rename(target)
        return {'file':str(target),'bytes':total,'seconds':round(time.monotonic()-start,3),'cached':False}
    finally:
        if created:
            partial.unlink(missing_ok=True)
        if session is None:
            client.close()


@contextmanager
def records(path, expected, delimiter=','):
    """Read one exact member without extracting. Bound archive and text complexity."""
    path = Path(path)
    if path.name != expected or path.stat().st_size > MAX_DOWNLOAD:
        raise ValueError('unexpected release filename or file size')
    with path.open('rb') as raw:
        archive = None
        binary = raw
        try:
            if expected.endswith('.zip'):
                archive = zipfile.ZipFile(raw)
                entries = archive.infolist()
                member = expected[:-4]+'.txt'
                if len(entries)!=1 or entries[0].filename!=member or entries[0].file_size>MAX_EXPANDED or entries[0].flag_bits & 1 or entries[0].file_size > max(1,entries[0].compress_size)*200:
                    raise ValueError('unsafe archive')
                binary = archive.open(entries[0])
            text = io.TextIOWrapper(binary,encoding='utf-8-sig',newline='')
            reader = csv.DictReader(text,delimiter=delimiter)
            headers = reader.fieldnames
            if not headers or len(headers)!=len(set(headers)) or len(headers)>100 or any(len(h)>100 for h in headers):
                raise ValueError('invalid headers')
            def bounded():
                consumed = 0
                for index,row in enumerate(reader):
                    consumed += sum(len(v) for v in row.values() if isinstance(v,str))
                    if index>5_000_000 or consumed>MAX_EXPANDED or None in row or any(v is None or len(v)>1000 for v in row.values()):
                        raise ValueError('malformed or oversized dataset')
                    yield row
            yield headers, bounded()
        finally:
            if archive:
                binary.close()
                archive.close()


def parse_acs(directory):
    areas = {}
    for table, count in (('b19013',1),('b19301',1),('b19001',17)):
        expected = f'acsdt5y2024-{table}.dat'
        required = {'GEO_ID'} | {f'{table.upper()}_{kind}{i:03}' for kind in ('E','M') for i in range(1,count+1)}
        with records(Path(directory)/expected,expected,'|') as (headers,rows):
            if set(headers)!=required:
                raise ValueError('incompatible ACS headers')
            seen = set()
            for row in rows:
                geo = row.pop('GEO_ID')
                if not geo.startswith('860'):
                    continue
                match = re.fullmatch(r'860(?:0000|Z200)US([0-9]{5})',geo)
                if not match:
                    raise ValueError('unexpected ZCTA GEO_ID')
                code = match[1]
                if code in seen:
                    raise ValueError('duplicate ACS area')
                seen.add(code)
                for v in row.values():
                    number(v)
                areas.setdefault(code,{}).update(row)
    for code,raw in areas.items():
        yield code, number(raw.get('B19013_E001')), number(raw.get('B19013_M001')), number(raw.get('B19001_E001')), number(raw.get('B19301_E001')), json.dumps(raw,sort_keys=True)


def parse_zbp(directory, industry=False):
    expected = 'zbp23detail.zip' if industry else 'zbp23totals.zip'
    required = {'zip','name','est','city','stabbr','cty_name'} | ({'naics',*SIZES} if industry else {'emp','emp_nf','qp1','qp1_nf','ap','ap_nf'})
    with records(Path(directory)/expected,expected) as (headers,rows):
        if set(headers)!=required:
            raise ValueError('incompatible ZBP headers')
        for row in rows:
            code = zip5(row['zip'])
            if not code or code != row['zip'] or not (re.fullmatch('[A-Z]{2}',row['stabbr']) or row['zip']=='99999' and not row['stabbr'].strip()):
                raise ValueError('invalid ZIP/state identifier')
            if industry and row['naics'] not in NAICS.values():
                continue
            numeric = ('est',*SIZES) if industry else ('est','emp','ap','qp1')
            for k in numeric:
                number(row[k])
            if not industry and any(row[k] not in ('','G','H','J','N','D','S') for k in ('emp_nf','ap_nf','qp1_nf')):
                raise ValueError('unknown noise flag')
            payload = json.dumps(row,sort_keys=True)
            if industry:
                yield code,row['naics'],number(row['est']),payload
            else:
                yield code,row['stabbr'],row['cty_name'],number(row['est']),number(row['emp']),number(row['ap']),payload


def import_release(db, release, directory, dry_run=False):
    """Immutable pinned identities; savepoint isolates failure including all reference rows."""
    if release not in RELEASES:
        raise ValueError('unknown release')
    table,keys,vintage = RELEASES[release]
    hashes = {}
    for key in keys:
        p = Path(directory)/FILES[key].rsplit('/',1)[1]
        if p.stat().st_size>MAX_DOWNLOAD:
            raise ValueError('oversized source')
        with p.open('rb') as f:
            hashes[p.name] = hashlib.file_digest(f,'sha256').hexdigest()
        if hashes[p.name] != SOURCE_SHA256[p.name]:
            raise ValueError('source checksum differs from verified pinned release')
    checksum = hashlib.sha256(json.dumps(hashes,sort_keys=True).encode()).hexdigest()
    old = db.execute('SELECT checksum FROM geo_data_releases WHERE release_id=?',(release,)).fetchone()
    if old and old[0]!=checksum:
        raise ValueError('conflicting immutable release; review Census revision before adding a new release identity')
    if old:
        return {'release':release,'rows':db.execute(f'SELECT count(*) FROM {table} WHERE release_id=?',(release,)).fetchone()[0],'changed':0}
    db.execute('SAVEPOINT census_import')
    try:
        db.execute('INSERT INTO geo_data_releases VALUES (?,?,?,?,?,?,?)',(release,';'.join(FILES[k] for k in keys),vintage,datetime.now(timezone.utc).isoformat(),checksum,1,json.dumps(hashes,sort_keys=True)))
        parsed = parse_acs(directory) if release=='acs-2024' else parse_zbp(directory,release=='industry-2023')
        count = 0
        for row in parsed:
            db.execute(f'INSERT INTO {table} VALUES ({",".join("?" for _ in range(len(row)+1))})',(release,*row))
            count += 1
        if not count:
            raise ValueError('no qualifying reference rows')
        if dry_run:
            db.execute('ROLLBACK TO census_import')
        db.execute('RELEASE census_import')
        return {'release':release,'rows':count,'changed':0 if dry_run else count,'checksum':checksum,'dry_run':dry_run}
    except BaseException:
        db.execute('ROLLBACK TO census_import')
        db.execute('RELEASE census_import')
        raise


def reference_market(row):
    if not row:
        return 'unknown'
    if not row['state'].strip():
        return 'unknown'
    if row['state']!='NY':
        return 'Other states'
    county = row['county'].strip().upper()
    # Multiple/unknown county labels never imply a precise county.
    return COUNTIES.get(county, 'Other New York' if county in OTHER_NY_COUNTIES else 'unknown')


def thresholds(values):
    values = sorted(v for v in values if v is not None)
    return [values[math.ceil(len(values)*p)-1] for p in (.25,.5,.75)] if len(values)>=4 else []


def quartile(value, cuts):
    return 1+sum(value>c for c in cuts) if value is not None and cuts else None


def load_reference(db, comparison_region=None):
    comparison_region=tuple(comparison_region or REGION)
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='geo_data_releases'").fetchone():
        return {'acs':{},'zbp':{},'industry':{},'thresholds':{},'region':comparison_region}
    acs = {r['zcta']:dict(r) for r in db.execute("SELECT * FROM acs_zcta_economics WHERE release_id='acs-2024'")}
    zbp = {r['zip']:dict(r) for r in db.execute("SELECT * FROM zbp_zip_economics WHERE release_id='zbp-2023'")}
    industry = {(r['zip'],r['naics']):dict(r) for r in db.execute("SELECT * FROM zbp_zip_industries WHERE release_id='industry-2023'")}
    region = {code for code,row in zbp.items() if reference_market(row) in comparison_region}
    income = [r['income'] for code,r in acs.items() if code in region and reliable_income(r)]
    commercial = [r['establishments'] for code,r in zbp.items() if code in region]
    return {'acs':acs,'zbp':zbp,'industry':industry,'thresholds':{'income':thresholds(income),'establishments':thresholds(commercial)},'region':comparison_region}


def reliable_income(row):
    return row['income'] is not None and row['income'] not in (2499,250001) and row['income_moe'] is not None and row['income_moe']<=row['income']*.5


def context(org, refs, category=None):
    code = zip5(org.get('zip_code'))
    a = refs['acs'].get(code)
    z = refs['zbp'].get(code)
    i = refs['industry'].get((code,NAICS.get(category)))
    raw = json.loads(a['values_json']) if a else {}
    total = number(raw.get('B19001_E001'))
    high150 = [number(raw.get(f'B19001_E{n:03}')) for n in (16,17)]
    high200 = number(raw.get('B19001_E017'))
    valid = total is not None and total>0 and all(v is not None for v in high150) and sum(high150)<=total
    zr = json.loads(z['values_json']) if z else {}
    ir = json.loads(i['values_json']) if i else {}
    sizes = [number(ir.get(k)) for k in SIZES]
    def size_share(prefix, complement=False):
        if not i or not i['establishments'] or any(v is None for v in sizes[:prefix]):
            return None
        count=sum(sizes[:prefix])
        if count>i['establishments']:
            return None
        return ratio(i['establishments']-count if complement else count,i['establishments'],100)
    emp = z['employment'] if z and zr.get('emp_nf') in ('G','H','J','') else None
    pay = z['payroll_thousands']*1000 if z and z['payroll_thousands'] is not None and zr.get('ap_nf') in ('G','H','J','') else None
    income = a['income'] if a else None
    return {'zip5':code,'match_method':'postal ZIP5 equality to ZBP; approximate same-code ZCTA',
            'warning':'Area context; postal ZIP and ZCTA boundaries may differ; county label may not cover every address.',
            'reference_market':reference_market(z),'state':z['state'] if z else None,'county':z['county'] if z else None,
            'acs_match':bool(a),'zbp_match':bool(z),'income':income,'income_moe':a['income_moe'] if a else None,
            'income_status':'top_coded_250000_or_more' if income==250001 else ('bottom_coded_below_2500' if income==2499 else ('published' if income is not None else 'unavailable')),
            'income_quartile':quartile(income,refs['thresholds'].get('income')) if a and reliable_income(a) and reference_market(z) in refs.get('region',REGION) else None,
            'households':total,'households_moe':number(raw.get('B19001_M001')),
            'per_capita':a['per_capita'] if a else None,'per_capita_moe':number(raw.get('B19301_M001')),
            'pct_150k':ratio(sum(high150),total,100) if valid else None,
            'pct_200k':ratio(high200,total,100) if valid else None,
            'income_distribution':raw,'establishments':z['establishments'] if z else None,'employment':emp,'payroll_dollars':pay,
            'employees_per_establishment':ratio(emp,z['establishments']) if z else None,
            'payroll_per_establishment':ratio(pay,z['establishments']) if z else None,
            'payroll_per_employee':ratio(pay,emp), 'noise_flags':{k:zr.get(k) for k in ('emp_nf','ap_nf','qp1_nf')},
            'establishments_quartile':quartile(z['establishments'],refs['thresholds'].get('establishments')) if z and reference_market(z) in refs.get('region',REGION) else None,
            'naics':NAICS.get(category),'industry_establishments':i['establishments'] if i else None,
            'industry_sizes':{k:ir.get(k) for k in SIZES},
            'pct_under5':size_share(1),
            'pct_5plus':size_share(1,True),
            'pct_10plus':size_share(2,True),
            'pct_20plus':size_share(3,True),
            'releases':[r['release_id'] for r in (a,z,i) if r]}


def resolve_geography(original, warnings, ctx, state):
    ref = ctx['reference_market']
    if 'geography_conflict' in warnings:
        return 'unknown',['geography_conflict']
    explicit = (state or '').strip().casefold()
    if ref=='unknown':
        return original, ['zip_unmatched_or_ambiguous']
    conflict = (explicit and (explicit in ('ny','new york')) != (ctx['state']=='NY'))
    if explicit and explicit not in ('ny','new york') and explicit.upper()!=ctx['state']:
        conflict = True
    if original not in ('unknown','outside','NYC') and original!=ref:
        conflict = True
    if original=='NYC' and ref not in ('Queens','Brooklyn','Manhattan','Bronx','Staten Island'):
        conflict = True
    if conflict:
        return 'unknown',['geography_conflict']
    return ref,['zip_geography_approximate']


def reorder_economics(results, mode, *, description_first=False):
    """Keep unknown baseline slots. Stable known-only quartile order inside authoritative prefixes."""
    if mode=='disabled':
        return results
    prefix=5 if description_first else 4
    groups = {}
    for r in results:
        groups.setdefault(tuple(r['sort_key'][:prefix]),[]).append(r)
    ordered = []
    for rows in groups.values():
        def tier(r):
            c = r['economic_context']
            if mode=='residential':
                return c['income_quartile']
            if mode=='commercial':
                return c['establishments_quartile']
            return (1+sum(c['pct_5plus']>cut for cut in (25,50,75))) if c['pct_5plus'] is not None and (c['industry_establishments'] or 0)>=10 else None
        known = iter(sorted((r for r in rows if tier(r) is not None),key=lambda r:-tier(r)))
        for index,baseline in enumerate(rows):
            r = next(known) if tier(baseline) is not None else baseline
            r['sort_key'] = r['sort_key'][:prefix]+[index]+r['sort_key'][prefix:]
            ordered.append(r)
    return ordered
