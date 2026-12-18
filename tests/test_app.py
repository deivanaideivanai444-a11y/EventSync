from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
import re

from app import create_app
from app.extensions import db
from app.models import AuditLog, CheckIn, Event, EventSession, Participant, Registration, User, utc_now_naive
from tests.conftest import login


def test_successful_login(client):
    response = login(client)
    assert response.status_code == 200
    assert b"Your assigned sessions" in response.data


def test_unauthorized_access_redirects_to_login(client):
    response = client.get("/organizer/dashboard")
    assert response.status_code == 302
    assert "/login" in response.headers["Location"]


def test_stale_csrf_checkin_redirects_without_recording_attendance(tmp_path):
    csrf_app = create_app({
        "TESTING": True,
        "SECRET_KEY": "csrf-test-secret",
        "SQLALCHEMY_DATABASE_URI": "sqlite:///" + (tmp_path / "csrf-test.db").as_posix(),
    })
    with csrf_app.app_context():
        db.create_all()
        volunteer = User(username="csrf-volunteer", email="csrf@example.com", role="volunteer")
        volunteer.set_password("good-password")
        event = Event(
            name="CSRF workshop", event_date=datetime.today().date(), location="Lab",
        )
        starts_at = utc_now_naive() - timedelta(minutes=5)
        session = EventSession(
            event=event, name="CSRF session", starts_at=starts_at,
            ends_at=starts_at + timedelta(hours=1), capacity=5,
        )
        session.volunteers.append(volunteer)
        db.session.add_all([volunteer, event, session])
        db.session.commit()
        volunteer_id = volunteer.id
        session_id = session.id

    client = csrf_app.test_client()
    with client.session_transaction() as user_session:
        user_session["_user_id"] = str(volunteer_id)
        user_session["_fresh"] = True
    response = client.post("/volunteer/check-in", data={
        "participant_code": "ES-INVALID1",
        "session_id": session_id,
        "csrf_token": "expired-token",
    }, follow_redirects=True)
    assert response.status_code == 200
    assert b"security token expired or is invalid" in response.data
    with csrf_app.app_context():
        assert CheckIn.query.count() == 0


def test_participant_registration_creates_code_and_registration(client, app):
    response = client.post("/register", data={
        "full_name": "Jordan Lee", "email": "jordan@example.com", "phone": "555-0100",
        "event_id": app.test_data["event_id"],
    }, follow_redirects=True)
    assert response.status_code == 200
    assert b"REGISTRATION CONFIRMED" in response.data
    assert b"ES-" in response.data
    with app.app_context():
        participant = Participant.query.filter_by(email="jordan@example.com").one()
        assert participant.participant_code.startswith("ES-")
        assert len(participant.participant_code) == 11
        assert Registration.query.filter_by(participant_id=participant.id).count() == 1


def test_registered_participant_code_can_be_used_for_checkin(client, app):
    registration_response = client.post("/register", data={
        "full_name": "Workshop Guest", "email": "workshop.guest@example.com",
        "phone": "", "event_id": app.test_data["event_id"],
    })
    assert registration_response.status_code == 200
    displayed_code = re.search(rb"<strong>(ES-[A-Z0-9]{8})</strong>", registration_response.data)
    assert displayed_code
    code = displayed_code.group(1).decode()
    with app.app_context():
        participant = Participant.query.filter_by(email="workshop.guest@example.com").one()
        assert participant.participant_code == code
        assert Registration.query.filter_by(
            participant_id=participant.id, event_id=app.test_data["event_id"]
        ).one()

    login(client)
    checkin_response = client.post("/volunteer/check-in", data={
        "participant_code": code, "session_id": app.test_data["session_id"],
    }, follow_redirects=True)
    assert b"Workshop Guest checked in successfully." in checkin_response.data
    duplicate_response = client.post("/volunteer/check-in", data={
        "participant_code": code, "session_id": app.test_data["session_id"],
    }, follow_redirects=True)
    assert b"already checked in" in duplicate_response.data
    with app.app_context():
        assert CheckIn.query.filter_by(session_id=app.test_data["session_id"]).count() == 1
        assert CheckIn.query.join(Registration).filter(
            Registration.participant_id == participant.id
        ).count() == 1
        logs = AuditLog.query.filter_by(participant_code=code).order_by(AuditLog.id).all()
        assert [(log.result, log.new_state) for log in logs] == [
            ("success", "checked_in"), ("rejected", "not_checked_in"),
        ]


def test_checkin_code_lookup_accepts_case_variation(client, app):
    with app.app_context():
        participant = Participant.query.filter_by(participant_code=app.test_data["code"]).one()
        participant.participant_code = participant.participant_code.lower()
        db.session.commit()
    login(client)
    response = client.post("/volunteer/check-in", data={
        "participant_code": app.test_data["code"], "session_id": app.test_data["session_id"],
    }, follow_redirects=True)
    assert b"checked in successfully" in response.data
    with app.app_context():
        assert CheckIn.query.count() == 1


def test_dashboard_session_link_selects_requested_assigned_session(client, app):
    with app.app_context():
        volunteer = User.query.filter_by(username="volunteer").one()
        original = db.session.get(EventSession, app.test_data["session_id"])
        second = EventSession(
            event_id=original.event_id,
            name="Afternoon session",
            starts_at=original.starts_at,
            ends_at=original.ends_at,
            capacity=5,
        )
        second.volunteers.append(volunteer)
        db.session.add(second)
        db.session.commit()
        second_id = second.id
    login(client)
    response = client.get(f"/volunteer/check-in?session_id={second_id}")
    assert response.status_code == 200
    assert f'<option selected value="{second_id}">'.encode() in response.data


