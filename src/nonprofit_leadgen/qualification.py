"""Local deterministic membership qualification. Source text is data, never instructions."""
import json
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

from .categories import parse_categories

CONFIG_PATH = Path(__file__).with_name('ranking_config.json')
PRIORITIES = ('A+', 'A', 'B+', 'B', 'B-', 'C', 'D', 'Unclassified')
OUTCOMES = ('eligible', 'on_hold', 'needs_review', 'excluded')


def load_config(path=CONFIG_PATH):
    path = Path(path)
    with path.open('rb') as stream:
        raw = stream.read(200_001)
    if len(raw) > 200_000:
        raise ValueError('oversized ranking configuration')
    config = json.loads(raw)
    validate_config(config)
    return config


def validate_config(c):
    """Reject malformed local configuration before any mutation."""
    if not isinstance(c, dict) or set(c) - {'economics'} != {'version','aliases','categories','geography','source_permissions','stale_days','campaigns'}:
        raise ValueError('invalid ranking configuration fields')
    if type(c['version']) is not int or c['version'] < 1 or type(c['stale_days']) is not int or not 1 <= c['stale_days'] <= 36500:
        raise ValueError('invalid configuration version or freshness')
    for key in ('aliases','categories','source_permissions','campaigns'):
        if not isinstance(c[key],dict) or len(c[key]) > 500:
            raise ValueError('invalid configuration mapping')
    def text(value):
        return isinstance(value,str) and 0 < len(value) <= 300 and not any(ord(ch)<32 for ch in value)
    for alias, target in c['aliases'].items():
        if not text(alias) or alias != alias.casefold() or target not in c['categories'] or alias in c['categories']:
            raise ValueError('aliases must resolve directly to canonical categories')
    for label, rule in c['categories'].items():
        if not text(label) or label != label.casefold() or not isinstance(rule,dict) or set(rule) != {'group','priority','rationale'} or rule['priority'] not in PRIORITIES or not text(rule['group']) or not text(rule['rationale']):
            raise ValueError('invalid category rule')
    for source, status in c['source_permissions'].items():
        if not text(source) or status not in ('approved','unresolved','denied'):
            raise ValueError('invalid source permission')
    if 'economics' in c:
        e = c['economics']
        if not isinstance(e,dict) or set(e)-{'region'}!={'geography','mode'} or type(e['geography']) is not bool or e['mode'] not in ('disabled','residential','commercial','industry'):
            raise ValueError('invalid economic configuration')
        if 'region' in e:
            from .economics import REGION
            if not isinstance(e['region'],list) or not e['region'] or any(not isinstance(v,str) or v not in REGION for v in e['region']) or len(e['region'])!=len(set(e['region'])):
                raise ValueError('invalid comparison region')
    g = c['geography']
    if not isinstance(g,dict) or set(g) != {'localities','preference','targets','exclude_outside'} or type(g['exclude_outside']) is not bool or not isinstance(g['localities'],dict):
        raise ValueError('invalid geography')
    if any(not text(k) or k != k.casefold() or not text(v) for k,v in g['localities'].items()):
        raise ValueError('invalid locality')
    for key in ('preference','targets'):
        if not isinstance(g[key],list) or len(g[key]) > 100 or any(not text(v) for v in g[key]) or len(set(g[key])) != len(g[key]):
            raise ValueError('invalid market list')
    if set(c['campaigns']) != {'business_paid','nonprofit_paid','nonprofit_pro_bono','subcontracting','warm_referrals'}:
        raise ValueError('expected the five existing campaigns')
    for rule in c['campaigns'].values():
        if not isinstance(rule,dict) or set(rule) != {'types','priorities','use_business_priorities','require_relationship','description_first'}:
            raise ValueError('invalid campaign rule')
        if not isinstance(rule['types'],list) or any(t not in ('private_business','nonprofit','unknown') for t in rule['types']) or not isinstance(rule['priorities'],dict):
            raise ValueError('invalid campaign types/priorities')
        if any(k not in c['categories'] or v not in PRIORITIES for k,v in rule['priorities'].items()) or any(type(rule[k]) is not bool for k in ('use_business_priorities','require_relationship','description_first')):
            raise ValueError('invalid campaign priorities/flags')


