import secrets
import string
from datetime import datetime, timezone

from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from app.extensions import db


def utc_now_naive():
    return datetime.now(timezone.utc).replace(tzinfo=None)


session_assignments = db.Table(
    "session_assignments",
    db.Column("user_id", db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    db.Column("session_id", db.Integer, db.ForeignKey("event_sessions.id", ondelete="CASCADE"), primary_key=True),
)


class TimestampMixin:
    created_at = db.Column(db.DateTime, nullable=False, default=utc_now_naive)
    updated_at = db.Column(db.DateTime, nullable=False, default=utc_now_naive, onupdate=utc_now_naive)


class User(UserMixin, TimestampMixin, db.Model):
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), nullable=False, unique=True, index=True)
    email = db.Column(db.String(254), nullable=False, unique=True, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False)

    assigned_sessions = db.relationship("EventSession", secondary=session_assignments, back_populates="volunteers")
    audit_logs = db.relationship("AuditLog", back_populates="user")

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


class Event(TimestampMixin, db.Model):
    __tablename__ = "events"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(160), nullable=False)
    description = db.Column(db.Text, nullable=False, default="")
    event_date = db.Column(db.Date, nullable=False)
    location = db.Column(db.String(200), nullable=False)
    is_active = db.Column(db.Boolean, nullable=False, default=True)

    sessions = db.relationship("EventSession", back_populates="event", cascade="all, delete-orphan")
    registrations = db.relationship("Registration", back_populates="event", cascade="all, delete-orphan")


class EventSession(TimestampMixin, db.Model):
    __tablename__ = "event_sessions"
    id = db.Column(db.Integer, primary_key=True)
    event_id = db.Column(db.Integer, db.ForeignKey("events.id", ondelete="CASCADE"), nullable=False, index=True)
    name = db.Column(db.String(120), nullable=False)
    starts_at = db.Column(db.DateTime, nullable=False)
    ends_at = db.Column(db.DateTime, nullable=False)
    capacity = db.Column(db.Integer, nullable=False)

    event = db.relationship("Event", back_populates="sessions")
    volunteers = db.relationship("User", secondary=session_assignments, back_populates="assigned_sessions")
    check_ins = db.relationship("CheckIn", back_populates="session", cascade="all, delete-orphan")

    __table_args__ = (
        db.CheckConstraint("capacity > 0", name="ck_session_capacity_positive"),
        db.CheckConstraint("ends_at > starts_at", name="ck_session_end_after_start"),
    )


class Participant(TimestampMixin, db.Model):
    __tablename__ = "participants"
    id = db.Column(db.Integer, primary_key=True)
    participant_code = db.Column(db.String(16), nullable=False, unique=True, index=True)
    full_name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(254), nullable=False, unique=True, index=True)
    phone = db.Column(db.String(30), nullable=False, default="")

    registrations = db.relationship("Registration", back_populates="participant", cascade="all, delete-orphan")

    @staticmethod
    def new_code():
        alphabet = string.ascii_uppercase + string.digits
        return "ES-" + "".join(secrets.choice(alphabet) for _ in range(8))


class Registration(TimestampMixin, db.Model):
    __tablename__ = "registrations"
    id = db.Column(db.Integer, primary_key=True)
    participant_id = db.Column(db.Integer, db.ForeignKey("participants.id", ondelete="CASCADE"), nullable=False)
    event_id = db.Column(db.Integer, db.ForeignKey("events.id", ondelete="CASCADE"), nullable=False)

    participant = db.relationship("Participant", back_populates="registrations")
    event = db.relationship("Event", back_populates="registrations")

    __table_args__ = (
        db.UniqueConstraint("participant_id", "event_id", name="uq_registration_participant_event"),
    )


class CheckIn(db.Model):
    __tablename__ = "check_ins"
    id = db.Column(db.Integer, primary_key=True)
    registration_id = db.Column(db.Integer, db.ForeignKey("registrations.id", ondelete="CASCADE"), nullable=False)
    session_id = db.Column(db.Integer, db.ForeignKey("event_sessions.id", ondelete="CASCADE"), nullable=False)
    checked_in_at = db.Column(db.DateTime, nullable=False, default=utc_now_naive)

    registration = db.relationship("Registration")
    session = db.relationship("EventSession", back_populates="check_ins")

    __table_args__ = (
        db.UniqueConstraint("registration_id", "session_id", name="uq_checkin_registration_session"),
    )


class AuditLog(db.Model):
    __tablename__ = "audit_logs"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    action_type = db.Column(db.String(40), nullable=False)
    participant_code = db.Column(db.String(16), nullable=False, default="")
    session_id = db.Column(db.Integer, db.ForeignKey("event_sessions.id", ondelete="SET NULL"), nullable=True)
    old_state = db.Column(db.String(80), nullable=False, default="")
    new_state = db.Column(db.String(80), nullable=False, default="")
    result = db.Column(db.String(30), nullable=False)
    message = db.Column(db.String(250), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utc_now_naive, index=True)

    user = db.relationship("User", back_populates="audit_logs")
    session = db.relationship("EventSession")
