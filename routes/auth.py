"""Register, log in and log out. Every POST must send JSON (see ARCHITECTURE.md section 8)."""

import re
import time
from collections import defaultdict, deque

from flask import Blueprint, jsonify, redirect, render_template, request, session, url_for
from flask_login import UserMixin, current_user, login_required, login_user, logout_user
from werkzeug.security import check_password_hash, generate_password_hash

from core import storage
from db import repository

auth_bp = Blueprint("auth", __name__)

# Same rule as the users table, checked here first so a bad name gets a clear message.
USERNAME_PATTERN = re.compile(r"[A-Za-z0-9_]{3,30}")
MAX_EMAIL_LENGTH = 255  # The email column is VARCHAR(255).
MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_LENGTH = 128  # Stops someone making the server hash a huge text.

# Sliding-window rate limit for auth endpoints: max 10 attempts per 60 seconds per IP.
AUTH_RATE_LIMIT = 10
AUTH_RATE_WINDOW = 60.0
_auth_attempts = defaultdict(deque)

# Dummy hash checked when a username is missing, keeping response time constant.
_DUMMY_PASSWORD_HASH = generate_password_hash("dummy-timing-guard-password")


def _is_rate_limited(bucket, key):
    """Return True if key exceeded AUTH_RATE_LIMIT in the last AUTH_RATE_WINDOW seconds."""
    now = time.monotonic()
    history = _auth_attempts[(bucket, key)]
    while history and now - history[0] >= AUTH_RATE_WINDOW:
        history.popleft()
    if len(history) >= AUTH_RATE_LIMIT:
        return True
    history.append(now)
    return False


def _client_ip():
    """Return the client IP address for rate limiting."""
    return request.remote_addr or "unknown"


class User(UserMixin):
    """The logged-in person, as Flask-Login needs it. It never holds the password hash."""

    def __init__(self, row):
        self.id = row["id"]
        self.username = row["username"]
        self.email = row["email"]


def _json_body():
    """Return the request's JSON object as a dict, or None if it did not send one."""
    # Forms from other websites cannot send JSON to us, so this also blocks forged POSTs.
    if not request.is_json:
        return None
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return None
    return data


def _text(data, key):
    """Return data[key] if it is text, else "" so a missing or odd value fails the checks."""
    value = data.get(key)
    if isinstance(value, str):
        return value
    return ""


@auth_bp.route("/login")
def login_page():
    """Show the login and register page, or go to the dashboard if already logged in."""
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))
    return render_template("auth.html")


@auth_bp.route("/api/register", methods=["POST"])
def register():
    """Check the new user's details, save them with a hashed password, and log it."""
    if _is_rate_limited("register", _client_ip()):
        return jsonify(error="Too many attempts. Please try again in a minute."), 429

    data = _json_body()
    if data is None:
        return jsonify(error="Please send the form as JSON."), 415

    username = _text(data, "username").strip()
    email = _text(data, "email").strip().lower()
    password = _text(data, "password")  # Not stripped: spaces can be part of a password.

    # fullmatch, not match: match would accept "alice!" because it starts well.
    if not USERNAME_PATTERN.fullmatch(username):
        return jsonify(error="Username must be 3 to 30 letters, digits or _."), 400
    # Simple check: some text, then @, then some text.
    if "@" not in email[1:-1] or len(email) > MAX_EMAIL_LENGTH:
        return jsonify(error="Please enter a valid email address."), 400
    if not MIN_PASSWORD_LENGTH <= len(password) <= MAX_PASSWORD_LENGTH:
        return jsonify(error="Password must be 8 to 128 characters."), 400

    try:
        user_id = repository.create_user(username, email, generate_password_hash(password))
    except ValueError as error:
        return jsonify(error=str(error)), 409

    storage.append_log(username, "Registered")
    return jsonify(id=user_id, username=username), 201


@auth_bp.route("/api/login", methods=["POST"])
def login():
    """Log the user in if the username and password match."""
    if _is_rate_limited("login", _client_ip()):
        return jsonify(error="Too many attempts. Please try again in a minute."), 429

    data = _json_body()
    if data is None:
        return jsonify(error="Please send the form as JSON."), 415

    username = _text(data, "username").strip()
    password = _text(data, "password")

    row = repository.get_user_by_username(username)
    # Always verify a password hash so timing doesn't reveal which usernames exist.
    stored_hash = row["password_hash"] if row is not None else _DUMMY_PASSWORD_HASH
    password_ok = check_password_hash(stored_hash, password)
    # One message for both mistakes, so nobody can learn which usernames exist.
    if row is None or not password_ok:
        return jsonify(error="Wrong username or password."), 401

    login_user(User(row))
    session.permanent = True
    storage.append_log(username, "Logged in")
    return jsonify(id=row["id"], username=row["username"])


@auth_bp.route("/api/logout", methods=["POST"])
@login_required
def logout():
    """Log the current user out."""
    if _json_body() is None:
        return jsonify(error="Please send the request as JSON."), 415

    username = current_user.username  # Read it before logout forgets who they are.
    logout_user()
    storage.append_log(username, "Logged out")
    return jsonify(message="Logged out.")
