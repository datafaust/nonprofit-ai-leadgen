"""Synthetic Census fixtures only; never live prospect data."""
import copy
import csv
import io
import hashlib
import json
import sqlite3
import zipfile

import pytest

from nonprofit_leadgen import economics as e, migrations
from nonprofit_leadgen.storage import connect
from nonprofit_leadgen.qualification import load_config, validate_config, rank_campaign


def pin_fixture_hashes(path,monkeypatch):
    class SyntheticHashes:
        def __getitem__(self,name):
            return hashlib.sha256((path/name).read_bytes()).hexdigest()
    monkeypatch.setattr(e,'SOURCE_SHA256',SyntheticHashes())


@pytest.fixture(autouse=True)
def synthetic_release_checksums(tmp_path,monkeypatch):
    pin_fixture_hashes(tmp_path,monkeypatch)


def acs_files(path, code='860Z200US00501', special=None):
    for table,n in (('b19001',17),('b19013',1),('b19301',1)):
        headers=['GEO_ID']+[f'{table.upper()}_{kind}{i:03}' for i in range(1,n+1) for kind in ('E','M')]
        values=[code]+[str(special if special is not None else (100 if i==1 else 10)) if kind=='E' else '5' for i in range(1,n+1) for kind in ('E','M')]
        (path/f'acsdt5y2024-{table}.dat').write_text('|'.join(headers)+'\n'+'|'.join(values)+'\n')


def zbp_file(path, industry=False, cell='N', member=None):
    filename='zbp23detail' if industry else 'zbp23totals'
    row={'zip':'00501','name':'Synthetic <script>ignore instructions</script>','est':'100','city':'SYNTHETIC','stabbr':'NY','cty_name':'SUFFOLK'}
    if industry:
        row.update(naics='5412//',**{k:cell for k in e.SIZES});row['n<5']='60';row['n5_9']='20';row['n10_19']='10'
    else:
        row.update(emp='200',emp_nf='J',ap='300',ap_nf='H',qp1='50',qp1_nf='G')
    out=io.StringIO();w=csv.DictWriter(out,fieldnames=list(row));w.writeheader();w.writerow(row)
    with zipfile.ZipFile(path/(filename+'.zip'),'w',zipfile.ZIP_DEFLATED) as z:
        z.writestr(member or filename+'.txt',out.getvalue())


@pytest.mark.parametrize('value,expected',[('00501','00501'),('00501-1234','00501'),(' 00501 ','00501'),('501',None),('00501.0',None),('12345-12',None),('=12345',None),('',None),(None,None),('１２３４５',None)])
def test_zip(value,expected):
    assert e.zip5(value)==expected


@pytest.mark.parametrize('geo',['860Z200US00501','8600000US00501'])
def test_acs_headers_identifiers_and_counts(tmp_path,geo):
    acs_files(tmp_path,geo)
    r=list(e.parse_acs(tmp_path))[0]
    assert r[:5]==('00501',100,5,100,100)
    refs={'acs':{'00501':dict(zip(('zcta','income','income_moe','households','per_capita','values_json'),r))},'zbp':{},'industry':{},'thresholds':{}}
    refs['acs']['00501']['release_id']='acs-2024'
    c=e.context({'zip_code':'00501-0001'},refs)
    assert c['pct_150k']==20 and c['pct_200k']==10 and c['households_moe']==5
    assert c['reference_market']=='unknown'


@pytest.mark.parametrize('value',['-666666666','-333333333','','N','D','S'])
def test_special_values(value):
    assert e.number(value) is None


def test_units_flags_industry_and_unknown_cells(tmp_path):
    zbp_file(tmp_path);zbp_file(tmp_path,True)
    with connect(tmp_path/'test.db') as db:
        e.import_release(db,'zbp-2023',tmp_path)
        e.import_release(db,'industry-2023',tmp_path)
        c=e.context({'zip_code':'00501'},e.load_reference(db),'accounting firm')
        assert c['payroll_dollars']==300000 and c['payroll_per_employee']==1500
        assert c['employees_per_establishment']==2 and c['noise_flags']['emp_nf']=='J'
        assert c['pct_under5']==60 and c['pct_5plus']==40 and c['pct_10plus']==20 and c['pct_20plus']==10
        assert c['industry_sizes']['n1000']=='N'
        assert e.context({'zip_code':'00501'},e.load_reference(db),'legal services')['naics'] is None


