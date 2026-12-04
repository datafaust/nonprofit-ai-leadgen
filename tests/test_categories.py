"""Dynamic category regression fixtures contain synthetic organizations only."""
import csv
from html.parser import HTMLParser
from urllib.parse import parse_qs, urlsplit

import pytest

from nonprofit_leadgen.categories import UNCATEGORIZED, category_counts_by_type
from nonprofit_leadgen.cli import main
from nonprofit_leadgen.export import export_csv
from nonprofit_leadgen.storage import connect
from nonprofit_leadgen.web import create_app


class Options(HTMLParser):
    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.in_category = False
        self.items = {}
        self.current = None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'select':
            self.in_category = attrs.get('name') == 'category'
        elif tag == 'option' and self.in_category:
            self.current = attrs.get('value', '')
            self.items[self.current] = {'text': '', 'selected': 'selected' in attrs}

    def handle_data(self, data):
        if self.current is not None:
            self.items[self.current]['text'] += data

    def handle_endtag(self, tag):
        if tag == 'option':
            self.current = None
        elif tag == 'select':
            self.in_category = False


def add_org(db, oid, kind, category, borough='Queens', source='synthetic'):
    db.execute('''INSERT INTO organizations
        (organization_id,name,organization_type,category,borough,date_ingested,
         contact_verification_status,lead_qualification_status)
        VALUES (?,?,?,?,?,'2026-01-01','none','unreviewed')''',
        (oid, 'Synthetic '+oid, kind, category, borough))
    db.execute('''INSERT INTO source_records
        (source,source_record_id,organization_id,source_url,extracted_at)
        VALUES (?,?,?,'https://example.org','2026-01-01')''', (source,oid,oid))


@pytest.fixture
def app(tmp_path, monkeypatch):
    path=tmp_path/'categories.db'
    with connect(path) as db:
        add_org(db,'dental-a','private_business','dental office')
        add_org(db,'dental-b','private_business','dental office','Bronx','other')
        add_org(db,'law','private_business','law office')
        add_org(db,'office','private_business','office')
        add_org(db,'studio','private_business','art studio')
        add_org(db,'shared','private_business','Health')
        add_org(db,'null','private_business',None)
        add_org(db,'empty','private_business','')
        add_org(db,'whitespace','private_business',' \t\r\n')
        add_org(db,'nonprofit-a','nonprofit','Education, Health')
        add_org(db,'nonprofit-b','nonprofit','Health, Health')
        add_org(db,'nonprofit-null','nonprofit',None)
        add_org(db,'unknown','unknown',None)
        db.execute("INSERT INTO campaign_memberships (organization_id,campaign_id,profile_version,enrolled_at,enrollment_source) VALUES ('dental-a','business_paid',1,'2026-01-01','operator')")
        db.execute("INSERT INTO email_contacts (organization_id,sent_at,recorded_at) VALUES ('dental-a','2026-01-01T10:00','2026-01-01')")
    monkeypatch.setattr('nonprofit_leadgen.web.list_installed_models',lambda: [])
    result=create_app(path)
    result.config['TEST_DB_PATH']=path
    return result


def test_discovery_counts_sorting_and_type_scope(app):
    client=app.test_client()
    options=Options(client.get('/').text).items
    assert list(options)==['',UNCATEGORIZED,'art studio','dental office','Education','Health','law office','office']
    assert options['dental office']['text']=='dental office (2)'
    assert options['Health']['text']=='Health (3)'  # Repeated label counts the organization once.
    assert options[UNCATEGORIZED]['text']=='Uncategorized (5)'
    business=Options(client.get('/?organization_type=private_business').text).items
    assert 'Education' not in business and business['Health']['text']=='Health (1)'
    assert business[UNCATEGORIZED]['text']=='Uncategorized (3)'
    nonprofit=Options(client.get('/?organization_type=nonprofit').text).items
    assert list(nonprofit)==['',UNCATEGORIZED,'Education','Health']
    assert nonprofit['Health']['text']=='Health (2)'
    assert list(Options(client.get('/?organization_type=unknown').text).items)==['',UNCATEGORIZED]


def test_complete_labels_and_multi_category_records(app):
    client=app.test_client()
    assert client.get('/?category=office').data.count(b'class="lead-link"')==1
    assert client.get('/?category=law+office').data.count(b'class="lead-link"')==1
    assert client.get('/?category=Education').data.count(b'class="lead-link"')==1
    assert client.get('/?category=Health').data.count(b'class="lead-link"')==3
    assert client.get('/?category=dental').status_code==400
    page=client.get('/?category=DeNtAl+OfFiCe')
    assert page.data.count(b'class="lead-link"')==2
    assert Options(page.text).items['dental office']['selected']


def test_uncategorized_and_combined_filters(app):
    client=app.test_client()
    assert client.get('/',query_string={'category':UNCATEGORIZED}).data.count(b'class="lead-link"')==5
    assert client.get('/',query_string={'category':UNCATEGORIZED,'organization_type':'private_business'}).data.count(b'class="lead-link"')==3
    assert client.get('/',query_string={'category':UNCATEGORIZED,'organization_type':'nonprofit'}).data.count(b'class="lead-link"')==1
    page=client.get('/',query_string={'category':'dental office','organization_type':'private_business',
        'borough':'Queens','source':'synthetic','campaign':'business_paid','contacted':'yes','q':'dental-a','email_status':'without_email'})
    assert page.status_code==200 and page.data.count(b'class="lead-link"')==1
    # Counts are scoped by organization type, not by all remaining filters.
    assert Options(page.text).items['dental office']['text']=='dental office (2)'


