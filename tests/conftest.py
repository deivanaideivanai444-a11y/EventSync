from datetime import date, datetime, timedelta

import pytest

from app import create_app
from app.extensions import db
from app.models import Event, EventSession, Participant, Registration, User, utc_now_naive


@pytest.fixture
def app(tmp_path):
    database = tmp_path / "test-eventsync.db"
    app = create_app({
        "TESTING": True,
        "WTF_CSRF_ENABLED": False,
        "SECRET_KEY": "test-secret",
        "SQLALCHEMY_DATABASE_URI": "sqlite:///" + database.as_posix(),
    })
    with app.app_context():
        db.create_all()
        organizer = User(username="organizer", email="organizer@example.com", role="organizer")
        organizer.set_password("good-password")
        volunteer = User(username="volunteer", email="volunteer@example.com", role="volunteer")
        volunteer.set_password("good-password")
        event = Event(name="Test workshop", description="Testing", event_date=date.today(), location="Lab")
        now = utc_now_naive().replace(microsecond=0)
        session = EventSession(
            event=event, name="Active session", starts_at=now - timedelta(hours=1),
            ends_at=now + timedelta(hours=1), capacity=4,
        )
        session.volunteers.append(volunteer)
        db.session.add_all([organizer, volunteer, event, session])
        db.session.flush()
        participant = Participant(
            participant_code="ES-TEST0001", full_name="Taylor Example",
            email="taylor@example.com", phone="",
        )
        db.session.add(participant)
        db.session.flush()
        db.session.add(Registration(participant=participant, event=event))
        db.session.commit()
        app.test_data = {"session_id": session.id, "event_id": event.id, "code": participant.participant_code}
    yield app
    with app.app_context():
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


def login(client, username="volunteer", password="good-password"):
    return client.post("/login", data={"username": username, "password": password}, follow_redirects=True)
