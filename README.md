# EventSync – Live Workshop Check-In

EventSync is a complete Flask application for workshop registration, volunteer check-in, organizer reporting, and live attendance monitoring. The interface uses Bootstrap 5 and a responsive navy/sky-blue theme. SQLite and SQLAlchemy persist records; Flask-Login, Flask-WTF, CSRF protection, password hashing, database constraints, audit records, and SQLite write transactions protect the workflows.

## Features

- Organizer and volunteer accounts with role-restricted pages.
- Workshop CRUD, multiple sessions, capacity limits, and volunteer assignment.
- Public participant registration with a unique `ES-XXXXXXXX` Participant Code.
- Session-aware participant lookup and check-in with rejection reasons for invalid, unregistered, duplicate, inactive, or full sessions.
- SQLite `BEGIN IMMEDIATE` transactions plus a unique check-in constraint prevent double check-ins and capacity races across clients.
- Live organizer attendance polling every four seconds, latest three timestamped check-ins, remaining capacity, percentage, last-updated time, and connection/stale status.
- Participant and attendance search/filtering and an audit log for successful and rejected check-ins.
- Flask-Migrate schema migration support and automated tests, including concurrent check-in coverage.

## Requirements

- Python 3.10 or later
- Windows PowerShell or another terminal
- Internet access to load Bootstrap from its CDN (the app itself runs locally)

## Install and run on Windows

From the project directory:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
$env:SECRET_KEY = "replace-this-with-a-long-random-secret"
python -m flask --app run.py init-db
python -m flask --app run.py run --debug
```

Open `http://127.0.0.1:5000`. To create a production secret, use a unique random value and keep it outside source control. The default configuration stores SQLite data in `eventsync.db` in the project directory.

### Demo accounts

`python -m flask --app run.py init-db` creates an active sample session, three registered-and-checked-in participants, and these accounts:

| Role | Username | Password |
|---|---|---|
| Organizer | `organizer` | `demo1234` |
| Volunteer | `volunteer` | `demo1234` |

Seeded Participant Codes `ES-DEMO0001`, `ES-DEMO0002`, and `ES-DEMO0003` show recent activity on the live dashboard. They are already checked in; register another attendee to exercise a successful check-in.

Change demo passwords before using the application outside a local evaluation. The demo volunteer is assigned to the seeded event session. Public registration is available from the home page.

## Database migrations

The `init-db` command applies the checked-in initial migration and creates demo data. For incremental schema changes:

```powershell
python -m flask --app run.py db migrate -m "describe your schema change"
python -m flask --app run.py db upgrade
```

Commit generated migration files so deployments can apply the same schema.

## Tests

```powershell
pytest
```

The test suite covers successful login, role-protected access, public registration, successful and duplicate check-ins, session expiration, capacity enforcement, invalid codes, audit creation, and two simultaneous check-in requests.

## Screenshots

Screenshots are stored in the `screenshots/` directory:

- Home page and workshop list (`home.png`)
- Organizer live attendance (`attendance.png`)
- Volunteer check-in result (`check-in.png`)

## Project layout

```text
app/
  routes/       Authentication, public registration, organizer, volunteer routes
  templates/    Responsive Jinja pages
  static/       CSS theme and live dashboard polling
  models.py     Normalized SQLAlchemy models and constraints
  forms.py      Flask-WTF forms and validation
  seed.py       Demo account and sample workshop
migrations/     Flask-Migrate instructions and generated migration destination
tests/          Pytest fixtures and behavior/concurrency tests
config.py
run.py
requirements.txt
```
