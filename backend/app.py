import os
import re
import time
from functools import wraps
from datetime import datetime, date, timedelta, timezone
from dotenv import load_dotenv
from flask import Flask, g, request, jsonify
from flask_cors import CORS
from markupsafe import escape as html_escape
import requests as requests_lib
from psycopg import OperationalError
from werkzeug.exceptions import HTTPException
from .auth import auth_request, signed_in, current_user_id, require_admin, start_admin_session
from .storage import Table, connection, finish_request, close_connection

load_dotenv(os.path.join(os.path.dirname(__file__), '..', '.env'))

app = Flask(__name__)

CORS(app, resources={r"/*": {"origins": ["https://zuxter-x.vercel.app", "http://localhost:5173", "http://localhost:5174"]}}, supports_credentials=True)

@app.after_request
def after_request(response):
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-Frame-Options'] = 'DENY'
    response.headers['X-XSS-Protection'] = '1; mode=block'
    response.headers['Strict-Transport-Security'] = 'max-age=31536000; includeSubDomains'
    response.headers['Referrer-Policy'] = 'strict-origin-when-cross-origin'
    response.headers['Permissions-Policy'] = 'camera=(), microphone=(), geolocation=()'
    return response

app.after_request(finish_request)
app.teardown_appcontext(close_connection)

@app.errorhandler(HTTPException)
def http_error(error):
    return jsonify(msg=error.description), error.code

@app.errorhandler(OperationalError)
def database_unavailable(error):
    return jsonify(msg="The database is unavailable. Please try again later."), 503

users = Table("profiles")
posts = Table("posts")
tickets = Table("tickets")
custom_achievements = Table("achievements")
messages_col = Table("messages")
notifications_col = Table("notifications")

BREVO_API_KEY = os.getenv("BREVO_API_KEY")
BREVO_SENDER_EMAIL = os.getenv("BREVO_SENDER_EMAIL", "vedvishwakarma9120@gmail.com")


# ── Rate limiter (in-memory) ─────────────────────────────────────────────────
_rate_limits = {}

def is_rate_limited(key, max_requests, window_seconds):
    """Simple in-memory rate limiter. Returns True if rate limit exceeded."""
    now = time.time()
    if key not in _rate_limits:
        _rate_limits[key] = []
    _rate_limits[key] = [t for t in _rate_limits[key] if now - t < window_seconds]
    if len(_rate_limits[key]) >= max_requests:
        return True
    _rate_limits[key].append(now)
    return False

# ── OTP helpers ──────────────────────────────────────────────────────────────
OTP_EXPIRY_SECONDS = 300   # 5 minutes
OTP_MAX_ATTEMPTS   = 5

def validate_password(password):
    """Enforce strong password requirements. Returns error message or None."""
    if len(password) < 8:
        return "Password must be at least 8 characters."
    if not re.search(r'[A-Z]', password):
        return "Password must include an uppercase letter."
    if not re.search(r'[a-z]', password):
        return "Password must include a lowercase letter."
    if not re.search(r'[0-9]', password):
        return "Password must include a number."
    return None


# ══════════════════════════════════════════════════════════════════════════════
# HELPERS
# ══════════════════════════════════════════════════════════════════════════════

def today_str():
    return date.today().isoformat()

def serialize_user(u):
    return {
        "id":           str(u["_id"]),
        "name":         u.get("name", ""),
        "email":        u.get("email", ""),
        "xp":           u.get("xp", 0),
        "streak":       u.get("streak", 0),
        "maxStreak":    u.get("maxStreak", 0),
        "lastActive":   u.get("lastActive", ""),
        "badges":       u.get("badges", []),
        "customBadges": u.get("customBadges", []),
        "specialBadges": u.get("specialBadges", []),
        "featuresUsed": u.get("featuresUsed", []),
        "plans":        u.get("plans", 0),
        "qSets":        u.get("qSets", 0),
        "summaries":    u.get("summaries", 0),
        "avatar":       u.get("avatar", None),
        "banned":       u.get("banned", False),
        "createdAt":    u.get("createdAt", ""),
        "followers":    u.get("followers", []),
        "following":    u.get("following", []),
        "lastSeen":     u.get("lastSeen", ""),
        "roles":        u.get("roles", []),
        "bio":          u.get("bio", ""),
        "messagePrivacy": u.get("messagePrivacy", "Everyone"),
        "banExpires":   u.get("banExpires", None),
    }

def serialize_public_user(u):
    return {
        "id":           str(u["_id"]),
        "name":         u.get("name", ""),
        "xp":           u.get("xp", 0),
        "streak":       u.get("streak", 0),
        "maxStreak":    u.get("maxStreak", 0),
        "badges":       u.get("badges", []),
        "customBadges": u.get("customBadges", []),
        "specialBadges": u.get("specialBadges", []),
        "avatar":       u.get("avatar", None),
        "followers":    u.get("followers", []),
        "following":    u.get("following", []),
        "bio":          u.get("bio", ""),
        "createdAt":    u.get("createdAt", ""),
    }


# ── Helper: purge ghost IDs from a user's followers/following ────────────────
def purge_ghost_ids(user_id: str):
    """Remove any follower/following IDs that no longer exist in the users collection."""
    u = users.first('id = %s', (user_id,))
    if not u:
        return
    raw_followers = u.get("followers", [])
    raw_following = u.get("following", [])
    # Query only the IDs that actually exist
    def existing_ids(id_list):
        valid = []
        for uid in id_list:
            try:
                if users.first('id = %s', (uid,)):
                    valid.append(uid)
            except Exception:
                pass
        return valid
    clean_f  = existing_ids(raw_followers)
    clean_fg = existing_ids(raw_following)
    if len(clean_f) != len(raw_followers) or len(clean_fg) != len(raw_following):
        users.update('id = %s', (user_id,), fields={'followers': clean_f, 'following': clean_fg})

def update_streak_fields(user_doc):
    t         = today_str()
    last      = user_doc.get("lastActive", "")
    streak    = user_doc.get("streak", 0)
    max_s     = user_doc.get("maxStreak", 0)
    if last == t:
        return {}
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    streak    = (streak + 1) if last == yesterday else 1
    max_s     = max(streak, max_s)
    return {"streak": streak, "maxStreak": max_s, "lastActive": t}

def compute_badges(u):
    earned = set(u.get("badges", []))
    if u.get("plans", 0)    >= 1:  earned.add("first_plan")
    if u.get("streak", 0)   >= 3:  earned.add("streak3")
    if u.get("streak", 0)   >= 7:  earned.add("streak7")
    if u.get("qSets", 0)    >= 10: earned.add("ten_q")
    if len(set(u.get("featuresUsed", []))) >= 3: earned.add("explorer")
    return list(earned)

