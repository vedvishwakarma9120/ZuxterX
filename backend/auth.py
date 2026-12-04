import os
import hmac
import secrets
import requests
from functools import wraps
from flask import g, request
from werkzeug.exceptions import Forbidden, Unauthorized, ServiceUnavailable
from datetime import datetime
from .storage import Table, connection


def auth_request(path, data=None, token=None, method="POST"):
    headers = {"apikey": os.environ["SUPABASE_PUBLISHABLE_KEY"]}
    if token:
        headers["Authorization"] = "Bearer " + token
    try:
        res = requests.request(method, os.environ["SUPABASE_URL"] + "/auth/v1/" + path,
                               json=data, headers=headers, timeout=12)
        result = res.json()
    except (requests.RequestException, ValueError):
        raise ServiceUnavailable("Account service unavailable")
    return result, res.status_code


def identity():
    if "identity" not in g:
        scheme, _, token = request.headers.get("Authorization", "").partition(" ")
        if not token or scheme != "Bearer":
            raise Unauthorized()
        data, status = auth_request("user", token=token, method="GET")
        if status != 200 or not data.get("id"):
            raise Unauthorized()
        g.identity = data
    return g.identity


def signed_in(fn):
    @wraps(fn)
    def check(*args, **kwargs):
        account = identity()
        profiles = Table("profiles")
        profile = profiles.first("id = %s", (account["id"],))
        if not profile:
            raise Unauthorized()
        if profile.get("banned"):
            expires = profile.get("banExpires")
            if not expires or expires > datetime.utcnow():
                raise Forbidden("Account suspended")
            profiles.update("id = %s", (account["id"],), fields={"banned": False, "banExpires": None})
        return fn(*args, **kwargs)
    return check


def current_user_id():
    return identity()["id"]


def admin_emails():
    return {item.strip().lower() for item in os.getenv("ADMIN_EMAILS", "").split(",") if item.strip()}


def admin_token_hash(token):
    return hmac.digest(os.environ["ADMIN_PASSWORD"].encode(), token.encode(), "sha256").hex()


def start_admin_session(email, password):
    expected = os.getenv("ADMIN_PASSWORD")
    if not expected or not isinstance(password, str) or not hmac.compare_digest(password.encode(), expected.encode()) or email not in admin_emails():
        raise Unauthorized("Invalid admin email or password")
    token = secrets.token_urlsafe(32)
    db = connection()
    db.execute("delete from zuxterx.admin_sessions where expires_at <= now()")
    db.execute("insert into zuxterx.admin_sessions values (%s, %s, now() + interval '8 hours')",
               (admin_token_hash(token), email))
    return token


def require_admin():
    scheme, _, token = request.headers.get("Authorization", "").partition(" ")
    if scheme != "AdminBearer" or len(token) != 43 or not os.getenv("ADMIN_PASSWORD"):
        raise Unauthorized()
    g.admin_hash = admin_token_hash(token)
    row = connection().execute("select email from zuxterx.admin_sessions where token_hash = %s and expires_at > now()",
                               (g.admin_hash,)).fetchone()
    if not row:
        raise Unauthorized()
    return row[0], row[0] in admin_emails()

