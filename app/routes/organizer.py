from datetime import datetime, timezone

from flask import Blueprint, abort, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import func

from app.extensions import db
from app.forms import EventForm, SessionForm
from app.models import AuditLog, CheckIn, Event, EventSession, Participant, Registration, User, utc_now_naive

organizer_bp = Blueprint("organizer", __name__, url_prefix="/organizer")


def to_utc_naive(value):
    return value.astimezone().astimezone(timezone.utc).replace(tzinfo=None)


def to_local_naive(value):
    return value.replace(tzinfo=timezone.utc).astimezone().replace(tzinfo=None)


def organizer_required():
    if not current_user.is_authenticated or current_user.role != "organizer":
        abort(403)


@organizer_bp.before_request
@login_required
def require_organizer():
    organizer_required()


@organizer_bp.get("/dashboard")
def dashboard():
    events = Event.query.order_by(Event.event_date.desc()).all()
    registered = db.session.query(func.count(Registration.id)).scalar() or 0
    checked_in = db.session.query(func.count(CheckIn.id)).scalar() or 0
    return render_template("organizer_dashboard.html", events=events, registered=registered, checked_in=checked_in)


@organizer_bp.route("/events", methods=["GET", "POST"])
def events():
    form = EventForm()
    if form.validate_on_submit():
        event = Event(
            name=form.name.data.strip(),
            description=(form.description.data or "").strip(),
            event_date=form.event_date.data,
            location=form.location.data.strip(),
        )
        db.session.add(event)
        db.session.commit()
        flash("Workshop created.", "success")
        return redirect(url_for("organizer.events"))
    return render_template("events.html", events=Event.query.order_by(Event.event_date.desc()).all(), form=form)


@organizer_bp.route("/events/<int:event_id>/edit", methods=["GET", "POST"])
def edit_event(event_id):
    event = db.get_or_404(Event, event_id)
    form = EventForm(obj=event)
    if form.validate_on_submit():
        form.populate_obj(event)
        event.name = event.name.strip()
        event.location = event.location.strip()
        event.description = (event.description or "").strip()
        db.session.commit()
        flash("Workshop updated.", "success")
        return redirect(url_for("organizer.events"))
    return render_template("event_edit.html", form=form, event=event)


@organizer_bp.post("/events/<int:event_id>/delete")
def delete_event(event_id):
    event = db.get_or_404(Event, event_id)
    db.session.delete(event)
    db.session.commit()
    flash("Workshop and its registrations were deleted.", "info")
    return redirect(url_for("organizer.events"))


@organizer_bp.route("/events/<int:event_id>/sessions", methods=["GET", "POST"])
def sessions(event_id):
    event = db.get_or_404(Event, event_id)
    form = SessionForm()
    volunteers = User.query.filter_by(role="volunteer").order_by(User.username).all()
    form.volunteer_ids.choices = [(0, "Unassigned")] + [(u.id, u.username) for u in volunteers]
    if form.validate_on_submit():
        session = EventSession(
            event=event, name=form.name.data.strip(), starts_at=to_utc_naive(form.starts_at.data),
            ends_at=to_utc_naive(form.ends_at.data), capacity=form.capacity.data,
        )
        volunteer = db.session.get(User, form.volunteer_ids.data) if form.volunteer_ids.data else None
        if volunteer and volunteer.role == "volunteer":
            session.volunteers.append(volunteer)
        db.session.add(session)
        db.session.commit()
        flash("Session created.", "success")
        return redirect(url_for("organizer.sessions", event_id=event.id))
    return render_template("sessions.html", event=event, form=form)


@organizer_bp.route("/sessions/<int:session_id>/edit", methods=["GET", "POST"])
def edit_session(session_id):
    session = db.get_or_404(EventSession, session_id)
    form = SessionForm(obj=session)
    volunteers = User.query.filter_by(role="volunteer").order_by(User.username).all()
    form.volunteer_ids.choices = [(0, "Unassigned")] + [(u.id, u.username) for u in volunteers]
    if request.method == "GET":
        form.starts_at.data = to_local_naive(session.starts_at)
        form.ends_at.data = to_local_naive(session.ends_at)
        if session.volunteers:
            form.volunteer_ids.data = session.volunteers[0].id
    if form.validate_on_submit():
        form.populate_obj(session)
        session.name = session.name.strip()
        session.starts_at = to_utc_naive(form.starts_at.data)
        session.ends_at = to_utc_naive(form.ends_at.data)
        session.volunteers.clear()
        volunteer = db.session.get(User, form.volunteer_ids.data) if form.volunteer_ids.data else None
        if volunteer and volunteer.role == "volunteer":
            session.volunteers.append(volunteer)
        db.session.commit()
        flash("Session updated.", "success")
        return redirect(url_for("organizer.sessions", event_id=session.event_id))
    return render_template("session_edit.html", form=form, session=session)


@organizer_bp.post("/sessions/<int:session_id>/delete")
def delete_session(session_id):
    session = db.get_or_404(EventSession, session_id)
    event_id = session.event_id
    db.session.delete(session)
    db.session.commit()
    flash("Session deleted.", "info")
    return redirect(url_for("organizer.sessions", event_id=event_id))


@organizer_bp.get("/participants")
def participants():
    event_id = request.args.get("event_id", type=int)
    search = request.args.get("q", "").strip()
    query = db.session.query(Registration).join(Participant).join(Event)
    if event_id:
        query = query.filter(Registration.event_id == event_id)
    if search:
        query = query.filter(db.or_(
            Participant.full_name.ilike(f"%{search}%"),
            Participant.email.ilike(f"%{search}%"),
            Participant.participant_code.ilike(f"%{search}%"),
        ))
    registrations = query.order_by(Registration.created_at.desc()).all()
    return render_template("participants.html", registrations=registrations, events=Event.query.order_by(Event.name).all(), event_id=event_id, search=search)


@organizer_bp.get("/attendance")
def attendance():
    sessions = EventSession.query.join(Event).order_by(Event.event_date.desc(), EventSession.starts_at).all()
    return render_template("attendance.html", sessions=sessions)


@organizer_bp.get("/api/sessions/<int:session_id>/stats")
def session_stats(session_id):
    session = db.get_or_404(EventSession, session_id)
    counts = db.session.query(func.count(CheckIn.id)).filter(CheckIn.session_id == session.id).scalar() or 0
    registered = db.session.query(func.count(Registration.id)).filter(Registration.event_id == session.event_id).scalar() or 0
    latest = CheckIn.query.filter_by(session_id=session.id).order_by(CheckIn.checked_in_at.desc()).limit(3).all()
    activity = [{
        "participant": item.registration.participant.full_name,
        "code": item.registration.participant.participant_code,
        "at": item.checked_in_at.isoformat(timespec="seconds") + "Z",
    } for item in latest]
    return jsonify({
        "session_id": session.id, "checked_in": counts, "registered": registered,
        "capacity": session.capacity, "remaining": max(session.capacity - counts, 0),
        "attendance_percent": round(counts / registered * 100, 1) if registered else 0,
        "latest": activity, "updated_at": utc_now_naive().isoformat(timespec="seconds") + "Z",
    })


@organizer_bp.get("/audit")
def audit():
    logs = AuditLog.query.order_by(AuditLog.created_at.desc()).limit(300).all()
    return render_template("audit.html", logs=logs)