def require_admin_auth(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        admin_email, ok = require_admin()
        if not ok:
            return jsonify({"msg": "Unauthorized"}), 403
        
        # Check if the function signature accepts admin_email
        import inspect
        sig = inspect.signature(f)
        if "admin_email" in sig.parameters:
            kwargs["admin_email"] = admin_email
            
        return f(*args, **kwargs)
    return decorated

def serialize_post(p):
    # Attach author's current special badges so UI can display them
    author_special = []
    if p.get("authorId"):
        try:
            au = users.first('id = %s', (p['authorId'],))
            author_special = au.get("specialBadges", []) if au else []
        except Exception:
            pass
    return {
        "_id":                str(p["_id"]),
        "authorId":           p.get("authorId", ""),
        "authorName":         p.get("authorName", ""),
        "authorEmail":        p.get("authorEmail", ""),
        "authorAvatar":       p.get("authorAvatar", None),
        "authorSpecialBadges": author_special,
        "text":               p.get("text", ""),
        "image":              p.get("image", None),
        "likes":              p.get("likes", []),
        "comments":           p.get("comments", []),
        "createdAt":          p.get("createdAt", "").isoformat() + "Z" if isinstance(p.get("createdAt"), datetime) else p.get("createdAt", ""),
    }

def serialize_ticket(t):
    return {
        "_id":        str(t["_id"]),
        "userId":     t.get("userId", ""),
        "userName":   t.get("userName", ""),
        "userEmail":  t.get("userEmail", ""),
        "subject":    t.get("subject", ""),
        "message":    t.get("message", ""),
        "category":   t.get("category", "other"),
        "status":     t.get("status", "open"),
        "adminReply": t.get("adminReply", ""),
        "createdAt":  t.get("createdAt", "").isoformat() + "Z" if isinstance(t.get("createdAt"), datetime) else t.get("createdAt", ""),
    }


# ══════════════════════════════════════════════════════════════════════════════
# AUTH
# ══════════════════════════════════════════════════════════════════════════════

@app.route("/me", methods=["GET"])
@signed_in
def get_me():
    user_id = current_user_id()
    u = users.first('id = %s', (user_id,))
    if not u:
        return jsonify({"msg": "User not found"}), 404
    # Check for temporary ban expiry
    if u.get("banned"):
        expires = u.get("banExpires")
        if expires and datetime.utcnow() > expires:
            users.update('id = %s', (u['_id'],), fields={'banned': False, 'banExpires': None})
            u = users.first('id = %s', (u['_id'],))
        else:
            return jsonify({"msg": "Account suspended"}), 403
    return jsonify(serialize_user(u))


@app.route("/profile/update", methods=["POST"])
@signed_in
def profile_update():
    user_id = current_user_id()
    data    = request.json or {}
    fields  = {}
    if "name"     in data: fields["name"]     = str(data["name"]).strip()
    if "password" in data:
        pwd_err = validate_password(data["password"])
        if pwd_err:
            return jsonify({"msg": pwd_err}), 400
        _, status = auth_request("user", {"password": data["password"]}, request.headers["Authorization"][7:], method="PUT")
        if status >= 400:
            return jsonify(msg="Password update failed"), status
    if "bio"      in data: fields["bio"]      = str(data["bio"]).strip()
    if "messagePrivacy" in data: fields["messagePrivacy"] = str(data["messagePrivacy"]).strip()
    if not fields and "password" not in data:
        return jsonify({"msg": "Nothing to update"}), 400
    users.update('id = %s', (user_id,), fields=fields)
    # Ensure ban expiry is checked after any update
    u = users.first('id = %s', (user_id,))
    if u.get("banned") and u.get("banExpires") and datetime.utcnow() > u.get("banExpires"):
        users.update('id = %s', (u['_id'],), fields={'banned': False, 'banExpires': None})
    u = users.first('id = %s', (user_id,))
    return jsonify({"msg": "Updated", "name": u["name"], "email": u["email"]})


@app.route("/profile/avatar", methods=["POST"])
@signed_in
def profile_avatar():
    user_id = current_user_id()
    data    = request.json or {}
    avatar  = data.get("avatar")
    if not avatar:
        return jsonify({"msg": "No avatar provided"}), 400
    if len(avatar) > 3 * 1024 * 1024:
        return jsonify({"msg": "Image too large (max 2MB)"}), 400
    users.update('id = %s', (user_id,), fields={'avatar': avatar})
    # Update avatar in all posts by this user
    posts.update("data->>'authorId' = %s", (user_id,), fields={'authorAvatar': avatar})
    return jsonify({"msg": "Avatar updated", "avatar": avatar})


# ══════════════════════════════════════════════════════════════════════════════
# ACTIVITY / XP
# ══════════════════════════════════════════════════════════════════════════════

@app.route("/activity", methods=["POST"])
@signed_in
def activity():
    user_id = current_user_id()
    data    = request.json or {}
    feature = data.get("feature")
    XP_MAP  = {"planner": 20, "questions": 15, "summary": 10}
    STAT_MAP = {"planner": "plans", "questions": "qSets", "summary": "summaries"}
    if feature not in XP_MAP:
        return jsonify({"msg": "Invalid feature"}), 400
    u = users.first('id = %s', (user_id,))
    if not u:
        return jsonify({"msg": "User not found"}), 404
    streak_upd    = update_streak_fields(u)
    features_used = list(set(u.get("featuresUsed", []) + [feature]))
    stat_key      = STAT_MAP[feature]
    set_fields    = {"featuresUsed": features_used}
    set_fields.update(streak_upd)
    users.update('id = %s', (user_id,), increment={'xp': XP_MAP[feature], stat_key: 1}, fields=set_fields)
    u = users.first('id = %s', (user_id,))
    new_badges = compute_badges(u)
    users.update('id = %s', (user_id,), fields={'badges': new_badges})
    u["badges"] = new_badges
    return jsonify(serialize_user(u))


# ══════════════════════════════════════════════════════════════════════════════
# HEARTBEAT (online tracking)
# ══════════════════════════════════════════════════════════════════════════════

@app.route("/heartbeat", methods=["POST"])
@signed_in
def heartbeat():
    user_id = current_user_id()
    users.update('id = %s', (user_id,), fields={'lastSeen': datetime.utcnow().isoformat()})
    # Opportunistically purge stale follower IDs (runs every 60s in the background)
    try:
        purge_ghost_ids(user_id)
    except Exception:
        pass
    return jsonify({"ok": True})


# ══════════════════════════════════════════════════════════════════════════════
# LEADERBOARD
# ══════════════════════════════════════════════════════════════════════════════

@app.route("/leaderboard", methods=["GET"])
def leaderboard():
    top = list(users.rows("data->>'banned' is distinct from %s", ('true',), order="coalesce((data->>'xp')::int,0) desc", limit=10))
    return jsonify([{
        "id":            str(u["_id"]),
        "name":          u.get("name", ""),
        "xp":            u.get("xp", 0),
        "streak":        u.get("streak", 0),
        "badges":        u.get("badges", []),
        "avatar":        u.get("avatar", None),
        "specialBadges": u.get("specialBadges", []),
    } for u in top])


# ══════════════════════════════════════════════════════════════════════════════
# AI
# ══════════════════════════════════════════════════════════════════════════════

AI_WORD_LIMIT = 200


@app.route("/api/ai", methods=["POST"])
@signed_in
def ai():
    user_id = current_user_id()
    if is_rate_limited(f"ai:{user_id}", 10, 60):
        return jsonify({"msg": "Too many requests. Please try again later."}), 429
    try:
        data       = request.json or {}
        user_input = data.get("prompt")
        style      = data.get("style", "detailed").lower().strip()
        if not user_input:
            return jsonify({"response": "No prompt provided"}), 400

        style_hint = {
            "concise": "Give only the essential points.",
            "bullet points": "Use short plain-text bullets.",
        }.get(style, "Use the format requested and explain the most important details.")
        prompt = (
            "You are ZuxterX's academic study assistant. Answer directly in plain text. "
            "The entire answer, including headings, lists and examples, must fit within "
            f"{AI_WORD_LIMIT} words, even if the user asks for more. Use fewer words whenever possible. "
            "Plan a complete answer before writing. Aim for 120–160 words when space is tight. "
            "Cover every essential part briefly, combine related points, and finish the final thought. "
            "For study plans, group days if needed. For practice questions, match the requested "
            "difficulty and identify simulated past-paper questions as practice. For summaries, "
            "prioritize the central ideas. Omit introductions and repeated conclusions. " + style_hint
        )

        key = os.getenv("GROQ_API_KEY", "").strip()
        if not key:
            return jsonify(msg="Groq API key is not configured."), 503
        for attempt in range(2):
            instruction = prompt
            if attempt:
                instruction += (" The previous attempt exceeded the budget or ended early. "
                                "Answer the original request afresh in at most 140 words. "
                                "Keep the essential result and omit optional detail.")
            response = requests_lib.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {key}"},
                json={"model": "openai/gpt-oss-120b", "messages": [
                    {"role": "system", "content": instruction}, {"role": "user", "content": user_input}]},
                timeout=(5, 90),
            )
            if response.status_code == 429:
                return jsonify(msg="Groq rate limit reached. Please try again later."), 429
            response.raise_for_status()
            choice = response.json()["choices"][0]
            output = choice["message"]["content"]
            if choice.get("finish_reason") == "stop" and isinstance(output, str) and 0 < len(output.split()) <= AI_WORD_LIMIT:
                return jsonify(response=output.strip())
        return jsonify(msg="Could not finish the answer within 200 words. Please retry."), 502
    except requests_lib.Timeout:
        return jsonify(msg="Groq took too long to respond. Please retry."), 504
    except (requests_lib.RequestException, ValueError, KeyError, IndexError, TypeError):
        return jsonify(msg="Groq could not generate an answer. Please retry."), 502


