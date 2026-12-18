from datetime import datetime, timezone
from urllib.parse import urlparse

from flask import Flask, flash, jsonify, redirect, request, url_for
from flask_wtf.csrf import CSRFError

from config import Config
from app.extensions import csrf, db, login_manager, migrate


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)

    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)
    migrate.init_app(app, db)

    from app.models import User
    from app.routes.auth import auth_bp
    from app.routes.organizer import organizer_bp
    from app.routes.public import public_bp
    from app.routes.volunteer import volunteer_bp

    app.register_blueprint(public_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(organizer_bp)
    app.register_blueprint(volunteer_bp)

    @app.errorhandler(CSRFError)
    def handle_csrf_error(error):
        flash("Your security token expired or is invalid. Refresh the form and try again.", "warning")
        referrer = request.referrer
        if referrer:
            parsed = urlparse(referrer)
            same_origin = parsed.netloc == request.host and parsed.scheme in ("http", "https")
            relative = not parsed.scheme and not parsed.netloc and referrer.startswith("/") and not referrer.startswith("//")
            if same_origin or relative:
                return redirect(referrer)
        if request.path == url_for("volunteer.check_in"):
            session_id = request.form.get("session_id", type=int)
            return redirect(url_for("volunteer.check_in", session_id=session_id) if session_id else url_for("volunteer.check_in"))
        return redirect(url_for("public.home"))

    @login_manager.user_loader
    def load_user(user_id):
        return db.session.get(User, int(user_id))

    @login_manager.unauthorized_handler
    def unauthorized():
        from flask import redirect, url_for, flash
        flash("Please log in to continue.", "warning")
        return redirect(url_for("auth.login", next=request.full_path))

    @app.template_filter("localtime")
    def localtime(value, fmt="%b %d, %Y · %I:%M %p"):
        if not value:
            return "—"
        if isinstance(value, datetime) and value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc).astimezone()
        return value.strftime(fmt)

    @app.get("/health")
    def health():
        return jsonify(status="ok", time=datetime.now(timezone.utc).isoformat())

    @app.cli.command("init-db")
    def init_db_command():
        """Create tables and load the demo organizer, volunteer, and workshop."""
        from flask_migrate import upgrade
        from app.seed import seed_demo
        upgrade()
        seed_demo()
        print("Database initialized. Demo accounts: organizer / volunteer (password: demo1234).")

    return app
