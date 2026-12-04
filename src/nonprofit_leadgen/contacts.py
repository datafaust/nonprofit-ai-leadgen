"""Canonical addresses with organization-specific, unverified source observations."""
import re
import uuid


def email_address(value):
    if not isinstance(value,str) or len(value)>254:
        return None
    value=value.strip().casefold()
    if not re.fullmatch(r"[a-z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?\.[a-z]{2,63}",value):
        return None
    local, domain = value.rsplit('@', 1)
    if len(local)>64 or local.startswith('.') or local.endswith('.') or '..' in local:
        return None
    if any(not label or len(label)>63 or label.startswith('-') or label.endswith('-') for label in domain.split('.')):
        return None
    return value


def observe_contact(db, org_id, email, name, role, source, source_id, url, at, method):
    email = email_address(email)
    if not email and not name:
        return 0
    # Name-only identities are scoped to an observation, never matched globally by name.
    contact_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f'{source}:{source_id}:{name}')) if not email else str(uuid.uuid5(uuid.NAMESPACE_URL, 'email:'+email))
    created = db.execute('INSERT OR IGNORE INTO contacts VALUES (?,?,?)',(contact_id,email,name)).rowcount
    if email:
        contact_id = db.execute('SELECT contact_id FROM contacts WHERE email=?',(email,)).fetchone()[0]
    db.execute('''INSERT OR IGNORE INTO contact_observations
        (organization_id,contact_id,source,source_record_id,source_url,observed_at,extraction_method,reported_name,reported_role)
        VALUES (?,?,?,?,?,?,?,?,?)''',(org_id,contact_id,source,source_id,url or '',at,method,name,role))
    return created