# ══════════════════════════════════════════════════════════════════════════════
# ZUXTER CONNECT
# ══════════════════════════════════════════════════════════════════════════════

@app.route("/connect/posts", methods=["GET"])
@signed_in
def get_posts():
    all_posts = list(posts.rows(order="data->>'createdAt' desc", limit=50))
    return jsonify([serialize_post(p) for p in all_posts])


@app.route("/connect/post", methods=["POST"])
@signed_in
def create_post():
    user_id = current_user_id()
    data    = request.json or {}
    text    = data.get("text", "").strip()
    image   = data.get("image", None)

    if not text and not image:
        return jsonify({"msg": "Post must have text or image"}), 400
    if image and len(image) > 3 * 1024 * 1024:
        return jsonify({"msg": "Image too large (max 2MB)"}), 400

    u = users.first('id = %s', (user_id,))
    if not u:
        return jsonify({"msg": "User not found"}), 404

    post_doc = {
        "authorId":     user_id,
        "authorName":   u.get("name", ""),
        "authorEmail":  u.get("email", ""),
        "authorAvatar": u.get("avatar", None),
        "text":         text,
        "image":        image,
        "likes":        [],
        "comments":     [],
        "createdAt":    datetime.utcnow(),
    }
    posts.insert(post_doc)
    return jsonify({"msg": "Posted"})


@app.route("/connect/post/<post_id>/like", methods=["POST"])
@signed_in
def toggle_like(post_id):
    user_id = current_user_id()
    try:
        p = posts.first('id = %s', (post_id,))
    except Exception:
        return jsonify({"msg": "Invalid post ID"}), 400
    if not p:
        return jsonify({"msg": "Post not found"}), 404

    likes = p.get("likes", [])
    if user_id in likes:
        posts.update('id = %s', (post_id,), remove={'likes': user_id})
    else:
        posts.update('id = %s', (post_id,), unique={'likes': user_id})
        u = users.first('id = %s', (user_id,))
        if u and p.get("authorId") != user_id:
            push_notif(p["authorId"], "like", u, p.get("text","")[:40], post_id)
    return jsonify({"msg": "ok"})


@app.route("/connect/post/<post_id>/comment", methods=["POST"])
@signed_in
def add_comment(post_id):
    user_id = current_user_id()
    data    = request.json or {}
    text    = data.get("text", "").strip()
    if not text:
        return jsonify({"msg": "Comment cannot be empty"}), 400

    u = users.first('id = %s', (user_id,))
    comment = {
        "authorId":     user_id,
        "authorName":   u.get("name", ""),
        "authorAvatar": u.get("avatar", None),
        "text":         text,
        "createdAt":    datetime.utcnow().isoformat() + "Z",
    }
    try:
        p = posts.first('id = %s', (post_id,))
        posts.update('id = %s', (post_id,), append={'comments': comment})
        if p and p.get("authorId") != user_id:
            push_notif(p["authorId"], "comment", u, text[:60], post_id)
        # Refetch updated post to return fresh comments list
        p = posts.first('id = %s', (post_id,))
    except Exception:
        return jsonify({"msg": "Invalid post ID"}), 400
    return jsonify({"msg": "Commented", "comments": p.get("comments", []) if p else []})


@app.route("/connect/follow/<target_id>", methods=["POST"])
@signed_in
def toggle_follow(target_id):
    user_id = current_user_id()
    if user_id == target_id:
        return jsonify({"msg": "Cannot follow yourself"}), 400

    u      = users.first('id = %s', (user_id,))
    target = users.first('id = %s', (target_id,))
    if not u or not target:
        return jsonify({"msg": "User not found"}), 404

    following = u.get("following", [])
    if target_id in following:
        # Unfollow
        users.update('id = %s', (user_id,), remove={'following': target_id})
        users.update('id = %s', (target_id,), remove={'followers': user_id})
    else:
        # Follow — push notification
        users.update('id = %s', (user_id,), unique={'following': target_id})
        users.update('id = %s', (target_id,), unique={'followers': user_id})
        push_notif(target_id, "follow", u)

    u = users.first('id = %s', (user_id,))
    # Purge any ghost IDs accumulated
    purge_ghost_ids(user_id)
    u = users.first('id = %s', (user_id,))
    return jsonify({"following": u.get("following", []), "followers": u.get("followers", [])})


@app.route("/connect/user/<user_id>", methods=["GET"])
@signed_in
def get_user_profile(user_id):
    try:
        u = users.first('id = %s', (user_id,))
    except Exception:
        return jsonify({"msg": "Invalid ID"}), 400
    if not u:
        return jsonify({"msg": "User not found"}), 404
    return jsonify(serialize_public_user(u))


@app.route("/connect/user/<user_id>/posts", methods=["GET"])
@signed_in
def get_user_posts(user_id):
    user_posts = list(posts.rows("data->>'authorId' = %s", (user_id,), order="data->>'createdAt' desc"))
    return jsonify([serialize_post(p) for p in user_posts])


@app.route("/connect/search", methods=["GET"])
@signed_in
def search_users():
    q = request.args.get("q", "").strip()
    if not q:
        return jsonify([])
    # case-insensitive search by name
    results = users.rows("strpos(lower(data->>'name'), lower(%s)) > 0 and data->'banned' is distinct from 'true'::jsonb", (q,), limit=20)
    return jsonify([serialize_user(u) for u in results])


@app.route("/connect/post/<post_id>", methods=["PUT"])
@signed_in
def edit_post(post_id):
    user_id = current_user_id()
    data = request.json or {}
    text = data.get("text", "").strip()
    if not text:
        return jsonify({"msg": "Text cannot be empty"}), 400
    try:
        p = posts.first('id = %s', (post_id,))
    except Exception:
        return jsonify({"msg": "Invalid post ID"}), 400
    if not p:
        return jsonify({"msg": "Post not found"}), 404
    if p.get("authorId") != user_id:
        return jsonify({"msg": "Not authorized"}), 403
    posts.update('id = %s', (post_id,), fields={'text': text})
    return jsonify({"msg": "Post updated"})


@app.route("/connect/post/<post_id>", methods=["DELETE"])
@signed_in
def delete_own_post(post_id):
    user_id = current_user_id()
    try:
        p = posts.first('id = %s', (post_id,))
    except Exception:
        return jsonify({"msg": "Invalid post ID"}), 400
    if not p:
        return jsonify({"msg": "Post not found"}), 404
    if p.get("authorId") != user_id:
        return jsonify({"msg": "Not authorized"}), 403
    posts.delete('id = %s', (post_id,))
    return jsonify({"msg": "Post deleted"})


# ══════════════════════════════════════════════════════════════════════════════
# SUPPORT TICKETS
# ══════════════════════════════════════════════════════════════════════════════

