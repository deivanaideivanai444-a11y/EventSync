from urllib.parse import urlparse

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_user, logout_user

from app.extensions import db
from app.forms import LoginForm
from app.models import User

auth_bp = Blueprint("auth", __name__)


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("public.home"))
    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter(
            db.or_(User.username == form.username.data.strip(), User.email == form.username.data.strip().lower())
        ).first()
        if user and user.check_password(form.password.data):
            login_user(user)
            flash("Welcome back.", "success")
            next_url = request.args.get("next")
            if next_url:
                parsed = urlparse(next_url)
                if not parsed.scheme and not parsed.netloc and next_url.startswith("/") and not next_url.startswith("//"):
                    return redirect(next_url)
            return redirect(url_for("organizer.dashboard" if user.role == "organizer" else "volunteer.dashboard"))
        flash("Invalid username or password.", "danger")
    return render_template("login.html", form=form)


@auth_bp.post("/logout")
def logout():
    logout_user()
    flash("You have been signed out.", "info")
    return redirect(url_for("public.home"))
