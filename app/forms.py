from flask_wtf import FlaskForm
from wtforms import DateField, DateTimeLocalField, IntegerField, PasswordField, SelectField, StringField, SubmitField, TextAreaField
from wtforms.validators import DataRequired, Email, EqualTo, Length, NumberRange, Optional, ValidationError

from app.models import Event


class LoginForm(FlaskForm):
    username = StringField("Username or email", validators=[DataRequired(), Length(max=254)])
    password = PasswordField("Password", validators=[DataRequired(), Length(max=128)])
    submit = SubmitField("Sign in")


class RegistrationForm(FlaskForm):
    full_name = StringField("Full name", validators=[DataRequired(), Length(min=2, max=120)])
    email = StringField("Email", validators=[DataRequired(), Email(), Length(max=254)])
    phone = StringField("Phone", validators=[Optional(), Length(max=30)])
    event_id = SelectField("Workshop", coerce=int, validators=[DataRequired()])
    submit = SubmitField("Register for workshop")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.event_id.choices = [(e.id, e.name) for e in Event.query.filter_by(is_active=True).order_by(Event.event_date).all()]

    def validate_email(self, field):
        from app.models import Participant
        participant = Participant.query.filter_by(email=field.data.lower()).first()
        if participant and self.event_id.data:
            from app.models import Registration
            duplicate = Registration.query.filter_by(
                participant_id=participant.id, event_id=self.event_id.data
            ).first()
        else:
            duplicate = None
        if duplicate:
            raise ValidationError("This email is already registered. Use your existing participant details.")


class EventForm(FlaskForm):
    name = StringField("Workshop name", validators=[DataRequired(), Length(max=160)])
    description = TextAreaField("Description", validators=[Optional(), Length(max=4000)])
    event_date = DateField("Workshop date", validators=[DataRequired()])
    location = StringField("Location", validators=[DataRequired(), Length(max=200)])
    submit = SubmitField("Save workshop")


class SessionForm(FlaskForm):
    name = StringField("Session name", validators=[DataRequired(), Length(max=120)])
    starts_at = DateTimeLocalField("Starts at", format="%Y-%m-%dT%H:%M", validators=[DataRequired()])
    ends_at = DateTimeLocalField("Ends at", format="%Y-%m-%dT%H:%M", validators=[DataRequired()])
    capacity = IntegerField("Seat capacity", validators=[DataRequired(), NumberRange(min=1, max=100000)])
    volunteer_ids = SelectField("Assign volunteer", coerce=int, validators=[Optional()])
    submit = SubmitField("Save session")

    def validate_ends_at(self, field):
        if self.starts_at.data and field.data <= self.starts_at.data:
            raise ValidationError("End time must be after start time.")


class ParticipantSearchForm(FlaskForm):
    participant_code = StringField("Participant Code", validators=[DataRequired(), Length(max=16)])
    session_id = SelectField("Session", coerce=int, validators=[DataRequired()])
    submit = SubmitField("Find participant")