@app.route("/support/ticket", methods=["POST"])
@signed_in
def submit_ticket():
    user_id = current_user_id()
    data    = request.json or {}
    subject  = data.get("subject", "").strip()
    message  = data.get("message", "").strip()
    category = data.get("category", "other")

    if not subject or not message:
        return jsonify({"msg": "Subject and message are required"}), 400

    u = users.first('id = %s', (user_id,))
    ticket_doc = {
        "userId":     user_id,
        "userName":   u.get("name", ""),
        "userEmail":  u.get("email", ""),
        "subject":    subject,
        "message":    message,
        "category":   category,
        "status":     "open",
        "adminReply": "",
        "createdAt":  datetime.utcnow(),
    }
    tickets.insert(ticket_doc)
    return jsonify({"msg": "Ticket submitted successfully"})


@app.route("/support/my-tickets", methods=["GET"])
@signed_in
def my_tickets():
    user_id = current_user_id()
    my = list(tickets.rows("data->>'userId' = %s", (user_id,), order="data->>'createdAt' desc"))
    return jsonify([serialize_ticket(t) for t in my])


# Guest (pre-auth) support ticket — no JWT required
@app.route("/support/guest-ticket", methods=["POST"])
def submit_guest_ticket():
    data    = request.json or {}
    name    = data.get("name", "").strip()
    email   = data.get("email", "").strip().lower()
    subject = data.get("subject", "").strip()
    message = data.get("message", "").strip()

    if not name or not subject or not message:
        return jsonify({"msg": "Name, subject, and message are required"}), 400

    ticket_doc = {
        "userId":     None,
        "userName":   name,
        "userEmail":  email or "(no email provided)",
        "subject":    subject,
        "message":    message,
        "category":   "auth_issue",
        "status":     "open",
        "adminReply": "",
        "source":     "guest",   # marks as unauthorized / pre-login ticket
        "createdAt":  datetime.utcnow(),
    }
    tickets.insert(ticket_doc)
    return jsonify({"msg": "Your support request has been sent. We'll look into it soon!"})


# ══════════════════════════════════════════════════════════════════════════════
# ADMIN ROUTES
# ══════════════════════════════════════════════════════════════════════════════

@app.post("/admin/login")
def admin_login():
    if is_rate_limited(("admin-login", request.remote_addr), 10, 300):
        return jsonify(msg="Too many attempts. Try again in five minutes."), 429
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not isinstance(data.get("email"), str):
        return jsonify(msg="Invalid admin email or password"), 401
    email = data["email"].strip().lower()
    token = start_admin_session(email, data.get("password"))
    return jsonify(email=email, token=token), 200, {"Cache-Control": "no-store"}


@app.delete("/admin/session")
@require_admin_auth
def end_admin_session():
    connection().execute("delete from zuxterx.admin_sessions where token_hash = %s", (g.admin_hash,))
    return "", 204


@app.get("/admin/session")
@require_admin_auth
def admin_session(admin_email):
    return jsonify(email=admin_email)


@app.route("/admin/users", methods=["GET"])
@require_admin_auth
def admin_get_users():
    all_u = list(users.rows())
    return jsonify([serialize_user(u) for u in all_u])


@app.route("/admin/online-users", methods=["GET"])
@require_admin_auth
def admin_online_users():
    # Users active in last 5 minutes
    cutoff = (datetime.utcnow() - timedelta(minutes=5)).isoformat()
    online = list(users.rows("data->>'lastSeen' >= %s and data->>'banned' is distinct from %s", (cutoff, 'true')))
    return jsonify([{
        "id":    str(u["_id"]),
        "name":  u.get("name", ""),
        "email": u.get("email", ""),
        "xp":    u.get("xp", 0),
        "avatar": u.get("avatar", None),
        "lastSeen": u.get("lastSeen", ""),
    } for u in online])


@app.route("/admin/tickets", methods=["GET"])
@require_admin_auth
def admin_get_tickets():
    all_tickets = list(tickets.rows("data->>'source' is distinct from %s", ('guest',), order="data->>'createdAt' desc"))
    return jsonify([serialize_ticket(t) for t in all_tickets])


@app.route("/admin/guest-tickets", methods=["GET"])
@require_admin_auth
def admin_get_guest_tickets():
    guest_tickets = list(tickets.rows("data->>'source' = %s", ('guest',), order="data->>'createdAt' desc"))
    return jsonify([serialize_ticket(t) for t in guest_tickets])


# ══════════════════════════════════════════════════════════════════════════════
# USER DELETION & BAN SYSTEM
# ══════════════════════════════════════════════════════════════════════════════

def cascade_delete_user(user_id: str):
    """Permanently delete a user and ALL associated data.
    Ensures complete referential integrity — no orphan records.
    Order: purge interactions → purge content → purge social → purge comms → delete user.
    """

    # 1. Remove user's likes from all posts
    posts.update("data->'likes' ? %s", (user_id,), remove={'likes': user_id})

    # 2. Remove comments authored by the user from all posts
    posts.update("data->'comments' @> jsonb_build_array(jsonb_build_object('authorId', %s::text))", (user_id,), remove={'comments': {'authorId': user_id}})

    # 3. Delete all posts authored by the user
    posts.delete("data->>'authorId' = %s", (user_id,))

    # 4. Remove user from other users' followers/following lists
    users.update("data->'followers' ? %s", (user_id,), remove={'followers': user_id})
    users.update("data->'following' ? %s", (user_id,), remove={'following': user_id})

    # 5. Delete all messages sent by or to this user
    messages_col.delete("((data->>'fromId' = %s) or (data->>'toId' = %s))", (user_id, user_id))

    # 6. Delete all notifications for/from this user
    notifications_col.delete("((data->>'userId' = %s) or (data->>'fromId' = %s))", (user_id, user_id))

    # 7. Delete support tickets filed by the user
    tickets.delete("data->>'userId' = %s", (user_id,))

    # 8. Clean up achievement baselines referencing this user
    # (baselines are stored per-user, so they go with the user doc)

    # 9. Delete the user document — LAST to avoid orphan window
    connection().execute("select zuxterx.delete_account(%s)", (user_id,))


def ban_user(user_id: str, duration_seconds: int):
    """Temporarily ban a user. Data is preserved; access is blocked until expiry."""
    expires_at = datetime.utcnow() + timedelta(seconds=duration_seconds)
    users.update('id = %s', (user_id,), fields={'banned': True, 'banExpires': expires_at})


def unban_user(user_id: str):
    """Immediately lift a ban on a user."""
    users.update('id = %s', (user_id,), fields={'banned': False, 'banExpires': None})


def purge_orphan_data():
    """One-shot cleanup: remove all likes, comments, followers/following
    referencing user IDs that no longer exist in the database.
    Returns a summary dict of what was cleaned."""
    # Build set of all valid user IDs (as strings)
    valid_ids = {str(u["_id"]) for u in users.rows()}
    stats = {"ghost_likes": 0, "ghost_comments": 0, "ghost_followers": 0, "ghost_following": 0}

    # ── Clean posts: likes & comments from deleted users ─────────────────
    all_posts = list(posts.rows())
    for p in all_posts:
        pid = p["_id"]
        # Ghost likes
        old_likes = p.get("likes", [])
        clean_likes = [uid for uid in old_likes if uid in valid_ids]
        removed_likes = len(old_likes) - len(clean_likes)
        # Ghost comments
        old_comments = p.get("comments", [])
        clean_comments = [c for c in old_comments if c.get("authorId") in valid_ids]
        removed_comments = len(old_comments) - len(clean_comments)

        if removed_likes > 0 or removed_comments > 0:
            update = {}
            if removed_likes > 0:
                update["likes"] = clean_likes
                stats["ghost_likes"] += removed_likes
            if removed_comments > 0:
                update["comments"] = clean_comments
                stats["ghost_comments"] += removed_comments
            posts.update('id = %s', (pid,), fields=update)

    # ── Clean users: followers/following referencing deleted users ────────
    all_users = list(users.rows())
    for u in all_users:
        uid = u["_id"]
        old_f  = u.get("followers", [])
        old_fg = u.get("following", [])
        clean_f  = [x for x in old_f if x in valid_ids]
        clean_fg = [x for x in old_fg if x in valid_ids]
        removed_f  = len(old_f)  - len(clean_f)
        removed_fg = len(old_fg) - len(clean_fg)
        if removed_f > 0 or removed_fg > 0:
            update = {}
            if removed_f > 0:
                update["followers"] = clean_f
                stats["ghost_followers"] += removed_f
            if removed_fg > 0:
                update["following"] = clean_fg
                stats["ghost_following"] += removed_fg
            users.update('id = %s', (uid,), fields=update)

    # ── Clean messages & notifications referencing deleted users ──────────
    ghost_user_ids = set()
    # Collect unique sender/receiver IDs from messages
    for m in messages_col.rows():
        if m.get("fromId") not in valid_ids:
            ghost_user_ids.add(m["fromId"])
        if m.get("toId") not in valid_ids:
            ghost_user_ids.add(m["toId"])
    # Delete messages where both sides are ghost (or either side is ghost)
    for gid in ghost_user_ids:
        messages_col.delete("((data->>'fromId' = %s) or (data->>'toId' = %s))", (gid, gid))
        notifications_col.delete("((data->>'userId' = %s) or (data->>'fromId' = %s))", (gid, gid))

    stats["ghost_messages_users"] = len(ghost_user_ids)
    return stats