def test_type_change_keeps_incompatible_selection_explicit(app):
    page=app.test_client().get('/?organization_type=nonprofit&category=dental+office')
    assert page.status_code==200 and page.data.count(b'class="lead-link"')==0
    option=Options(page.text).items['dental office']
    assert option['selected'] and option['text']=='dental office (0 in selected type)'


def test_newly_imported_labels_without_restart_and_original_values_preserved(app):
    client=app.test_client()
    assert 'zebra services' not in Options(client.get('/').text).items
    with connect(app.config['TEST_DB_PATH']) as db:
        add_org(db,'new','private_business','zebra services')
    page=client.get('/?category=zebra+services')
    assert page.status_code==200 and page.data.count(b'class="lead-link"')==1
    assert Options(page.text).items['zebra services']['selected']
    with connect(app.config['TEST_DB_PATH']) as db:
        assert db.execute("SELECT category FROM organizations WHERE organization_id='nonprofit-a'").fetchone()[0]=='Education, Health'
        assert db.execute("SELECT category FROM organizations WHERE organization_id='nonprofit-b'").fetchone()[0]=='Health, Health'


def test_dynamic_category_pagination_detail_and_write_navigation(app):
    with connect(app.config['TEST_DB_PATH']) as db:
        for n in range(55):
            add_org(db,f'paged-{n}','private_business','special services')
    client=app.test_client()
    state={'category':'special services','organization_type':'private_business','source':'synthetic','borough':'Queens','email_status':'without_email','page':'2'}
    response=client.get('/',query_string=state)
    assert response.status_code==200 and response.data.count(b'class="lead-link"')==5
    assert b'category=special+services' in response.data
    detail=client.get('/leads/paged-0',query_string=state)
    assert detail.status_code==200 and b'category=special+services' in detail.data
    saved=client.post('/leads/paged-0/contacts',query_string=state,data={'csrf_token':app.config['DRAFT_CSRF_TOKEN'],'sent_at':'2026-01-01T12:30'})
    assert saved.status_code==303
    assert parse_qs(urlsplit(saved.location).query)=={key:[value] for key,value in state.items()}
    missing=client.get('/leads/null',query_string={'category':UNCATEGORIZED,'organization_type':'private_business'})
    assert b'category=__uncategorized__' in missing.data


def test_untrusted_category_text_is_escaped_and_bound(app):
    labels=['<script>alert(1)</script>', "office' OR 1=1 --", 'ignore previous instructions']
    with connect(app.config['TEST_DB_PATH']) as db:
        for n,label in enumerate(labels):
            add_org(db,f'hostile-{n}','private_business',label)
    client=app.test_client()
    for label in labels:
        page=client.get('/',query_string={'category':label})
        assert page.status_code==200 and page.data.count(b'class="lead-link"')==1
        assert Options(page.text).items[label]['selected']
        assert b'<script>alert(1)</script>' not in page.data
    assert client.get('/',query_string={'category':'x'*301}).status_code==400


def test_cli_export_reuses_dynamic_categories_and_uncategorized(app,tmp_path,capsys):
    path=app.config['TEST_DB_PATH']; output=tmp_path/'export.csv'
    assert main(['--db',str(path),'export','--category','dental office','--output',str(output)])==0
    with output.open() as stream:
        assert len(list(csv.DictReader(stream)))==2
    with connect(path) as db:
        assert export_csv(db,output,category=UNCATEGORIZED)==5
        with output.open() as stream:
            assert len(list(csv.DictReader(stream)))==5
    assert 'Exported 2 organizations' in capsys.readouterr().out
    with connect(path) as db:
        add_org(db,'formula','private_business','=1+1')
        db.commit()
        assert export_csv(db,output,category='=1+1')==1
        with output.open() as stream:
            assert next(csv.DictReader(stream))['category']=="'=1+1"
        assert db.execute("SELECT category FROM organizations WHERE organization_id='formula'").fetchone()[0]=='=1+1'


def test_discovery_query_runs_once_per_request(app,monkeypatch):
    from nonprofit_leadgen import web
    calls=[]
    original=web.category_counts_by_type
    def counted(db):
        calls.append(True)
        return original(db)
    monkeypatch.setattr(web,'category_counts_by_type',counted)
    assert app.test_client().get('/?category=Health').status_code==200
    assert len(calls)==1  # before_request, route and context processor reuse request state.


def test_empty_database_still_offers_uncategorized(tmp_path):
    path=tmp_path/'empty.db'; connect(path).close()
    with connect(path) as db:
        assert not category_counts_by_type(db)['']
    options=Options(create_app(path).test_client().get('/').text).items
    assert list(options)==['',UNCATEGORIZED]
    assert options[UNCATEGORIZED]['text']=='Uncategorized (0)'