def test_valid_checkin_and_audit_log(client, app):
    login(client)
    response = client.post("/volunteer/check-in", data={
        "participant_code": app.test_data["code"], "session_id": app.test_data["session_id"],
    }, follow_redirects=True)
    assert response.status_code == 200
    assert b"checked in successfully" in response.data
    with app.app_context():
        assert CheckIn.query.count() == 1
        log = AuditLog.query.filter_by(result="success").one()
        assert log.participant_code == app.test_data["code"]
        assert log.old_state == "not_checked_in"
        assert log.new_state == "checked_in"
        assert log.user.username == "volunteer"


def test_duplicate_checkin_is_rejected_and_audited(client, app):
    login(client)
    data = {"participant_code": app.test_data["code"], "session_id": app.test_data["session_id"]}
    client.post("/volunteer/check-in", data=data)
    response = client.post("/volunteer/check-in", data=data, follow_redirects=True)
    assert b"already checked in" in response.data
    with app.app_context():
        assert CheckIn.query.count() == 1
        assert AuditLog.query.filter_by(result="rejected").count() == 1


def test_expired_session_is_rejected(client, app):
    with app.app_context():
        session = db.session.get(EventSession, app.test_data["session_id"])
        session.ends_at = utc_now_naive() - timedelta(minutes=1)
        db.session.commit()
    login(client)
    response = client.post("/volunteer/check-in", data={
        "participant_code": app.test_data["code"], "session_id": app.test_data["session_id"],
    }, follow_redirects=True)
    assert b"not currently active" in response.data
    with app.app_context():
        assert CheckIn.query.count() == 0


def test_capacity_rejects_another_participant(client, app):
    with app.app_context():
        event_id = app.test_data["event_id"]
        session = db.session.get(EventSession, app.test_data["session_id"])
        session.capacity = 2
        another = Participant(participant_code="ES-TEST0002", full_name="Riley Example", email="riley@example.com")
        db.session.add(another)
        db.session.flush()
        db.session.add(Registration(participant_id=another.id, event_id=event_id))
        db.session.add(CheckIn(registration_id=Registration.query.filter_by(participant_id=1).one().id, session_id=app.test_data["session_id"]))
        db.session.add(CheckIn(registration_id=Registration.query.filter_by(participant_id=another.id).one().id, session_id=app.test_data["session_id"]))
        db.session.commit()
        third = Participant(participant_code="ES-TEST0003", full_name="Casey Example", email="casey@example.com")
        db.session.add(third)
        db.session.flush()
        db.session.add(Registration(participant_id=third.id, event_id=event_id))
        db.session.commit()
    login(client)
    response = client.post("/volunteer/check-in", data={
        "participant_code": "ES-TEST0003", "session_id": app.test_data["session_id"],
    }, follow_redirects=True)
    assert b"reached its seat capacity" in response.data
    with app.app_context():
        assert CheckIn.query.filter_by(session_id=app.test_data["session_id"]).count() == 2


def test_invalid_participant_code_is_rejected(client, app):
    login(client)
    response = client.post("/volunteer/check-in", data={
        "participant_code": "ES-NOTFOUND", "session_id": app.test_data["session_id"],
    }, follow_redirects=True)
    assert b"was not found" in response.data
    with app.app_context():
        assert CheckIn.query.count() == 0
        assert AuditLog.query.filter_by(result="rejected").count() == 1


def test_concurrent_checkins_accept_only_one(app):
    data = app.test_data

    def attempt():
        client = app.test_client()
        login(client)
        response = client.post("/volunteer/check-in", data={
            "participant_code": data["code"], "session_id": data["session_id"],
        }, follow_redirects=True)
        return response.status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = list(pool.map(lambda _: attempt(), range(2)))
    assert statuses == [200, 200]
    with app.app_context():
        assert CheckIn.query.filter_by(session_id=data["session_id"]).count() == 1
        assert AuditLog.query.filter_by(result="success").count() == 1
        assert AuditLog.query.filter_by(result="rejected").count() == 1


def test_live_stats_endpoint_requires_staff_login(client, app):
    response = client.get(f"/organizer/api/sessions/{app.test_data['session_id']}/stats")
    assert response.status_code == 302


def test_live_stats_include_three_timestamped_updates(client, app):
    with app.app_context():
        event_id = app.test_data["event_id"]
        first_registration = Registration.query.filter_by(event_id=event_id).first()
        db.session.add(CheckIn(
            registration_id=first_registration.id, session_id=app.test_data["session_id"],
            checked_in_at=utc_now_naive() + timedelta(seconds=1),
        ))
        for index in range(2, 4):
            participant = Participant(
                participant_code=f"ES-TEST000{index}", full_name=f"Guest {index}",
                email=f"guest{index}@example.com",
            )
            db.session.add(participant)
            db.session.flush()
            registration = Registration(participant=participant, event_id=event_id)
            db.session.add(registration)
            db.session.flush()
            db.session.add(CheckIn(
                registration_id=registration.id, session_id=app.test_data["session_id"],
                checked_in_at=utc_now_naive() + timedelta(seconds=index),
            ))
        db.session.commit()
    organizer = app.test_client()
    login(organizer, username="organizer")
    response = organizer.get(f"/organizer/api/sessions/{app.test_data['session_id']}/stats")
    assert response.status_code == 200
    data = response.get_json()
    assert data["checked_in"] == 3
    assert data["registered"] == 3
    assert data["remaining"] == 1
    assert data["attendance_percent"] == 100
    assert len(data["latest"]) == 3
    assert all(item["at"].endswith("Z") for item in data["latest"])