# ── Admin: Purge all orphan data from deleted users ─────────────────────────
@app.route("/admin/purge-orphans", methods=["POST"])
def admin_purge_orphans():
    _, ok = require_admin()
    if not ok: return jsonify({"msg": "Unauthorized"}), 403
    stats = purge_orphan_data()
    return jsonify({"msg": "Orphan data purged", "stats": stats})


# ── User: Self-delete account ───────────────────────────────────────────────
@app.route("/user/delete", methods=["DELETE"])
@signed_in
def user_self_delete():
    user_id = current_user_id()
    if not users.first('id = %s', (user_id,)):
        return jsonify({"msg": "User not found"}), 404
    cascade_delete_user(user_id)
    return jsonify({"msg": "Your account and all data have been permanently deleted"})


@app.route("/admin/ticket/<ticket_id>/reply", methods=["POST"])
def admin_reply_ticket(ticket_id):
    admin_email, ok = require_admin()
    if not ok: return jsonify({"msg": "Unauthorized"}), 403
    data   = request.json or {}
    reply  = data.get("reply", "").strip()
    status = data.get("status", "resolved")
    if not reply:
        return jsonify({"msg": "Reply cannot be empty"}), 400
    try:
        ticket = tickets.first('id = %s', (ticket_id,))
        if not ticket:
            return jsonify({"msg": "Ticket not found"}), 404
        tickets.update('id = %s', (ticket_id,), fields={'adminReply': reply, 'status': status})
    except Exception:
        return jsonify({"msg": "Invalid ticket ID"}), 400

    # ── Send email to user if they provided an email ────────────────────────
    user_email   = ticket.get("userEmail", "")
    user_name    = ticket.get("userName", "User")
    subject      = ticket.get("subject", "Your Support Request")
    # Always use the Brevo-verified sender. Admin identity shown in the body.
    VERIFIED_SENDER = BREVO_SENDER_EMAIL
    replied_by   = admin_email or VERIFIED_SENDER

    if user_email and "@" in user_email and BREVO_API_KEY:
        try:
            html_body = f"""
            <div style="font-family:Arial,sans-serif;max-width:520px;margin:auto;
                        background:#0a0c10;color:#e8ecf0;border-radius:16px;
                        padding:36px 32px;border:1px solid #1f2530;">
              <h2 style="color:#00e5a0;font-size:24px;margin-bottom:4px;">ZuxterX Support</h2>
              <p style="color:#6b7585;font-size:13px;margin-bottom:24px;">Response to your support request</p>

              <p style="font-size:15px;">Hi <strong>{html_escape(user_name)}</strong>,</p>
              <p style="font-size:14px;color:#aab0bc;margin-top:8px;">
                We have reviewed your support request: <strong>"{html_escape(subject)}"</strong>
              </p>

              <div style="background:#111820;border:1px solid #1f2530;border-radius:12px;
                          padding:18px 20px;margin:24px 0;font-size:14px;line-height:1.75;">
                {html_escape(reply)}
              </div>

              <hr style="border:none;border-top:1px solid #1f2530;margin:28px 0;">
              <p style="font-size:12px;color:#6b7585;text-align:center;">Replied by: {replied_by}</p>
              <p style="font-size:12px;color:#6b7585;text-align:center;"><strong>Do not reply to this email.</strong></p>
              <p style="font-size:11px;color:#6b7585;text-align:center;margin-top:6px;">&copy; ZuxterX &middot; AI Study Platform</p>
            </div>"""

            brevo_res = requests_lib.post(
                "https://api.brevo.com/v3/smtp/email",
                headers={"api-key": BREVO_API_KEY, "Content-Type": "application/json"},
                json={
                    "sender":      {"name": "ZuxterX Support", "email": VERIFIED_SENDER},
                    "to":          [{"email": user_email, "name": user_name}],
                    "subject":     f"Re: {subject} \u2014 ZuxterX Support",
                    "htmlContent": html_body,
                }
            )
            if brevo_res.status_code >= 400:
                print(f"[BREVO ERROR] status={brevo_res.status_code} body={brevo_res.text}")
            else:
                print(f"[EMAIL OK] Reply sent to {user_email}")
        except Exception as e:
            print(f"[EMAIL ERROR] Could not send reply email: {e}")

    return jsonify({"msg": "Reply sent"})


@app.route("/admin/ticket/<ticket_id>", methods=["DELETE"])
def admin_delete_ticket(ticket_id):
    _, ok = require_admin()
    if not ok: return jsonify({"msg": "Unauthorized"}), 403
    try:
        r = tickets.delete('id = %s', (ticket_id,))
    except Exception:
        return jsonify({"msg": "Invalid ID"}), 400
    if r == 0:
        return jsonify({"msg": "Ticket not found"}), 404
    return jsonify({"msg": "Ticket deleted"})


# ═══════════════════════════════════════════════════════════════════════════════
# CUSTOM ACHIEVEMENTS
# ═══════════════════════════════════════════════════════════════════════════════

def serialize_achievement(a):
    expires_at = ""
    duration   = int(a.get("durationDays", 0))
    created_dt = a.get("createdAt")
    if duration > 0 and isinstance(created_dt, datetime):
        from datetime import timedelta
        expires_at = (created_dt + timedelta(days=duration)).isoformat() + "Z"
    return {
        "id":           str(a["_id"]),
        "label":        a.get("label", ""),
        "desc":         a.get("desc", ""),
        "icon":         a.get("icon", "🏆"),
        "image":        a.get("image", ""),
        "goals":        a.get("goals", {}),
        "type":         a.get("type", "normal"),
        "priority":     int(a.get("priority", 0)),   # higher = more important
        "durationDays": duration,
        "expiresAt":    expires_at,
        "createdAt":    created_dt.isoformat() + "Z" if isinstance(created_dt, datetime) else a.get("createdAt", ""),
    }

# Public – list active, non-expired achievements
@app.route("/achievements", methods=["GET"])
def get_custom_achievements():
    now   = datetime.utcnow()
    items = list(custom_achievements.rows(order="data->>'createdAt' desc"))
    # Filter out expired items
    active = []
    for a in items:
        dur = int(a.get("durationDays", 0))
        if dur > 0:
            from datetime import timedelta
            exp = a.get("createdAt") + timedelta(days=dur) if isinstance(a.get("createdAt"), datetime) else None
            if exp and now > exp:
                continue
        active.append(a)
    return jsonify([serialize_achievement(a) for a in active])

