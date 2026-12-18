from flask import Blueprint, flash, redirect, render_template, url_for
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.forms import RegistrationForm
from app.models import Event, Participant, Registration

public_bp = Blueprint("public", __name__)


@public_bp.get("/")
def home():
    events = Event.query.filter_by(is_active=True).order_by(Event.event_date).all()
    return render_template("home.html", events=events)


@public_bp.route("/register", methods=["GET", "POST"])
def register():
    form = RegistrationForm()
    if form.validate_on_submit():
        event = db.session.get(Event, form.event_id.data)
        if not event or not event.is_active:
            flash("That workshop is no longer open for registration.", "danger")
            return render_template("register.html", form=form)
        participant = Participant.query.filter_by(email=form.email.data.strip().lower()).first()
        created_participant = participant is None
        if created_participant:
            participant = Participant(
                participant_code=Participant.new_code(),
                full_name=form.full_name.data.strip(),
                email=form.email.data.strip().lower(),
                phone=(form.phone.data or "").strip(),
            )
            db.session.add(participant)
        elif participant.full_name.casefold() != form.full_name.data.strip().casefold():
            flash("The email is already associated with a different participant name.", "danger")
            return render_template("register.html", form=form)
        try:
            db.session.add(Registration(participant=participant, event=event))
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            flash("You are already registered for this workshop.", "warning")
            return redirect(url_for("public.register"))
        flash("Registration complete. Save your Participant Code below.", "success")
        return render_template("registration_success.html", participant=participant, event=event)
    return render_template("register.html", form=form)


@public_bp.get("/registration/<code>")
def registration_lookup(code):
    participant = Participant.query.filter_by(participant_code=code.upper()).first_or_404()
    return render_template("registration_details.html", participant=participant)
