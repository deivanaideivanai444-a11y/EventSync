from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import func, text
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.forms import ParticipantSearchForm
from app.models import AuditLog, CheckIn, EventSession, Participant, Registration, utc_now_naive

volunteer_bp = Blueprint("volunteer", __name__, url_prefix="/volunteer")


@volunteer_bp.before_request
@login_required
def require_volunteer():
    if current_user.role not in ("volunteer", "organizer"):
        abort(403)


def accessible_sessions():
    query = EventSession.query
    if current_user.role == "volunteer":
        assigned_ids = [s.id for s in current_user.assigned_sessions]
        if assigned_ids:
            query = query.filter(EventSession.id.in_(assigned_ids))
        else:
            return []
    return query.order_by(EventSession.starts_at).all()


@volunteer_bp.get("/dashboard")
def dashboard():
    sessions = accessible_sessions()
    totals = []
    for session in sessions:
        attended = db.session.query(func.count(CheckIn.id)).filter(CheckIn.session_id == session.id).scalar() or 0
        totals.append((session, attended))
    return render_template("volunteer_dashboard.html", sessions=totals)


@volunteer_bp.route("/check-in", methods=["GET", "POST"])
def check_in():
    sessions = accessible_sessions()
    form = ParticipantSearchForm()
    form.session_id.choices = [(s.id, f"{s.event.name} · {s.name}") for s in sessions]
    if request.method == "GET":
        requested_session_id = request.args.get("session_id", type=int)
        if requested_session_id in {session.id for session in sessions}:
            form.session_id.data = requested_session_id
    result = None
    if form.validate_on_submit():
        session_id = form.session_id.data
        if session_id not in {s.id for s in sessions}:
            abort(403)
        code = form.participant_code.data.strip().upper()
        try:
            # SQLite's immediate write lock serializes capacity checks across independent clients.
            if db.engine.dialect.name == "sqlite":
                db.session.rollback()
                db.session.execute(text("BEGIN IMMEDIATE"))

            session = db.session.get(EventSession, session_id)
            participant = Participant.query.filter(
                func.upper(Participant.participant_code) == code
            ).first()
            now = utc_now_naive()
            reason = None
            registration = None
            if not session:
                reason = "This session is no longer available."
            elif not participant:
                reason = "Participant Code was not found."
            else:
                registration = Registration.query.filter_by(
                    participant_id=participant.id, event_id=session.event_id
                ).first()
                if not registration:
                    reason = "Participant is not registered for this workshop."
                elif now < session.starts_at or now > session.ends_at:
                    reason = "This session is not currently active."
                elif CheckIn.query.filter_by(registration_id=registration.id, session_id=session.id).first():
                    reason = "Participant is already checked in for this session."
                else:
                    count = db.session.query(func.count(CheckIn.id)).filter(CheckIn.session_id == session.id).scalar() or 0
                    if count >= session.capacity:
                        reason = "This session has reached its seat capacity."

            if reason:
                db.session.add(AuditLog(
                    user_id=current_user.id, action_type="check_in", participant_code=code,
                    session_id=session_id if session else None,
                    old_state="not_checked_in", new_state="not_checked_in",
                    result="rejected", message=reason,
                ))
                db.session.commit()
                flash(reason, "danger")
                result = {"ok": False, "message": reason}
            else:
                checkin = CheckIn(registration_id=registration.id, session_id=session.id, checked_in_at=now)
                db.session.add(checkin)
                db.session.flush()
                db.session.add(AuditLog(
                    user_id=current_user.id, action_type="check_in", participant_code=code,
                    session_id=session_id, old_state="not_checked_in", new_state="checked_in",
                    result="success", message=f"{participant.full_name} checked in.",
                ))
                db.session.commit()
                flash(f"{participant.full_name} checked in successfully.", "success")
                result = {"ok": True, "message": f"{participant.full_name} checked in successfully."}
        except IntegrityError:
            db.session.rollback()
            message = "Check-in was rejected because this participant was already checked in."
            audit_session_id = session_id if db.session.get(EventSession, session_id) else None
            db.session.add(AuditLog(
                user_id=current_user.id, action_type="check_in", participant_code=code,
                session_id=audit_session_id, old_state="not_checked_in", new_state="not_checked_in",
                result="rejected", message=message,
            ))
            db.session.commit()
            flash(message, "danger")
            result = {"ok": False, "message": message}
    return render_template("check_in.html", form=form, sessions=sessions, result=result)


@volunteer_bp.get("/participant/<code>")
def participant_status(code):
    participant = Participant.query.filter_by(participant_code=code.upper()).first_or_404()
    return render_template("registration_details.html", participant=participant)