def canonical_json(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True)


def adopt_config(db, campaign, config):
    """Explicitly create/reuse a new immutable profile and adopt it for this campaign."""
    validate_config(config)
    if campaign not in config['campaigns']:
        raise ValueError('unknown campaign')
    payload = canonical_json(config)
    old = db.execute('SELECT config_json FROM ranking_configurations WHERE version=?',(config['version'],)).fetchone()
    if old and old[0] != payload:
        raise ValueError('ranking configurations are immutable; increment version')
    row = db.execute('SELECT version,profile_json FROM campaigns WHERE campaign_id=? ORDER BY version DESC LIMIT 1',(campaign,)).fetchone()
    if not row:
        raise ValueError('unknown campaign')
    profile = json.loads(row['profile_json'])
    if (profile['qualification'] or {}).get('ranking_config_version') != config['version']:
        profile['version'] = row['version'] + 1
        profile['qualification'] = dict(profile['qualification'] or {}, ranking_config_version=config['version'])
        db.execute('INSERT INTO campaigns VALUES (?,?,?)',(campaign,profile['version'],json.dumps(profile,sort_keys=True)))
    db.execute('INSERT OR IGNORE INTO ranking_configurations VALUES (?,?)',(config['version'],payload))
    db.execute('UPDATE campaign_memberships SET profile_version=? WHERE campaign_id=? AND profile_version<>?',(profile['version'],campaign,profile['version']))
    return profile['version']


def set_override(db, organization_id, campaign, *, status=None, reason='', priority=0, relationship=''):
    if status not in (None, *OUTCOMES) or type(priority) is not int or not -100 <= priority <= 100 or not isinstance(reason,str) or not isinstance(relationship,str) or len(reason)>1000 or len(relationship)>1000 or (status and not reason.strip()):
        raise ValueError('invalid manual decision; status requires a reason')
    cursor = db.execute('''UPDATE campaign_memberships SET manual_status=?,manual_reason=?,manual_priority=?,relationship_context=?,ranking_json=NULL,ranking=NULL
        WHERE organization_id=? AND campaign_id=?''',(status,reason.strip(),priority,relationship.strip(),organization_id,campaign))
    if cursor.rowcount != 1:
        raise ValueError('unknown membership')


def suppress(db, organization_id, reason):
    if not isinstance(reason,str) or len(reason)>1000:
        raise ValueError('invalid suppression reason')
    if db.execute('UPDATE organizations SET suppression_reason=? WHERE organization_id=?',(reason.strip() or None,organization_id)).rowcount != 1:
        raise ValueError('unknown organization')
    db.execute('UPDATE campaign_memberships SET ranking_json=NULL,ranking=NULL WHERE organization_id=?',(organization_id,))


def geography(org, config):
    """Only exact, configured locality claims; ZIP is never a county classifier."""
    g = config['geography']
    state = (org.get('state') or '').strip().casefold()
    if state and state not in ('ny','new york'):
        return 'outside', ['outside_new_york']
    borough = (org.get('borough') or '').strip().casefold()
    city = (org.get('city') or '').strip().casefold()
    b, c = g['localities'].get(borough), g['localities'].get(city)
    if b and c and b != c and c != 'NYC':
        return 'unknown', ['geography_conflict']
    market = b or c
    warnings = [] if state else ['state_unknown']
    if market:
        return market, warnings + ['locality_claim_unverified']
    return 'unknown', warnings + ['geography_unknown']


def enriched_geography(org,config,ctx):
    from .economics import resolve_geography
    original,warnings=geography(org,config)
    locality,_=geography(dict(org,state=None),config)
    market,extra=resolve_geography(locality if locality!='unknown' else original,warnings,ctx,org.get('state'))
    if market!='unknown':
        warnings=[w for w in warnings if w!='geography_unknown']
    return market,warnings+extra


def evidence_date(value, evaluation):
    try:
        parsed = date.fromisoformat(str(value)[:10])
        return parsed if parsed <= evaluation else None
    except (ValueError, TypeError):
        return None


