"""Local-only lead browser and human-reviewed outreach drafts."""
import hmac
import json
import secrets
import sqlite3
from datetime import datetime
from contextlib import closing
from pathlib import Path
from urllib.parse import quote, urlsplit

from flask import Flask, abort, redirect, render_template, request, url_for

from .categories import CATEGORIES, CATEGORY_FILTER, normalize_category
from .normalize import BOROUGHS
from .outreach import DraftError, LENGTHS, OBJECTIVES, TONES, generate_draft, list_installed_models, preferred_model
from .storage import connect, edit_outreach_draft, record_email_contact, save_outreach_draft

PAGE_SIZE = 50
MAX_QUERY_LENGTH = 100
WEBSITE_EMAIL_EXISTS = """EXISTS (SELECT 1 FROM website_emails e
    WHERE e.organization_id=o.organization_id AND e.claimed_url=o.website)"""


def _connect_read_only(path: Path):
    uri = f"file:{quote(str(path), safe='/')}?mode=ro"
    db = sqlite3.connect(uri, uri=True)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA query_only=ON")
    return db


def _like_pattern(value: str) -> str:
    return "%" + value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def _website_href(value):
    """Validate stored, untrusted URLs for browser navigation; never fetch them."""
    if not isinstance(value, str) or not value or len(value) > 2000:
        return None
    if any(char.isspace() or ord(char) < 32 or ord(char) == 127 for char in value) or "\\" in value:
        return None
    try:
        parts = urlsplit(value)
        if parts.scheme.lower() not in ("http", "https") or not parts.hostname or parts.username is not None or parts.password is not None:
            return None
        parts.port  # Reject malformed ports too.
    except ValueError:
        return None
    return value


def _list_state():
    """Allowlisted local list navigation state from untrusted query parameters."""
    query = request.args.get("q", "", type=str).strip()
    if len(query) > MAX_QUERY_LENGTH:
        abort(400)
    borough = request.args.get("borough", "", type=str).strip()
    if borough and borough.casefold() not in BOROUGHS:
        abort(400)
    borough = BOROUGHS.get(borough.casefold(), "")
    try:
        category = normalize_category(request.args.get("category", ""))
    except ValueError:
        abort(400)
    website_status = request.args.get("website_status", "", type=str).strip()
    if website_status not in ("", "reachable"):
        abort(400)
    email_status = request.args.get("email_status", "", type=str).strip()
    if email_status not in ("", "with_email", "without_email"):
        abort(400)
    page = request.args.get("page", 1, type=int)
    if page < 1 or page > 100_000:
        abort(400)
    return dict(q=query, borough=borough, category=category, website_status=website_status, email_status=email_status, page=page)