# Admin – list all
@app.route("/admin/achievements", methods=["GET"])
def admin_list_achievements():
    _, ok = require_admin()
    if not ok: return jsonify({"msg": "Unauthorized"}), 403
    items = list(custom_achievements.rows(order="data->>'createdAt' desc"))
    return jsonify([serialize_achievement(a) for a in items])

# Admin – create new achievement with optional goals, type, duration, and priority
@app.route("/admin/achievements", methods=["POST"])
def admin_create_achievement():
    _, ok = require_admin()
    if not ok: return jsonify({"msg": "Unauthorized"}), 403
    data         = request.json or {}
    label        = data.get("label", "").strip()
    desc         = data.get("desc", "").strip()
    icon         = data.get("icon", "🏆").strip() or "🏆"
    image        = data.get("image", "")
    ach_type     = data.get("type", "normal")   # "normal" | "special"
    duration_days = int(data.get("durationDays", 0) or 0)
    priority     = int(data.get("priority", 0) or 0)  # higher = shown first in profile card
    # Goals: only store non-zero values
    raw_goals = data.get("goals", {})
    goals = {k: int(v) for k, v in raw_goals.items() if str(v).strip().isdigit() and int(v) > 0}
    if not label:
        return jsonify({"msg": "Achievement name is required"}), 400
    result = custom_achievements.insert({
        "label":        label,
        "desc":         desc,
        "icon":         icon,
        "image":        image,
        "goals":        goals,
        "type":         ach_type,
        "priority":     priority,
        "durationDays": duration_days,
        "createdAt":    datetime.utcnow(),
    })
    return jsonify({"msg": "Achievement created", "id": str(result)}), 201

# Admin – delete (does NOT remove from users who already earned it)
@app.route("/admin/achievements/<ach_id>", methods=["DELETE"])
def admin_delete_achievement(ach_id):
    _, ok = require_admin()
    if not ok: return jsonify({"msg": "Unauthorized"}), 403
    try:
        custom_achievements.delete('id = %s', (ach_id,))
        # NOTE: intentionally does NOT touch users.customBadges – earned snapshots persist
    except Exception:
        return jsonify({"msg": "Invalid ID"}), 400
    return jsonify({"msg": "Achievement deleted"})


# User – check eligibility for all active achievements + auto-award
@app.route("/achievements/check", methods=["POST"])
@signed_in
def check_achievements():
    user_id = current_user_id()
    user = users.first('id = %s', (user_id,))
    if not user:
        return jsonify({"msg": "User not found"}), 404

    active_achs   = list(custom_achievements.rows())
    earned_ids    = {b["id"] for b in user.get("customBadges", [])}
    # baselines: { ach_id: { xp, streak, plans, qSets, summaries, followers } }
    baselines     = user.get("achievementBaselines", {})
    newly_awarded = []
    baseline_updates = {}  # ach_id -> snapshot to save

    # Current raw stats
    cur = {
        "xp":        user.get("xp", 0),
        "streak":    user.get("streak", 0),
        "plans":     user.get("plans", 0),
        "qSets":     user.get("qSets", 0),
        "summaries": user.get("summaries", 0),
        "followers": len(user.get("followers", [])),
    }

    from datetime import timedelta
    now = datetime.utcnow()

    for ach in active_achs:
        ach_id = str(ach["_id"])
        if ach_id in earned_ids:
            continue  # already earned – skip

        # ── Skip expired achievements ──
        dur = int(ach.get("durationDays", 0))
        if dur > 0 and isinstance(ach.get("createdAt"), datetime):
            exp = ach["createdAt"] + timedelta(days=dur)
            if now > exp:
                continue  # expired – cannot earn anymore

        goals = ach.get("goals", {})
        if not goals:
            continue  # no goals = manual award only

        # ── Capture baseline if this is the first time the user sees this achievement ──
        if ach_id not in baselines:
            baseline_updates[ach_id] = dict(cur)   # snapshot right now
            baselines[ach_id] = dict(cur)           # use in this request too

        base = baselines[ach_id]

        # ── Delta progress (only counts activity AFTER achievement was created) ──
        delta = {k: max(0, cur[k] - base.get(k, 0)) for k in cur}

        # ── Check all goals against delta ──
        qualifies = True
        if goals.get("xp",        0) > 0 and delta["xp"]        < goals["xp"]:        qualifies = False
        if goals.get("streak",    0) > 0 and delta["streak"]    < goals["streak"]:    qualifies = False
        if goals.get("plans",     0) > 0 and delta["plans"]     < goals["plans"]:     qualifies = False
        if goals.get("qSets",     0) > 0 and delta["qSets"]     < goals["qSets"]:     qualifies = False
        if goals.get("summaries", 0) > 0 and delta["summaries"] < goals["summaries"]: qualifies = False
        if goals.get("followers", 0) > 0 and delta["followers"] < goals["followers"]: qualifies = False

        if qualifies:
            snapshot = {
                "id":       ach_id,
                "label":    ach.get("label", ""),
                "desc":     ach.get("desc", ""),
                "icon":     ach.get("icon", "🏆"),
                "image":    ach.get("image", ""),
                "type":     ach.get("type", "normal"),
                "priority": int(ach.get("priority", 0)),
                "earnedAt": datetime.utcnow().isoformat() + "Z",
            }
            push_fields = {"customBadges": snapshot}
            if ach.get("type") == "special":
                push_fields["specialBadges"] = snapshot
            users.update("id = %s and not coalesce(data->'customBadges' @> jsonb_build_array(jsonb_build_object('id', %s::text)),false)", (user_id, ach_id), append=push_fields)
            newly_awarded.append(snapshot)
            earned_ids.add(ach_id)

    # ── Persist any new baselines in one DB write ──
    if baseline_updates:
        set_fields = {f"achievementBaselines.{k}": v for k, v in baseline_updates.items()}
        users.update('id = %s', (user_id,), fields=set_fields)

    # ── Re-fetch to get definitive state ──
    user = users.first('id = %s', (user_id,))
    earned_ids = {b["id"] for b in user.get("customBadges", [])}
    baselines  = user.get("achievementBaselines", {})

    # ── Build active list with earned flag + per-achievement delta progress ──
    result_active = []
    for ach in active_achs:
        # ── Skip expired achievements for the active list ──
        dur = int(ach.get("durationDays", 0))
        if dur > 0 and isinstance(ach.get("createdAt"), datetime):
            exp = ach["createdAt"] + timedelta(days=dur)
            if now > exp:
                continue  # expired – don't send to frontend

        ach_id   = str(ach["_id"])
        base     = baselines.get(ach_id, {k: cur[k] for k in cur})  # fallback = cur (earned already)
        delta    = {k: max(0, cur[k] - base.get(k, 0)) for k in cur}
        serialized          = serialize_achievement(ach)
        serialized["earned"]  = ach_id in earned_ids
        serialized["progress"] = delta   # what the user has earned AFTER this achievement started
        result_active.append(serialized)

    return jsonify({
        "active":        result_active,
        "customBadges":  user.get("customBadges", []),
        "newly_awarded": newly_awarded,
        "stats":         cur,            # raw stats (for display only)
    })


@app.route("/admin/connect-post/<post_id>/comment/<int:comment_idx>", methods=["DELETE"])
def admin_delete_comment(post_id, comment_idx):
    _, ok = require_admin()
    if not ok: return jsonify({"msg": "Unauthorized"}), 403
    try:
        p = posts.first('id = %s', (post_id,))
    except Exception:
        return jsonify({"msg": "Invalid post ID"}), 400
    if not p:
        return jsonify({"msg": "Post not found"}), 404
    comments = p.get("comments", [])
    if comment_idx < 0 or comment_idx >= len(comments):
        return jsonify({"msg": "Comment index out of range"}), 400
    comments.pop(comment_idx)
    posts.update('id = %s', (post_id,), fields={'comments': comments})
    return jsonify({"msg": "Comment deleted"})