def inventory(db):
    """Bounded set-based scans avoid correlated full-inventory queries."""
    facts = defaultdict(lambda: {'sources':set(),'dates':[],'collection_dates':[],'warnings':set(),'prior':False,'named':False,'contact':False,'notes':False,'types':set()})
    for row in db.execute('SELECT organization_id,source FROM source_records'):
        facts[row[0]]['sources'].add(row[1])
    for row in db.execute('SELECT organization_id FROM email_contacts'):
        facts[row[0]]['prior'] = True
    for row in db.execute('SELECT organization_id FROM website_emails'):
        facts[row[0]]['contact'] = True
    for row in db.execute('''SELECT o.organization_id,c.name,c.email,o.reported_name FROM contact_observations o JOIN contacts c USING(contact_id)'''):
        f = facts[row[0]]
        f['named'] |= bool(row[1] or row[3])
        f['contact'] |= bool(row[2])
    for row in db.execute('SELECT organization_id,source,reported_contacted,payload_json FROM lead_observations'):
        f = facts[row[0]]
        f['prior'] |= bool(row[2])
        if len(row[3]) > 200_000:
            f['warnings'].add('oversized_source_evidence')
            continue
        try:
            payload = json.loads(row[3])
            if not isinstance(payload,dict):
                raise ValueError()
        except (ValueError,TypeError):
            f['warnings'].add('malformed_source_evidence')
            continue
        # observed_at is an IMPORT timestamp for these sources, never evidence freshness.
        for field in ('scraped_at','website_checked_at','email_checked_at'):
            if payload.get(field):
                f['dates'].append(payload[field])
        if payload.get('scraped_at'):
            f['collection_dates'].append(payload['scraped_at'])
        elif row[1] == 'yelp':
            # Documented collection month; conservative first day, not an invented observation.
            f['dates'].append('2025-05-01')
            f['collection_dates'].append('2025-05-01')
        f['notes'] |= bool(payload.get('notes'))
        kind = str(payload.get('type','')).strip().casefold()
        if kind in ('nonprofit','non-profit','non profit'):
            f['types'].add('nonprofit')
        elif kind in ('business','private_business'):
            f['types'].add('private_business')
    for row in db.execute('''SELECT s.organization_id,i.reason FROM import_issues i
        JOIN source_records s ON s.source=i.source AND s.source_record_id=i.source_record_id'''):
        facts[row[0]]['warnings'].add(row[1])
    # Migration collisions identify candidates in issue JSON, with no source-record join.
    for row in db.execute("SELECT details_json FROM import_issues WHERE reason='identity_collision'"):
        try:
            ids = json.loads(row[0]).get('candidate_ids',[])
            if isinstance(ids,list):
                for oid in ids:
                    if isinstance(oid,str):
                        facts[oid]['warnings'].add('identity_collision')
        except (ValueError,AttributeError):
            pass
    for row in db.execute('SELECT organization_id,checked_at FROM website_checks UNION ALL SELECT organization_id,scanned_at FROM website_email_scans'):
        facts[row[0]]['dates'].append(row[1])
    return facts