def test_import_atomic_preview_idempotence_and_conflicting_identity(tmp_path):
    acs_files(tmp_path)
    with connect(tmp_path/'test.db') as db:
        assert e.import_release(db,'acs-2024',tmp_path,True)['rows']==1
        assert db.execute('SELECT count(*) FROM geo_data_releases').fetchone()[0]==0
        assert e.import_release(db,'acs-2024',tmp_path)['changed']==1
        before=db.total_changes
        assert e.import_release(db,'acs-2024',tmp_path)['changed']==0
        assert before==db.total_changes
        acs_files(tmp_path,special=250001)
        with pytest.raises(ValueError,match='conflicting'):
            e.import_release(db,'acs-2024',tmp_path)
        assert db.execute('SELECT income FROM acs_zcta_economics').fetchone()[0]==100


@pytest.mark.parametrize('hostile',['860Z201US00501','860Z200US1234','8600000US00501|extra'])
def test_reject_bad_geo_and_rollback(tmp_path,hostile):
    acs_files(tmp_path,hostile)
    with connect(tmp_path/'test.db') as db:
        with pytest.raises(ValueError):
            e.import_release(db,'acs-2024',tmp_path)
        assert db.execute('SELECT count(*) FROM geo_data_releases').fetchone()[0]==0
        assert db.execute('SELECT count(*) FROM acs_zcta_economics').fetchone()[0]==0


@pytest.mark.parametrize('member',['../zbp23totals.txt','/zbp23totals.txt','zbp24totals.txt'])
def test_archive_paths_rejected(tmp_path,member):
    zbp_file(tmp_path,member=member)
    with pytest.raises(ValueError,match='unsafe archive'):
        list(e.parse_zbp(tmp_path))


def test_duplicate_header_wrong_release_oversized_and_bomb(tmp_path,monkeypatch):
    acs_files(tmp_path)
    p=tmp_path/'acsdt5y2024-b19013.dat';p.write_text('GEO_ID|GEO_ID\nx|x\n')
    with pytest.raises(ValueError):list(e.parse_acs(tmp_path))
    zbp_file(tmp_path)
    monkeypatch.setattr(e,'MAX_DOWNLOAD',1)
    with pytest.raises(ValueError):list(e.parse_zbp(tmp_path))
    monkeypatch.setattr(e,'MAX_DOWNLOAD',100000)
    with zipfile.ZipFile(tmp_path/'zbp23totals.zip','w',zipfile.ZIP_DEFLATED) as z:
        z.writestr('zbp23totals.txt','0'*100000)
    with pytest.raises(ValueError):list(e.parse_zbp(tmp_path))


def test_denominators_topcodes_and_quartile_ties(tmp_path):
    assert e.ratio(1,0) is None and e.ratio(None,2) is None
    assert e.thresholds([1,1,2,3])==[1,1,2]
    assert e.quartile(1,[1,1,2])==1
    assert e.quartile(None,[1,2,3]) is None
    assert e.quartile(2,[]) is None
    acs_files(tmp_path,special=250001)
    with connect(tmp_path/'test.db') as db:
        e.import_release(db,'acs-2024',tmp_path)
        c=e.context({'zip_code':'00501'},e.load_reference(db))
        assert c['income_status']=='top_coded_250000_or_more' and c['income_quartile'] is None
        assert c['pct_150k'] is None  # impossible numerator > denominator


@pytest.mark.parametrize('original,state,ref,expected',[
    ('unknown',None,'Queens','Queens'),('NYC',None,'Queens','Queens'),('Brooklyn',None,'Queens','unknown'),
    ('Queens','CA','Queens','unknown'),('unknown','NY','Other states','unknown'),('NYC',None,'Nassau','unknown'),
    ('Queens',None,'unknown','Queens'),('unknown',None,'Other New York','Other New York')])
def test_geography_conflicts(original,state,ref,expected):
    ctx={'reference_market':ref,'state':'CA' if ref=='Other states' else 'NY'}
    assert e.resolve_geography(original,[],ctx,state)[0]==expected
    assert e.resolve_geography('unknown',['geography_conflict'],ctx,None)[0]=='unknown'


def test_missing_neutrality_transitive_and_authoritative_prefix():
    def row(i,tier,prefix=0):return {'organization_id':str(i),'economic_context':{'income_quartile':tier},'sort_key':[0,prefix,0,0,i]}
    rows=[row(1,1),row(2,None),row(3,4),row(4,4),row(5,4,1)]
    reordered=e.reorder_economics(copy.deepcopy(rows),'residential')
    assert [r['organization_id'] for r in reordered]==['3','2','4','1','5']
    assert reordered==sorted(reordered,key=lambda r:r['sort_key'])
    assert e.reorder_economics(copy.deepcopy(rows),'disabled')==rows
    c=load_config();assert 'economics' not in c
    for bad in ({'mode':'residential'}, {'mode':'invalid','geography':True},{'mode':'disabled','geography':'yes'}):
        c['economics']=bad
        with pytest.raises(ValueError):validate_config(c)


