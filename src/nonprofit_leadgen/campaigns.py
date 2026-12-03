"""Small versioned campaign profiles and explicit enrollment."""
import json
import re
from datetime import datetime, timezone
from pathlib import Path

PROFILE_PATH = Path(__file__).with_name('campaign_profiles.json')


def load_profiles(db, path=PROFILE_PATH):
    if Path(path).stat().st_size > 1_000_000:
        raise ValueError('oversized campaign configuration')
    profiles = json.loads(Path(path).read_text(encoding='utf-8'))
    if not isinstance(profiles, list) or len(profiles) > 100:
        raise ValueError('expected at most 100 campaign profiles')
    for profile in profiles:
        if not isinstance(profile, dict) or set(profile) != {'campaign_id', 'version', 'name', 'services', 'qualification', 'research', 'opportunities', 'outreach', 'daily_quota'}:
            raise ValueError('invalid campaign profile fields')
        key, revision = profile['campaign_id'], profile['version']
        if not isinstance(key, str) or not re.fullmatch(r'[a-z][a-z0-9_]{0,63}', key) or type(revision) is not int or revision < 1:
            raise ValueError('invalid campaign identity')
        if not isinstance(profile['name'], str) or not 1 <= len(profile['name']) <= 200:
            raise ValueError('invalid campaign name')
        if not isinstance(profile['services'], list) or len(profile['services']) > 30 or any(not isinstance(s,str) or len(s)>200 for s in profile['services']):
            raise ValueError('invalid services')
        if any(profile[f] is not None and not isinstance(profile[f],dict) for f in ('qualification','research','opportunities','outreach')):
            raise ValueError('instructions must be objects or null')
        quota = profile['daily_quota']
        if quota is not None and (type(quota) is not int or not 0 <= quota <= 10000):
            raise ValueError('invalid daily quota')
        payload = json.dumps(profile,sort_keys=True)
        if len(payload)>16000:
            raise ValueError('oversized campaign profile')
        old = db.execute('SELECT profile_json FROM campaigns WHERE campaign_id=? AND version=?',(key,revision)).fetchone()
        if old and old[0] != payload:
            raise ValueError('campaign versions are immutable; increment version')
        db.execute('INSERT OR IGNORE INTO campaigns VALUES (?,?,?)',(key,revision,payload))


def enroll(db, organization_id, campaign_id, source='operator', profile_version=None):
    if profile_version is None:
        profile_version = db.execute('SELECT MAX(version) FROM campaigns WHERE campaign_id=?',(campaign_id,)).fetchone()[0]
    if profile_version is None:
        raise ValueError('unknown campaign')
    return db.execute('''INSERT OR IGNORE INTO campaign_memberships
        (organization_id,campaign_id,profile_version,enrolled_at,enrollment_source)
        VALUES (?,?,?,?,?)''',(organization_id,campaign_id,profile_version,datetime.now(timezone.utc).isoformat(),source)).rowcount