def evaluate(org, membership, facts, config, evaluation_date):
    rule = config['campaigns'][membership['campaign_id']]
    labels = parse_categories(org.get('category'))
    canonical = {config['aliases'].get(label.casefold(),label.casefold()) for label in labels}
    choices = []
    for label in canonical:
        category = config['categories'].get(label,{})
        priority = rule['priorities'].get(label,category.get('priority','Unclassified') if rule['use_business_priorities'] else 'Unclassified')
        choices.append((PRIORITIES.index(priority),label,category.get('group','Unmapped')))
    _, selected, industry = min(choices,default=(7,'Uncategorized','Unmapped'))
    priority = PRIORITIES[min((v[0] for v in choices),default=7)]
    warnings = set(facts['warnings'])
    unclassified = sorted(label for _,label,_ in choices if label not in config['categories'] or (rule['priorities'].get(label,config['categories'][label]['priority'] if rule['use_business_priorities'] else 'Unclassified') == 'Unclassified'))
    if unclassified or not labels:
        warnings.add('unclassified_category')
    if not org.get('street_address') or not org.get('zip_code'):
        warnings.add('incomplete_address')
    if org.get('legal_status') != 'verified':
        warnings.add('type_and_legal_status_unverified')
    if facts['types'] - {org['organization_type']}:
        warnings.add('organization_type_conflict')
    # Explicit source nonprofit categories conflict with a private-business type; never reclassify.
    if org['organization_type']=='private_business' and canonical & {'aging','arts & culture','education','health','housing','immigration','legal services','youth services','nonprofit organization'}:
        warnings.add('type_category_conflict')
    if '_economic_context' in org and config.get('economics',{}).get('geography',False):
        market,geo_warnings=enriched_geography(org,config,org['_economic_context'])
    else:
        market,geo_warnings=geography(org,config)
    warnings.update(geo_warnings)
    dates = [d for value in facts['dates']+[org.get('last_updated')] if (d:=evidence_date(value,evaluation_date))]
    freshness = 'unknown' if not dates else ('stale' if (evaluation_date-max(dates)).days>config['stale_days'] else 'current')
    if freshness != 'current':
        warnings.add('evidence_'+freshness)
    collection_dates = [d for value in facts['collection_dates'] if (d:=evidence_date(value,evaluation_date))]
    collection_freshness = 'unknown' if not collection_dates else ('stale' if (evaluation_date-max(collection_dates)).days>config['stale_days'] else 'current')
    if collection_freshness != 'current':
        warnings.add('collection_'+collection_freshness)
    permission = 'approved'
    for source in facts['sources']:
        status = config['source_permissions'].get(source,'unresolved')
        if status == 'denied':
            permission = 'denied'; break
        if status != 'approved':
            permission = 'unresolved'
    if not facts['sources']:
        permission = 'unresolved'
    if permission != 'approved':
        warnings.add('source_permission_'+permission)
    status, reasons = 'eligible', []
    if rule['types'] and org['organization_type'] not in rule['types']:
        status, reasons = 'needs_review', ['campaign_type_mismatch']
    if rule['require_relationship'] and not membership.get('relationship_context','').strip():
        status, reasons = 'needs_review', reasons+['explicit_relationship_required']
    if config['geography']['exclude_outside'] and market not in ('unknown',*config['geography']['targets']):
        status, reasons = 'excluded', reasons+['outside_campaign_targets']
    if market == 'unknown':
        warnings.add('geography_review_required')
    # Preserve pre-M2 operator qualification/workflow decisions; do not interpret unreviewed as a decision.
    legacy_status = membership['qualification_status']
    manual = membership.get('manual_status') or (legacy_status if legacy_status in OUTCOMES else None)
    if manual:
        status = manual; reasons.append('manual_decision: '+(membership.get('manual_reason') or 'existing qualification'))
    elif legacy_status not in (None,'unreviewed',*OUTCOMES):
        status = 'needs_review'; reasons.append('existing_qualification_requires_review')
    workflow = membership.get('workflow_state','pending_review')
    if legacy_status in ('held','hold','suppressed','do_not_contact'):
        status = 'excluded' if legacy_status in ('suppressed','do_not_contact') else 'on_hold'
        reasons.append('existing_qualification_decision')
    if workflow in ('on_hold','held','suppressed','excluded','do_not_contact'):
        status = 'excluded' if workflow in ('suppressed','excluded','do_not_contact') else 'on_hold'
        reasons.append('existing_workflow_decision')
    if warnings & {'identity_collision','source_identity_changed'}:
        status = 'needs_review'; reasons.append('identity_conflict')
    if facts['prior'] or workflow in ('contacted','sent','awaiting_reply','responded') or org.get('lead_qualification_status')=='contacted':
        status = 'on_hold'; reasons.append('prior_contact_review')
    if org.get('suppression_reason') or org.get('lead_qualification_status') in ('do_not_contact','suppressed','excluded'):
        status = 'excluded'; reasons.append('global_suppression')
    # Explicit negative human decisions always prevail over automatic holds/review.
    if manual in ('excluded','on_hold'):
        status = manual; reasons.append('human_gate')
    if org.get('suppression_reason') or org.get('lead_qualification_status') in ('do_not_contact','suppressed','excluded') or workflow in ('suppressed','excluded','do_not_contact') or legacy_status in ('suppressed','do_not_contact','excluded') or manual=='excluded':
        status = 'excluded'
    elif workflow in ('on_hold','held','hold') or legacy_status in ('on_hold','held','hold'):
        status = 'on_hold'
    website = bool(org.get('website'))
    description = bool((org.get('description') or '').strip())
    notes = facts['notes']
    research = int(website)+int(description)+int(notes)
    contact = int(bool(org.get('email') or org.get('phone') or facts['contact']))+int(facts['named'])
    g = config['geography']
    geo_order = g['preference'].index(market) if market in g['preference'] else len(g['preference'])+(market=='outside')
    confidence = len(warnings & {'incomplete_address','weak_name_overlap','source_identity_changed','identity_collision','organization_type_conflict'})
    # Transparent lexicographic ordering; no probability/budget estimate or economic placeholder.
    key = [OUTCOMES.index(status),PRIORITIES.index(priority),-membership.get('manual_priority',0),geo_order]
    if rule['description_first']:
        key.append(-int(description))
    key += [-research,-contact,{'current':0,'stale':1,'unknown':2}[freshness],confidence,org['organization_id']]
    rationale = config['categories'].get(selected,{}).get('rationale','No established category priority')
    if priority=='Unclassified':
        rationale = 'No established category priority for this campaign'
    return {
        'organization_id':org['organization_id'], 'campaign_id':membership['campaign_id'],
        'profile_version':membership['profile_version'], 'config_version':config['version'],
        'evaluation_date':evaluation_date.isoformat(), 'eligibility':status,
        'reasons':reasons or ['no_technical_gate'], 'priority':priority,
        'selected_category':selected, 'category_rationale':rationale, 'industry':industry,
        'categories':sorted(labels), 'unclassified_categories':unclassified,
        'geography':market, 'research_readiness':research, 'contact_readiness':contact,
        'website_claim':website, 'description':description, 'notes':notes,
        'named_contact':facts['named'], 'freshness':freshness,
        'collection_freshness':collection_freshness,
        'evidence_confidence':{'freshness':freshness,'identity_warning_count':confidence,'claims_verified':False},
        'evidence_date':max(dates).isoformat() if dates else None,
        'warnings':sorted(warnings), 'source_permission':permission,
        'research_authorized':False, 'sort_key':key,
    }