@app.route("/admin/ticket/<ticket_id>/status", methods=["POST"])
def admin_update_ticket_status(ticket_id):
    _, ok = require_admin()
    if not ok: return jsonify({"msg": "Unauthorized"}), 403
    data   = request.json or {}
    status = data.get("status", "open")
    try:
        tickets.update('id = %s', (ticket_id,), fields={'status': status})
    except Exception:
        return jsonify({"msg": "Invalid ticket ID"}), 400
    return jsonify({"msg": f"Status updated to {status}"})


@app.route("/admin/connect-posts", methods=["GET"])
def admin_get_posts():
    _, ok = require_admin()
    if not ok: return jsonify({"msg": "Unauthorized"}), 403
    all_posts = list(posts.rows(order="data->>'createdAt' desc"))
    return jsonify([serialize_post(p) for p in all_posts])


@app.route("/admin/connect-post/<post_id>", methods=["DELETE"])
def admin_delete_post(post_id):
    _, ok = require_admin()
    if not ok: return jsonify({"msg": "Unauthorized"}), 403
    try:
        r = posts.delete('id = %s', (post_id,))
    except Exception:
        return jsonify({"msg": "Invalid ID"}), 400
    if r == 0:
        return jsonify({"msg": "Post not found"}), 404
    return jsonify({"msg": "Post deleted"})


@app.route("/admin/user/<user_id>/update", methods=["POST"])
def admin_update_user(user_id):
    _, ok = require_admin()
    if not ok: return jsonify({"msg": "Unauthorized"}), 403
    data   = request.json or {}
    fields = {}
    if "name"   in data: fields["name"]   = str(data["name"]).strip()
    if "email" in data and data["email"].strip().lower() != (users.first("id = %s", (user_id,)) or {}).get("email"):
        return jsonify(msg="Account email changes require Supabase Auth verification."), 400
    if "xp"     in data: fields["xp"]     = max(0, int(data["xp"]))
    if "streak" in data: fields["streak"] = max(0, int(data["streak"]))
    if "banned" in data: fields["banned"] = bool(data["banned"])
    if "badges" in data: fields["badges"] = list(data["badges"])
    if "roles"  in data: fields["roles"]  = list(data["roles"])
    if not fields: return jsonify({"msg": "Nothing to update"}), 400
    try:
        users.update('id = %s', (user_id,), fields=fields)
    except Exception:
        return jsonify({"msg": "Invalid user ID"}), 400
    u = users.first('id = %s', (user_id,))
    return jsonify({"msg": "Updated", "user": serialize_user(u)})


@app.route("/admin/user/<user_id>/reset-streak", methods=["POST"])
def admin_reset_streak(user_id):
    _, ok = require_admin()
    if not ok: return jsonify({"msg": "Unauthorized"}), 403
    try:
        users.update('id = %s', (user_id,), fields={'streak': 0, 'maxStreak': 0, 'lastActive': ''})
    except Exception:
        return jsonify({"msg": "Invalid ID"}), 400
    return jsonify({"msg": "Streak reset"})


@app.route("/admin/user/<user_id>/reset-xp", methods=["POST"])
def admin_reset_xp(user_id):
    _, ok = require_admin()
    if not ok: return jsonify({"msg": "Unauthorized"}), 403
    try:
        users.update('id = %s', (user_id,), fields={'xp': 0})
    except Exception:
        return jsonify({"msg": "Invalid ID"}), 400
    return jsonify({"msg": "XP reset"})


@app.route("/admin/user/<user_id>/reset-all", methods=["POST"])
def admin_reset_all(user_id):
    _, ok = require_admin()
    if not ok: return jsonify({"msg": "Unauthorized"}), 403
    try:
        users.update('id = %s', (user_id,), fields={'xp': 0, 'streak': 0, 'maxStreak': 0, 'lastActive': '', 'plans': 0, 'qSets': 0, 'summaries': 0, 'badges': [], 'featuresUsed': []})
    except Exception:
        return jsonify({"msg": "Invalid ID"}), 400
    return jsonify({"msg": "All stats reset"})


@app.route("/admin/user/<user_id>/give-badge", methods=["POST"])
def admin_give_badge(user_id):
    _, ok = require_admin()
    if not ok: return jsonify({"msg": "Unauthorized"}), 403
    data      = request.json or {}
    badge_id  = data.get("badge_id")
    valid_ids = ["first_plan", "streak3", "streak7", "ten_q", "explorer", "top3"]
    if badge_id not in valid_ids:
        return jsonify({"msg": f"Invalid badge. Valid: {valid_ids}"}), 400
    try:
        users.update('id = %s', (user_id,), unique={'badges': badge_id})
    except Exception:
        return jsonify({"msg": "Invalid ID"}), 400
    return jsonify({"msg": f"Badge '{badge_id}' given"})


@app.route("/admin/user/<user_id>/remove-badge", methods=["POST"])
def admin_remove_badge(user_id):
    _, ok = require_admin()
    if not ok: return jsonify({"msg": "Unauthorized"}), 403
    data     = request.json or {}
    badge_id = data.get("badge_id")
    try:
        users.update('id = %s', (user_id,), remove={'badges': badge_id})
    except Exception:
        return jsonify({"msg": "Invalid ID"}), 400
    return jsonify({"msg": f"Badge '{badge_id}' removed"})


# ── Admin: Ban / Unban a user (temporary, timed ban with auto-expiry) ────────
@app.route("/admin/user/<user_id>/ban", methods=["POST"])
def admin_ban_user(user_id):
    _, ok = require_admin()
    if not ok: return jsonify({"msg": "Unauthorized"}), 403
    data   = request.json or {}
    banned = bool(data.get("banned", True))
    try:
        u = users.first('id = %s', (user_id,))
    except Exception:
        return jsonify({"msg": "Invalid ID"}), 400
    if not u:
        return jsonify({"msg": "User not found"}), 404
    if banned:
        # Default 7-day ban; frontend can pass duration_seconds to override
        duration = int(data.get("duration_seconds", 604800))
        ban_user(user_id, duration)
        return jsonify({"msg": f"User banned for {duration // 3600}h"})
    else:
        unban_user(user_id)
        return jsonify({"msg": "User unbanned"})


# ── Admin: Permanently delete a user + all data ─────────────────────────────
@app.route("/admin/user/<user_id>/delete", methods=["DELETE"])
def admin_delete_user(user_id):
    _, ok = require_admin()
    if not ok: return jsonify({"msg": "Unauthorized"}), 403
    try:
        u = users.first('id = %s', (user_id,))
    except Exception:
        return jsonify({"msg": "Invalid ID"}), 400
    if not u:
        return jsonify({"msg": "User not found"}), 404
    cascade_delete_user(user_id)
    return jsonify({"msg": "User and all associated data deleted permanently"})


# ══════════════════════════════════════════════════════════════════════════════

@app.route("/")
def home():
    connection().execute("select id from zuxterx.profiles limit 1")
    return jsonify(status="online", database="connected", authentication="supabase")


def serialize_msg(m):
    return {
        "_id":        str(m["_id"]),
        "fromId":     m.get("fromId", ""),
        "toId":       m.get("toId", ""),
        "fromName":   m.get("fromName", ""),
        "fromAvatar": m.get("fromAvatar", None),
        "text":       m.get("text", ""),
        "type":       m.get("type", "text"),
        "postId":     m.get("postId", ""),
        "postPreview": m.get("postPreview", ""),
        "seen":       m.get("seen", False),
        "createdAt":  m.get("createdAt", "").isoformat() + "Z" if isinstance(m.get("createdAt"), datetime) else m.get("createdAt", ""),
    }

def serialize_notif(n):
    return {
        "_id":      str(n["_id"]),
        "userId":   n.get("userId", ""),
        "type":     n.get("type", ""),
        "fromName": n.get("fromName", ""),
        "fromId":   n.get("fromId", ""),
        "fromAvatar": n.get("fromAvatar", None),
        "postId":   n.get("postId", ""),
        "text":     n.get("text", ""),
        "seen":     n.get("seen", False),
        "createdAt": n.get("createdAt", "").isoformat() + "Z" if isinstance(n.get("createdAt"), datetime) else n.get("createdAt", ""),
    }

