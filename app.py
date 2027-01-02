"""WealthLens web app: builds the Flask app, sets up logins and starts the server."""

from datetime import timedelta
import os

from flask import Flask, jsonify, redirect, render_template, request, url_for
from flask_login import LoginManager, login_required

import config
from db import repository
from routes.api import api_bp
from routes.auth import User, auth_bp


def create_app():
    """Build and return the Flask app with its settings, logins and routes."""
    app = Flask(__name__)
    app.config["SECRET_KEY"] = config.SECRET_KEY
    # Lax: the browser does not send our cookie with POSTs started by other sites.
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    # JavaScript in the page cannot read the login cookie.
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    # Only send cookies over HTTPS when COOKIE_SECURE=true in production.
    app.config["SESSION_COOKIE_SECURE"] = (
        os.environ.get("COOKIE_SECURE", "false").strip().lower() == "true"
    )
    # Expire idle login sessions after 2 hours.
    app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(hours=2)
    # Cap request bodies at 64 KB to prevent oversized payload DoS.
    app.config["MAX_CONTENT_LENGTH"] = 64 * 1024

    login_manager = LoginManager()
    login_manager.init_app(app)

    @app.after_request
    def add_security_headers(response):
        """Attach defensive HTTP security headers to every response."""
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
            "script-src 'self' https://cdn.plot.ly; "
            "img-src 'self' data: blob:; "
            "font-src 'self' https://cdn.jsdelivr.net; "
            "frame-ancestors 'none'; "
            "base-uri 'self'; "
            "form-action 'self'"
        )
        return response

    @app.errorhandler(413)
    def payload_too_large(_error):
        """Return a clean JSON error when a request exceeds MAX_CONTENT_LENGTH."""
        return jsonify(error="Request is too large."), 413

    @login_manager.user_loader
    def load_user(user_id):
        """Turn the user id kept in the cookie back into a User, or None if they are gone."""
        row = repository.get_user_by_id(int(user_id))
        if row is None:
            return None
        return User(row)

    @login_manager.unauthorized_handler
    def not_logged_in():
        """Answer API calls with a JSON 401, and send page visitors to the login page."""
        if request.path.startswith("/api/"):
            return jsonify(error="Please log in first."), 401
        return redirect(url_for("auth.login_page"))

    app.register_blueprint(auth_bp)
    app.register_blueprint(api_bp)

    @app.route("/")
    @login_required
    def dashboard():
        """Show the main dashboard page to a logged-in user."""
        return render_template("dashboard.html")

    return app


if __name__ == "__main__":
    # debug=False: the debug page would let anyone run code on this computer.
    create_app().run(debug=False)