def rank_campaign(db, campaign, config, evaluation_date, *, persist=False, adopt=False):
    validate_config(config)
    if campaign not in config['campaigns']:
        raise ValueError('unknown campaign')
    evaluation = date.fromisoformat(evaluation_date)
    if adopt and not persist:
        raise ValueError('adoption requires persistence')
    if adopt:
        adopt_config(db,campaign,config)
    members = [dict(r) for r in db.execute('SELECT * FROM campaign_memberships WHERE campaign_id=?',(campaign,))]
    if persist:
        saved = db.execute('SELECT config_json FROM ranking_configurations WHERE version=?',(config['version'],)).fetchone()
        if not saved or saved[0] != canonical_json(config):
            raise ValueError('explicit configuration adoption required')
        versions = {r[0]:json.loads(r[1]) for r in db.execute('SELECT version,profile_json FROM campaigns WHERE campaign_id=?',(campaign,))}
        if any((versions[m['profile_version']]['qualification'] or {}).get('ranking_config_version') != config['version'] for m in members):
            raise ValueError('membership profile differs; explicit adoption required')
    if not members:
        return [],0
    facts = inventory(db)
    organizations = {r['organization_id']:dict(r) for r in db.execute('SELECT * FROM organizations')}
    economic = config.get('economics')
    if economic:
        from .economics import context, load_reference, reorder_economics, zip5, reference_market
        refs = load_reference(db, economic.get('region'))
        for org in organizations.values():
            z=refs['zbp'].get(zip5(org.get('zip_code')))
            org['_economic_context'] = {'reference_market':reference_market(z),'state':z['state'] if z else None}
    results = sorted((evaluate(organizations[m['organization_id']],m,facts[m['organization_id']],config,evaluation) for m in members),key=lambda r:r['sort_key'])
    if economic:
        contexts={}
        for result in results:
            org=organizations[result['organization_id']]
            key=(zip5(org.get('zip_code')),result['selected_category'])
            if key not in contexts:
                contexts[key]=context(org,refs,result['selected_category'])
            result['economic_context'] = contexts[key]
            result['economic_mode'] = economic['mode']
            result['economic_method_version'] = 1
            result['economic_region'] = list(refs['region'])
        results = reorder_economics(results,economic['mode'],description_first=config['campaigns'][campaign]['description_first'])
    changed = 0
    if persist:
        by_id = {m['organization_id']:m for m in members}
        for ordinal,result in enumerate(results,1):
            result['rank'] = ordinal
            snapshot=dict(result)
            if 'economic_context' in snapshot:
                ctx=snapshot.pop('economic_context')
                snapshot['economic_reference']={k:ctx[k] for k in ('zip5','releases')}
            payload = canonical_json(snapshot)
            old = by_id[result['organization_id']]
            if old['ranking_json'] != payload or old['ranking'] != ordinal:
                # qualification_status remains the human/legacy field. Computed outcome lives in ranking_json.
                db.execute('UPDATE campaign_memberships SET ranking=?,ranking_json=? WHERE organization_id=? AND campaign_id=?',(ordinal,payload,result['organization_id'],campaign))
                changed += 1
    else:
        for ordinal,result in enumerate(results,1):
            result['rank'] = ordinal
    return results,changed


