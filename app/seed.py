from datetime import date, timedelta

from app.extensions import db
from app.models import CheckIn, Event, EventSession, Participant, Registration, User, utc_now_naive


def seed_demo():
    organizer = User.query.filter_by(username="organizer").first()
    if not organizer:
        organizer = User(username="organizer", email="organizer@eventsync.local", role="organizer")
        organizer.set_password("demo1234")
        db.session.add(organizer)
    volunteer = User.query.filter_by(username="volunteer").first()
    if not volunteer:
        volunteer = User(username="volunteer", email="volunteer@eventsync.local", role="volunteer")
        volunteer.set_password("demo1234")
        db.session.add(volunteer)
    event = Event.query.filter_by(name="Build With Python: Weekend Workshop").first()
    now = utc_now_naive()
    if not event:
        event = Event(
            name="Build With Python: Weekend Workshop",
            description="A hands-on workshop for building practical applications with Python.",
            event_date=date.today(),
            location="Innovation Lab · Hall A",
        )
        db.session.add(event)
        db.session.flush()
    session = EventSession.query.filter_by(event_id=event.id, name="Morning cohort").first()
    if not session:
        session = EventSession(event=event, name="Morning cohort", capacity=40)
        db.session.add(session)
    event.event_date = date.today()
    session.starts_at = now - timedelta(minutes=15)
    session.ends_at = now + timedelta(hours=4)
    session.capacity = 40
    if volunteer not in session.volunteers:
        session.volunteers.append(volunteer)
    db.session.flush()

    for index, (code, name) in enumerate((
        ("ES-DEMO0001", "Avery Chen"),
        ("ES-DEMO0002", "Morgan Patel"),
        ("ES-DEMO0003", "Jamie Rivera"),
    ), start=1):
        participant = Participant.query.filter_by(participant_code=code).first()
        if not participant:
            participant = Participant(
                participant_code=code,
                full_name=name,
                email=f"demo{index}@eventsync.local",
            )
            db.session.add(participant)
            db.session.flush()
        registration = Registration.query.filter_by(
            participant_id=participant.id, event_id=event.id
        ).first()
        if not registration:
            registration = Registration(participant=participant, event=event)
            db.session.add(registration)
            db.session.flush()
        if not CheckIn.query.filter_by(registration_id=registration.id, session_id=session.id).first():
            db.session.add(CheckIn(
                registration_id=registration.id,
                session_id=session.id,
                checked_in_at=now - timedelta(minutes=4 - index),
            ))
    db.session.commit()