def push_notif(user_id, type_, from_user, extra="", post_id=""):
    notifications_col.insert({
        "userId":    user_id,
        "type":      type_,
        "fromId":    str(from_user["_id"]),
        "fromName":  from_user.get("name", ""),
        "fromAvatar": from_user.get("avatar", None),
        "text":      extra,
        "postId":    post_id,
        "seen":      False,
        "createdAt": datetime.utcnow(),
    })

# Send a message
@app.route("/msg/send", methods=["POST"])
@signed_in
def send_message():
    user_id = current_user_id()
    data    = request.json or {}
    to_id   = data.get("toId", "").strip()
    text    = data.get("text", "").strip()
    if not to_id or not text:
        return jsonify({"msg": "toId and text required"}), 400
    if len(text) > 2000:
        return jsonify({"msg": "Message too long (max 2000 chars)"}), 400
    u = users.first('id = %s', (user_id,))
    if not u:
        return jsonify({"msg": "User not found"}), 404
    try:
        target = users.first('id = %s', (to_id,))
    except Exception:
        return jsonify({"msg": "Invalid toId"}), 400
    if not target:
        return jsonify({"msg": "Recipient not found"}), 404

    # Privacy check
    privacy = target.get("messagePrivacy", "Everyone")
    if privacy == "No One":
        return jsonify({"msg": "This user is not accepting messages."}), 403
    if privacy == "Followers Only":
        if user_id not in target.get("followers", []):
            return jsonify({"msg": "This user is not accepting messages."}), 403

    msg_type = data.get("type", "text")
    msg_doc = {
        "fromId":     user_id,
        "toId":       to_id,
        "fromName":   u.get("name", ""),
        "fromAvatar": u.get("avatar", None),
        "text":       text,
        "type":       msg_type,
        "postId":     data.get("postId", ""),
        "postPreview": data.get("postPreview", ""),
        "seen":       False,
        "createdAt":  datetime.utcnow(),
    }
    messages_col.insert(msg_doc)
    # notification to recipient
    push_notif(to_id, "message", u, text[:60])
    return jsonify({"msg": "Sent"})

# Get conversation between two users
@app.route("/msg/conversation/<other_id>", methods=["GET"])
@signed_in
def get_conversation(other_id):
    user_id = current_user_id()
    try:
        msgs = list(messages_col.rows("((data->>'fromId' = %s and data->>'toId' = %s) or (data->>'fromId' = %s and data->>'toId' = %s)) and not coalesce(data->'deletedFor' ? %s,false)", (user_id, other_id, other_id, user_id, user_id), order="data->>'createdAt' asc", limit=100))
    except Exception:
        return jsonify([])
    # mark as seen
    messages_col.update("data->>'fromId' = %s and data->>'toId' = %s and data->>'seen' = %s", (other_id, user_id, 'false'), fields={'seen': True})
    return jsonify([serialize_msg(m) for m in msgs])


# DELETE a conversation from my side only (hide all messages in this thread)
@app.route("/msg/conversation/<other_id>", methods=["DELETE"])
@signed_in
def delete_conversation(other_id):
    user_id = current_user_id()
    messages_col.update("((data->>'fromId' = %s and data->>'toId' = %s) or (data->>'fromId' = %s and data->>'toId' = %s))", (user_id, other_id, other_id, user_id), unique={'deletedFor': user_id})
    return jsonify({"msg": "Chat deleted from your side"})


# DELETE a single message from my side only
@app.route("/msg/delete/<msg_id>", methods=["DELETE"])
@signed_in
def delete_message(msg_id):
    user_id = current_user_id()
    try:
        messages_col.update("id = %s and (data->>'fromId' = %s or data->>'toId' = %s)", (msg_id, user_id, user_id), unique={'deletedFor': user_id})
    except Exception:
        return jsonify({"msg": "Invalid ID"}), 400
    return jsonify({"msg": "Message deleted from your side"})


# UNSEND a message — removes it for EVERYONE (sender only)
@app.route("/msg/unsend/<msg_id>", methods=["DELETE"])
@signed_in
def unsend_message(msg_id):
    user_id = current_user_id()
    try:
        m = messages_col.first('id = %s', (msg_id,))
        if not m:
            return jsonify({"msg": "Message not found"}), 404
        if m.get("fromId") != user_id:
            return jsonify({"msg": "You can only unsend your own messages"}), 403
        messages_col.delete('id = %s', (msg_id,))
    except Exception:
        return jsonify({"msg": "Invalid ID"}), 400
    return jsonify({"msg": "Message unsent"})

# Get inbox — list of unique conversations
@app.route("/msg/inbox", methods=["GET"])
@signed_in
def get_inbox():
    user_id = current_user_id()
    latest = connection().execute("""
        select data from (
            select distinct on (peer) data,
                   case when data->>'fromId' = %s then data->>'toId' else data->>'fromId' end as peer
            from zuxterx.messages
            where (data->>'fromId' = %s or data->>'toId' = %s)
              and not coalesce(data->'deletedFor' ? %s, false)
            order by peer, data->>'createdAt' desc
        ) threads order by data->>'createdAt' desc limit 30
    """, (user_id, user_id, user_id, user_id))
    result = []
    for (lm,) in latest:
        other_id = lm["toId"] if lm["fromId"] == user_id else lm["fromId"]
        try:
            other = users.first('id = %s', (other_id,))
        except Exception:
            continue
        # If user was deleted, show as "Unavailable" instead of skipping
        is_deleted = other is None
        unread = 0 if is_deleted else messages_col.count("data->>'fromId' = %s and data->>'toId' = %s and data->>'seen' = %s and not coalesce(data->'deletedFor' ? %s,false)", (other_id, user_id, 'false', user_id))
        result.append({
            "otherId":     other_id,
            "otherName":   other.get("name", "") if not is_deleted else "Unavailable",
            "otherAvatar": other.get("avatar", None) if not is_deleted else None,
            "isDeleted":   is_deleted,
            "lastText":    lm.get("text", ""),
            "lastTime":    lm.get("createdAt", "").isoformat() + "Z" if isinstance(lm.get("createdAt"), datetime) else lm.get("createdAt", ""),
            "unread":      unread,
            "isMine":      lm["fromId"] == user_id,
        })
    return jsonify(result)


# Unread message count
@app.route("/msg/unread-count", methods=["GET"])
@signed_in
def unread_count():
    user_id = current_user_id()
    count = messages_col.count("data->>'toId' = %s and data->>'seen' = %s", (user_id, 'false'))
    return jsonify({"count": count})

# ══════════════════════════════════════════════════════════════════════════════
# NOTIFICATIONS
# ══════════════════════════════════════════════════════════════════════════════

@app.route("/notifications", methods=["GET"])
@signed_in
def get_notifications():
    user_id = current_user_id()
    notifs = list(notifications_col.rows("data->>'userId' = %s and data->>'type' is distinct from %s", (user_id, 'message'), order="data->>'createdAt' desc", limit=30))
    return jsonify([serialize_notif(n) for n in notifs])

@app.route("/notifications/mark-seen", methods=["POST"])
@signed_in
def mark_notifs_seen():
    user_id = current_user_id()
    notifications_col.update("data->>'userId' = %s and data->>'seen' = %s and data->>'type' is distinct from %s", (user_id, 'false', 'message'), fields={'seen': True})
    return jsonify({"ok": True})

@app.route("/notifications/unread-count", methods=["GET"])
@signed_in
def notif_unread_count():
    user_id = current_user_id()
    count = notifications_col.count("data->>'userId' = %s and data->>'seen' = %s and data->>'type' is distinct from %s", (user_id, 'false', 'message'))
    return jsonify({"count": count})

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)