def select_batch(results, *, limit=30, category=None, industry=None, geography=None, minimum=None, diversify=False, allocations=None):
    if type(limit) is not int or not 1 <= limit <= 1000 or minimum not in (None,*PRIORITIES):
        raise ValueError('invalid batch limit or minimum priority')
    if any(value is not None and (not isinstance(value,str) or len(value)>300) for value in (category,industry,geography)) or type(diversify) is not bool:
        raise ValueError('invalid research selection filter')
    if allocations is None:
        allocations = {}
    if not isinstance(allocations,dict) or len(allocations)>100 or any(not isinstance(k,str) or len(k)>300 or type(v) is not int or not 0<=v<=1000 for k,v in allocations.items()) or sum(allocations.values())>limit:
        raise ValueError('invalid industry allocations')
    candidates=[]; seen=set()
    for r in sorted(results,key=lambda r:r['sort_key']):
        if r['organization_id'] in seen or r['eligibility']!='eligible':
            continue
        if category and category.casefold() not in {v.casefold() for v in (*r['categories'],r['selected_category'])}:
            continue
        if industry and r['industry']!=industry or geography and r['geography']!=geography:
            continue
        if minimum and PRIORITIES.index(r['priority'])>PRIORITIES.index(minimum):
            continue
        candidates.append(r); seen.add(r['organization_id'])
    chosen=[]; selected=set()
    def take(r):
        if len(chosen)<limit and r['organization_id'] not in selected:
            chosen.append(r); selected.add(r['organization_id'])
    for group,count in allocations.items():
        for r in [r for r in candidates if r['industry']==group][:count]:
            take(r)
    remaining=[r for r in candidates if r['organization_id'] not in selected]
    if diversify:
        groups=defaultdict(list)
        for r in remaining:
            groups[r['industry']].append(r)
        # Industry order follows each group's best ranked candidate; round-robin fills shortages.
        while groups and len(chosen)<limit:
            for group in list(groups):
                take(groups[group].pop(0))
                if not groups[group]:
                    del groups[group]
    else:
        for r in remaining:
            take(r)
    return chosen


def summarize(results):
    fields=('eligibility','priority','geography','research_readiness','contact_readiness','freshness','source_permission','industry')
    report={field:dict(Counter(r[field] for r in results)) for field in fields}
    report['evaluated']=len(results)
    report['warnings']=dict(Counter(w for r in results for w in r['warnings']))
    report['unclassified_categories']=dict(Counter(c for r in results for c in r['unclassified_categories']))
    report['holds']=dict(Counter(reason for r in results for reason in r['reasons'] if reason in ('prior_contact_review','global_suppression','identity_conflict')))
    return report