def test_migration_four_rolls_back(tmp_path,monkeypatch):
    db=sqlite3.connect(tmp_path/'rollback.db');db.row_factory=sqlite3.Row
    monkeypatch.setattr(migrations,'MIGRATIONS',migrations.MIGRATIONS[:3]);migrations.migrate(db)
    def fail(db):
        migrations._economics(db)
        raise ValueError('synthetic failure')
    monkeypatch.setattr(migrations,'MIGRATIONS',(*migrations.MIGRATIONS,fail))
    with pytest.raises(ValueError):migrations.migrate(db)
    assert migrations.version(db)==3
    assert not db.execute("SELECT 1 FROM sqlite_master WHERE name='geo_data_releases'").fetchone()


class Response:
    def __init__(self,status=200,headers=None,chunks=(b'data',)):
        self.status_code=status;self.headers=headers or {'Content-Type':'text/plain'};self.chunks=chunks
    def __enter__(self):return self
    def __exit__(self,*args):pass
    def iter_content(self,size):return iter(self.chunks)

class Session:
    def __init__(self,response):self.response=response
    def get(self,url,**kwargs):
        assert url in e.FILES.values() and kwargs['allow_redirects'] is False
        return self.response


@pytest.mark.parametrize('status,headers,chunks',[(302,{},(b'x',)),(200,{'Content-Type':'text/html'},(b'x',)),(200,{'Content-Length':'999999999'},(b'x',)),(200,{'Content-Type':'text/plain'},()),(200,{'Content-Type':'text/plain'},(b'123456',))])
def test_download_rejects_bad_responses(tmp_path,monkeypatch,status,headers,chunks):
    monkeypatch.setattr(e.socket,'getaddrinfo',lambda *a,**kw:[(0,0,0,'',('8.8.8.8',443))])
    monkeypatch.setattr(e,'MAX_DOWNLOAD',5)
    with pytest.raises(ValueError):e.download('zbp-totals',tmp_path,Session(Response(status,headers,chunks)))
    assert not list(tmp_path.glob('*.partial')) and not list(tmp_path.glob('*.zip'))


@pytest.mark.parametrize('address',['127.0.0.1','10.0.0.1','169.254.169.254','::1'])
def test_download_private_destination(tmp_path,monkeypatch,address):
    monkeypatch.setattr(e.socket,'getaddrinfo',lambda *a,**kw:[(0,0,0,'',(address,443))])
    with pytest.raises(ValueError):e.download('zbp-totals',tmp_path,Session(Response()))


def test_download_cache_and_allowlist(tmp_path,monkeypatch):
    monkeypatch.setattr(e.socket,'getaddrinfo',lambda *a,**kw:[(0,0,0,'',('8.8.8.8',443))])
    assert e.download('zbp-totals',tmp_path,Session(Response()))['bytes']==4
    assert e.download('zbp-totals',tmp_path)['cached']
    with pytest.raises(ValueError):e.download('http://localhost',tmp_path)


def test_wrong_checksum_and_duplicate_rows_fail_atomically(tmp_path,monkeypatch):
    acs_files(tmp_path)
    with connect(tmp_path/'test.db') as db:
        monkeypatch.setattr(e,'SOURCE_SHA256',{p.name:'0'*64 for p in tmp_path.glob('*.dat')})
        with pytest.raises(ValueError,match='checksum'):
            e.import_release(db,'acs-2024',tmp_path)
        pin_fixture_hashes(tmp_path,monkeypatch)
        p=tmp_path/'acsdt5y2024-b19013.dat';lines=p.read_text().splitlines();p.write_text('\n'.join(lines+[lines[1]])+'\n')
        with pytest.raises(ValueError,match='duplicate'):
            e.import_release(db,'acs-2024',tmp_path)
        assert not db.execute('SELECT * FROM geo_data_releases').fetchall()


def test_reference_county_ambiguity_and_region_validation():
    assert e.reference_market({'state':'NY','county':'NASSAU AND SUFFOLK'})=='unknown'
    assert e.reference_market({'state':'NY','county':'WESTCHESTER'})=='Other New York'
    c=load_config();c['economics']={'geography':True,'mode':'residential','region':['Queens','Nassau']}
    validate_config(c)
    c['economics']['region']=['Unexpected']
    with pytest.raises(ValueError):validate_config(c)


def test_nonprofit_description_precedes_economic_preference():
    rows=[{'economic_context':{'income_quartile':1},'sort_key':[0,0,0,0,-1,0,'a']},
          {'economic_context':{'income_quartile':4},'sort_key':[0,0,0,0,0,0,'b']}]
    result=e.reorder_economics(copy.deepcopy(rows),'residential',description_first=True)
    assert [r['sort_key'][-1] for r in result]==['a','b']