def create_app(db_path="data/nonprofits.db"):
    path = Path(db_path).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(f"Database not found: {path}. Run 'uv run nonprofit-leadgen ingest' first.")
    # Idempotent schema initialization adds the draft table to existing local databases.
    connect(path).close()
    app = Flask(__name__)
    app.jinja_env.filters["website_href"] = _website_href
    app.config["TRUSTED_HOSTS"] = ["127.0.0.1", "localhost"]
    app.config["MAX_CONTENT_LENGTH"] = 12_000
    app.config["DRAFT_CSRF_TOKEN"] = secrets.token_urlsafe(32)

    @app.before_request
    def validate_navigation():
        if request.endpoint in ("index", "detail", "create_draft", "save_draft_edit", "record_contact"):
            _list_state()

    @app.context_processor
    def navigation_context():
        state = _list_state() if request.endpoint in ("index", "detail", "create_draft", "save_draft_edit", "record_contact") else {}
        # Do not propagate arbitrary parameters or accept a user-supplied destination.
        state = {key: value for key, value in state.items() if value and not (key == "page" and value == 1)}
        return dict(list_state=state, results_url=url_for("index", **state))

    @app.after_request
    def security_headers(response):
        response.headers["Content-Security-Policy"] = "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/")
    def index():
        state = _list_state()
        query, borough = state["q"], state["borough"]
        website_status, email_status, page = state["website_status"], state["email_status"], state["page"]
        filters, params = [], []
        if query:
            filters.append("(o.name LIKE ? ESCAPE '\\' OR o.description LIKE ? ESCAPE '\\')")
            pattern = _like_pattern(query)
            params.extend((pattern, pattern))
        if borough:
            filters.append("o.borough = ?")
            params.append(borough)
        if state["category"]:
            filters.append(CATEGORY_FILTER)
            params.append(state["category"])
        if website_status == "reachable":
            filters.append("""(SELECT w.status FROM website_checks w
                              WHERE w.organization_id=o.organization_id AND w.claimed_url=o.website
                              ORDER BY w.check_id DESC LIMIT 1) = ?""")
            params.append("reachable")
        if email_status == "with_email":
            filters.append(WEBSITE_EMAIL_EXISTS)
        elif email_status == "without_email":
            filters.append("NOT " + WEBSITE_EMAIL_EXISTS)
        where = " WHERE " + " AND ".join(filters) if filters else ""
        with closing(_connect_read_only(path)) as db:
            total = db.execute("SELECT COUNT(*) FROM organizations o" + where, params).fetchone()[0]
            pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
            if page > pages:
                abort(404)
            rows = db.execute(
                "SELECT o.organization_id, o.name, o.borough, o.category, o.website, o.phone, o.contact_verification_status, "
                "(SELECT MAX(c.sent_at) FROM email_contacts c WHERE c.organization_id=o.organization_id) AS last_contacted_at, "
                "(SELECT w.status FROM website_checks w WHERE w.organization_id=o.organization_id AND w.claimed_url=o.website ORDER BY w.check_id DESC LIMIT 1) AS website_status, "
                + WEBSITE_EMAIL_EXISTS + " AS has_website_email "
                "FROM organizations o" + where + " ORDER BY o.name COLLATE NOCASE, o.organization_id LIMIT ? OFFSET ?",
                (*params, PAGE_SIZE, (page - 1) * PAGE_SIZE),
            ).fetchall()
        return render_template("leads.html", leads=rows, total=total, page=page, pages=pages, q=query, borough=borough, boroughs=BOROUGHS.values(), category=state["category"], categories=CATEGORIES, website_status=website_status, email_status=email_status)

    def detail_page(lead_id, error=None, form=None, models=None, contact_error=None):
        if len(lead_id) > 64:
            abort(404)
        with closing(_connect_read_only(path)) as db:
            lead = db.execute("SELECT * FROM organizations WHERE organization_id=?", (lead_id,)).fetchone()
            if lead is None:
                abort(404)
            contacts = db.execute("""SELECT sent_at, recorded_at FROM email_contacts
                WHERE organization_id=? ORDER BY sent_at DESC, contact_id DESC LIMIT 30""", (lead_id,)).fetchall()
            sources = db.execute(
                "SELECT source, source_record_id, source_url, claimed_website, extracted_at, extraction_method "
                "FROM source_records WHERE organization_id=? ORDER BY source, source_record_id", (lead_id,)
            ).fetchall()
            checks = db.execute("""SELECT claimed_url, checked_at, status, final_url, http_status, error_type
                                   FROM website_checks WHERE organization_id=? AND claimed_url=?
                                   ORDER BY check_id DESC LIMIT 5""", (lead_id, lead["website"])).fetchall()
            website_emails = db.execute("""SELECT email, source_url, discovered_at, verification_status
                FROM website_emails WHERE organization_id=? AND claimed_url=? ORDER BY email""",
                (lead_id, lead["website"])).fetchall()
            drafts = db.execute("""SELECT draft_id, objective, tone, length, model, created_at, status
                FROM outreach_drafts WHERE organization_id=? ORDER BY draft_id DESC LIMIT 30""", (lead_id,)).fetchall()
            selected = request.args.get("draft", type=int)
            draft = db.execute("SELECT * FROM outreach_drafts WHERE draft_id=? AND organization_id=?", (selected, lead_id)).fetchone() if selected else None
            if selected and draft is None:
                abort(404)
        model_error = None
        if models is None:
            try:
                models = list_installed_models()
            except DraftError as exc:
                models = []
                model_error = str(exc)
        if not models and model_error is None:
            model_error = "No writing models are installed in Ollama. Install one manually, then reload."
        return render_template("detail.html", lead=lead, sources=sources, checks=checks, website_emails=website_emails,
                               drafts=drafts, draft=draft, warnings=json.loads(draft["warnings_json"]) if draft else [],
                               objectives=OBJECTIVES, tones=TONES, lengths=LENGTHS, csrf_token=app.config["DRAFT_CSRF_TOKEN"],
                               models=models, default_model=preferred_model(models), model_error=model_error,
                               error=error, form=form or {}, contacts=contacts, contact_error=contact_error)

    @app.get("/leads/<lead_id>")
    def detail(lead_id):
        return detail_page(lead_id)

    def require_csrf():
        token = request.form.get("csrf_token", "")
        if not hmac.compare_digest(token, app.config["DRAFT_CSRF_TOKEN"]):
            abort(403)
        if request.content_length is not None and request.content_length > 12_000:
            abort(413)

    @app.post("/leads/<lead_id>/drafts")
    def create_draft(lead_id):
        require_csrf()
        form = {key: request.form.get(key, "") for key in ("objective", "tone", "length", "instructions", "model")}
        if len(lead_id) > 64:
            abort(404)
        with closing(_connect_read_only(path)) as db:
            lead = db.execute("SELECT * FROM organizations WHERE organization_id=?", (lead_id,)).fetchone()
        if lead is None:
            abort(404)
        try:
            models = list_installed_models()
            if form["model"] not in models:
                raise DraftError("Choose an installed Ollama model from the list.")
            model, result = generate_draft(lead, **form)
        except DraftError as exc:
            return detail_page(lead_id, error=str(exc), form=form), 400
        with closing(connect(path)) as db:
            draft_id = save_outreach_draft(db, lead_id, form["objective"], form["tone"], form["length"], model, result)
        return redirect(url_for("detail", lead_id=lead_id, draft=draft_id, **_list_state()) + "#outreach", code=303)

    @app.post("/leads/<lead_id>/contacts")
    def record_contact(lead_id):
        require_csrf()
        if len(lead_id) > 64:
            abort(404)
        with closing(_connect_read_only(path)) as db:
            if db.execute("SELECT 1 FROM organizations WHERE organization_id=?", (lead_id,)).fetchone() is None:
                abort(404)
        value = request.form.get("sent_at", "")
        try:
            sent_at = datetime.strptime(value, "%Y-%m-%dT%H:%M")
            if len(value) != 16 or sent_at.isoformat(timespec="minutes") != value:
                raise ValueError
        except ValueError:
            return detail_page(lead_id, contact_error="Enter a valid sent date and time."), 400
        with closing(connect(path)) as db:
            record_email_contact(db, lead_id, value)
        return redirect(url_for("detail", lead_id=lead_id, **_list_state()) + "#contact-history", code=303)

    @app.post("/leads/<lead_id>/drafts/<int:draft_id>/edit")
    def save_draft_edit(lead_id, draft_id):
        require_csrf()
        subject = request.form.get("subject", "")
        body = request.form.get("body", "")
        if len(lead_id) > 64 or not subject.strip() or not body.strip() or len(subject) > 200 or len(body) > 4000:
            abort(400)
        with closing(connect(path)) as db:
            if not edit_outreach_draft(db, draft_id, lead_id, subject, body):
                abort(404)
        return redirect(url_for("detail", lead_id=lead_id, draft=draft_id, **_list_state()) + "#outreach", code=303)

    return app
